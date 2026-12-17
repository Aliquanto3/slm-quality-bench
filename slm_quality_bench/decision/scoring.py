"""Commande ``score-decisions`` (story 5a, contrat § 5, AD-20) : mesures, seuils, aiguillage simulé.

``score-decisions --campaign <c> [--compare-campaigns <c1,c2…>]`` lit les items du jeu, les
lignes ``decisions.jsonl`` et ``memory.jsonl`` de la campagne et écrit dans son dossier
``decision_scores.jsonl`` (une ligne par modèle, appareil, tranche, type, variante et partie) et
``decision_summary.json`` : paires (D, S) avec seuil réglé sur ``calib`` et cascade mesurée sur
``test``, robustesse des variantes, plafond Gemini, « décider ou rédiger », latences, mémoire.
Aucun texte de question ni de réponse n'est écrit ; les sorties sont déterministes (JSON
canonique, tri, graine de la campagne).

Règles de lecture :

- Unité = une question d'un item. Les lignes ``error`` et ``context_exceeded`` sont exclues et
  comptées à part ; une ligne ``blocked`` (Gemini) compte fausse dans toutes les mesures (Brier 2,
  probabilité de la bonne option 0, pire rang), la couverture (part non bloquée)
  est publiée à côté. Les lignes ``<id>-replay-start`` et ``-replay-end`` ne servent qu'à l'écart
  de rejeu.
- Les mesures de tête portent sur le mode ``all`` ; le mode ``single`` ne sert qu'à la latence.
- ``EXCLUDED_FROM_ACCURACY`` : questions exclues de toute justesse (q2 de ``email_triage``), gardées
  dans la latence.
- **Tranches** : ``private`` (cœur privé), ``public`` et ``contaminated`` (source dont le
  registre dit ``contamination: likely``, ou source publique absente du registre). Elles ne sont
  jamais mêlées ; ``contaminated`` n'entre dans aucun chiffre de tête (paires, verdicts,
  robustesse, plafond).
- **Type** : ``decision_type`` de l'item, plus ``*`` (tous les types de la tranche).
- Une paire (D, S) vaut sur un appareil : D de moteur ``systemone`` local, S de moteur
  ``slm_probs``. La latence par unité est la latence de la ligne ``all`` divisée par le nombre de
  questions de l'item.
- « Décider ou rédiger » : score de rédaction ``think_off`` lu dans ``grading.jsonl`` des
  campagnes de comparaison (lecture seule, sans importer ``grading/``), par ``origin_question_id``
  et par ``tag`` du SLM (ou son identifiant de campagne si le modèle n'a pas de ``tag``).
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import os
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..common import paths
from ..common.canonical import pretty_bytes
from ..common.config import ConfigError
from ..common.jsonl import JsonlReadError, read_jsonl, rewrite_jsonl
from ..common.logs import setup_logging
from ..stats import decision as sd
from ..stats import selective as ss
from ..stats.bootstrap import paired_bootstrap_ci
from ..stats.clustered import clustered_mean_se, mean_interval
from ..stats.mcnemar import discordant_counts, mcnemar_exact
from . import campaign as dc
from .schema import DecisionSchemaError, validate_decision, validate_manifest
from .sources import SOURCES

logger = logging.getLogger(__name__)

COMMAND = "score-decisions"
SCORES_SCHEMA_ID = "qb.decision_scores/1"
SUMMARY_SCHEMA_ID = "qb.decision_summary/1"
SCORES_FILE = "decision_scores.jsonl"
SUMMARY_FILE = "decision_summary.json"
ALL_TYPES = "*"
HEAD_SLICES = ("private", "public")
CONTAMINATED = "contaminated"
NOT_MEASURED = "non mesuré"
WRITING_TRACK = "think_off"
DEVICES = ("gpu", "cpu")
DECIMALS = 6
# Questions hors de toute mesure de justesse, par type (décision d'Anaël du 2026-12-16, contrat
# § 5) : la réponse secondaire du tri (« une action de ma part ? ») découle de l'action choisie.
# Repérage par nom de question et type, jamais par le texte ; la latence garde tout le temps de
# la ligne ``all``.
EXCLUDED_FROM_ACCURACY: dict[str, tuple[str, ...]] = {"email_triage": ("q2",)}


class ScoringError(RuntimeError):
    """Entrées de décision incohérentes (code 1)."""


@dataclass(slots=True)
class Unit:
    """Une question d'un item pour un (modèle, appareil, mode)."""

    model: str
    device: str
    mode: str
    item_id: str
    qid: str
    split: str
    variant: str
    dtype: str
    slice: str
    group: str
    origin: str
    origin_question_id: str | None
    cloud_ok: bool
    kind: str
    k: int
    truth: bool | None
    status: str
    wall_share: float
    credit: float = 0.0
    confidence: float = math.nan
    brier: float = math.nan
    true_prob: float = math.nan
    rank_error: float = math.nan


# --- Lecture --------------------------------------------------------------------------------


def slice_of(item: Mapping[str, Any]) -> str:
    """Tranche de l'item (voir la docstring du module)."""
    source = SOURCES.get(item["source"])
    # Source publique absente du registre : prudence, tranche à part.
    likely = not item["private"] if source is None else source.contamination == "likely"
    if likely:
        return CONTAMINATED
    return "private" if item["private"] else "public"


def _question_keys(question: Mapping[str, Any]) -> list[str]:
    if question["type"] == "noul":
        return ["true", "false"]
    return [entry["key"] for entry in dc_entries(question)]


def dc_entries(question: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    return question["options"] if question["type"] == "choice" else question["levels"]


def _answer_key(question: Mapping[str, Any]) -> str:
    if question["type"] == "noul":
        return "true" if question["answer"] else "false"
    return str(question["answer"])


def _row_questions(row: Mapping[str, Any], item: Mapping[str, Any]) -> list[str]:
    suffix = str(row["key"]).rsplit("|", 1)[-1]
    if row["mode"] == "single":
        return [suffix.split(":", 1)[1]] if ":" in suffix else []
    return sorted(item["questions"], key=lambda q: int(q[1:]))


def make_units(row: Mapping[str, Any], item: Mapping[str, Any]) -> list[Unit]:
    """Unités d'une ligne de décision ; une réponse manquante dans une ligne ``ok`` est une
    erreur du banc (unité ``error``)."""
    qids = [q for q in _row_questions(row, item) if q in item["questions"]]
    excluded = EXCLUDED_FROM_ACCURACY.get(item["decision_type"], ())
    # Le temps de la ligne se répartit sur les questions mesurées : une question exclue de la
    # justesse reste comptée dans la latence de l'item.
    qids = [q for q in qids if q not in excluded]
    units = []
    for qid in qids:
        question = item["questions"][qid]
        keys = _question_keys(question)
        unit = Unit(
            model=row["model"],
            device=row["device"],
            mode=row["mode"],
            item_id=item["id"],
            qid=qid,
            split=item["split"],
            variant=item["variant"],
            dtype=item["decision_type"],
            slice=slice_of(item),
            group=item["group"],
            origin=item["origin"] or item["id"],
            origin_question_id=item["origin_question_id"],
            cloud_ok=item["cloud_ok"],
            kind=question["type"],
            k=len(keys),
            truth=question["answer"] if question["type"] == "noul" else None,
            status=row["status"],
            wall_share=float(row["wall_s"]) / len(qids),
        )
        if unit.status == "ok":
            answer = row["answers"].get(qid)
            if answer is None:
                unit.status = "error"
            else:
                probs = answer["probabilities"]
                truth = _answer_key(question)
                unit.credit = sd.credit(probs, keys, truth)
                unit.confidence = sd.confidence(probs, keys)
                unit.brier = sd.brier(probs, keys, truth)
                unit.true_prob = sd.true_probability(probs, truth)
                if question["type"] == "score":
                    unit.rank_error = sd.rank_abs_error(probs, keys, truth)
        elif unit.status == "blocked":
            # Non-réponse comptée fausse partout (contrat § 3) : toute la masse sur la pire option.
            truth = _answer_key(question)
            unit.brier = 2.0
            unit.true_prob = 0.0
            if question["type"] == "score":
                index = keys.index(truth)
                unit.rank_error = float(max(index, len(keys) - 1 - index))
        units.append(unit)
    return units


@dataclass(frozen=True)
class ModelInfo:
    """Modèle tel que le manifeste de la campagne l'a enregistré."""

    id: str
    engine: str
    backend: str
    tag: str | None

    @property
    def hosted(self) -> bool:
        return self.backend == "gemini"


@dataclass(frozen=True)
class CampaignInfo:
    id: str
    set_id: str
    seed: int
    models: tuple[ModelInfo, ...]

    def model(self, model_id: str) -> ModelInfo:
        return next(m for m in self.models if m.id == model_id)


def read_campaign(campaign_id: str) -> CampaignInfo:
    """Jeu, graine et modèles lus dans ``manifest.json`` (ce qui a tourné, sans relire le YAML :
    le manifeste ne dépend pas des moteurs que le YAML accepte)."""
    path = dc.manifest_path(campaign_id)
    if not path.exists():
        raise ScoringError(f"manifeste absent : {path}")
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
        validate_manifest(manifest)
        blocking = manifest["blocking"]
        models = tuple(
            ModelInfo(m["id"], m["engine"], m["backend"], m.get("tag")) for m in blocking["models"]
        )
        return CampaignInfo(campaign_id, blocking["set"]["id"], int(blocking["seed"]), models)
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        raise ScoringError(f"manifeste illisible : {path} ({exc!r})") from None


@dataclass
class Data:
    campaign: CampaignInfo
    items: dict[str, dict[str, Any]]
    units: dict[tuple[str, str, str], list[Unit]]  # (modèle, appareil, mode)
    rows: dict[tuple[str, str, str], list[dict[str, Any]]]
    replay: dict[str, dict[str, list[dict[str, Any]]]]  # modèle -> start|end -> lignes
    memory: dict[tuple[str, str], dict[str, float | None]]


def _replay_role(model_id: str, known: set[str]) -> tuple[str, str] | None:
    for role, suffix in zip(("start", "end"), dc.REPLAY_SUFFIXES, strict=True):
        if model_id.endswith(suffix) and model_id[: -len(suffix)] in known:
            return model_id[: -len(suffix)], role
    return None


def _peak(lines: Sequence[Mapping[str, Any]], peak: str, base: str) -> tuple[Any, Any]:
    peaks = [line[peak] for line in lines if line.get(peak) is not None]
    deltas = [
        line[peak] - line[base]
        for line in lines
        if line.get(peak) is not None and line.get(base) is not None
    ]
    return (max(peaks) if peaks else None, max(deltas) if deltas else None)


def _load_memory(campaign: str, known: set[str]) -> dict[tuple[str, str], dict[str, Any]]:
    path = dc.memory_path(campaign)
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    if path.exists():
        for line in read_jsonl(path):
            if line["model"] in known:
                grouped[(line["model"], line["device"])].append(line)
    result = {}
    for key, lines in grouped.items():
        vram, vram_delta = _peak(lines, "vram_peak_mib", "vram_baseline_mib")
        ram, ram_delta = _peak(lines, "ram_peak_mib", "ram_baseline_mib")
        result[key] = {
            "vram_peak_mib": vram,
            "vram_delta_mib": vram_delta,
            "ram_peak_mib": ram,
            "ram_delta_mib": ram_delta,
        }
    return result


def load_data(campaign_id: str) -> Data:
    campaign = read_campaign(campaign_id)
    items = {item["id"]: item for item in dc.load_items(campaign.set_id)}
    known = {model.id for model in campaign.models}
    path = dc.decisions_path(campaign_id)
    if not path.exists():
        raise ScoringError(f"décisions absentes : {path}")
    units: dict[tuple[str, str, str], list[Unit]] = defaultdict(list)
    rows: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    replay: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    for row in read_jsonl(path):
        validate_decision(row)
        item = items.get(row["item_id"])
        if item is None:
            raise ScoringError(f"ligne {row['key']} : item absent du jeu {campaign.set_id}")
        role = _replay_role(row["model"], known)
        if role is not None:
            replay[role[0]][role[1]].append(row)
        elif row["model"] in known:
            index = (row["model"], row["device"], row["mode"])
            rows[index].append(row)
            units[index].extend(make_units(row, item))
    return Data(campaign, items, units, rows, replay, _load_memory(campaign_id, known))


# --- Mesures par ensemble d'unités ----------------------------------------------------------


def _interval(values: Sequence[float], groups: Sequence[str]) -> tuple[float, float, float]:
    mean, se = clustered_mean_se(values, groups)
    low, high = mean_interval(mean, se, ss.Z95)
    return mean, low, high


def measures(units: Sequence[Unit]) -> dict[str, Any]:
    """Toutes les mesures d'un ensemble d'unités (une ligne de ``decision_scores.jsonl``)."""
    counts = Counter(unit.status for unit in units)
    scored = [u for u in units if u.status in ("ok", "blocked")]
    answered = [u for u in scored if u.status == "ok"]
    credits = [u.credit for u in scored]
    groups = [u.group for u in scored]
    corrected = [sd.chance_corrected(u.credit, u.k) for u in scored]
    noul = [u for u in scored if u.kind == "noul"]
    score = [u for u in scored if u.kind == "score"]
    accuracy, acc_low, acc_high = _interval(credits, groups)
    cc_mean, cc_low, cc_high = _interval(corrected, groups)
    return {
        "n": len(scored),
        "n_error": counts["error"],
        "n_context_exceeded": counts["context_exceeded"],
        "n_blocked": counts["blocked"],
        "coverage": len(answered) / len(scored) if scored else math.nan,
        "accuracy": accuracy,
        "accuracy_low": acc_low,
        "accuracy_high": acc_high,
        "chance_corrected": cc_mean,
        "chance_corrected_low": cc_low,
        "chance_corrected_high": cc_high,
        "balanced_accuracy_noul": sd.balanced_accuracy(
            [u.credit for u in noul], [bool(u.truth) for u in noul]
        ),
        "n_noul": len(noul),
        "score_exact": sd.mean([u.credit for u in score]),
        "score_mae_rank": sd.mean([u.rank_error for u in score]),
        "n_score": len(score),
        "brier": sd.mean([u.brier for u in scored]),
        "true_probability": sd.mean([u.true_prob for u in scored]),
        "n_answered": len(answered),
    }


def score_lines(data: Data) -> list[dict[str, Any]]:
    campaign_models = {model.id: model for model in data.campaign.models}
    lines = []
    for (model_id, device, mode), units in sorted(data.units.items()):
        if mode != "all":
            continue
        buckets: dict[tuple[str, str, str, str], list[Unit]] = defaultdict(list)
        for unit in units:
            for dtype in (unit.dtype, ALL_TYPES):
                buckets[(unit.slice, dtype, unit.variant, unit.split)].append(unit)
        model = campaign_models[model_id]
        for (slice_name, dtype, variant, split), bucket in sorted(buckets.items()):
            lines.append(
                {
                    "schema": SCORES_SCHEMA_ID,
                    "campaign": data.campaign.id,
                    "model": model_id,
                    "engine": model.engine,
                    "backend": model.backend,
                    "device": device,
                    "slice": slice_name,
                    "decision_type": dtype,
                    "variant": variant,
                    "split": split,
                    "mode": mode,
                    **measures(bucket),
                }
            )
    return lines


# --- Cascade --------------------------------------------------------------------------------


def _ok_map(units: Iterable[Unit]) -> dict[tuple[str, str], Unit]:
    return {(u.item_id, u.qid): u for u in units if u.status == "ok" and u.variant == "base"}


def _mean_latency(units: Sequence[Unit], mask: Sequence[bool] | None = None) -> float:
    if mask is None:
        return sd.mean([u.wall_share for u in units])
    return sd.mean([u.wall_share for u, flag in zip(units, mask, strict=True) if flag])


def _gap_record(gap: ss.PairedGap) -> dict[str, Any]:
    return {"n": gap.n, "diff": gap.diff, "low": gap.low, "high": gap.high, "p": gap.p}


def _sum_memory(first: Mapping[str, Any] | None, second: Mapping[str, Any] | None) -> dict:
    result: dict[str, Any] = {}
    for name in ("vram_peak_mib", "vram_delta_mib", "ram_peak_mib", "ram_delta_mib"):
        a = (first or {}).get(name)
        b = (second or {}).get(name)
        result[name] = a + b if a is not None and b is not None else None
    return result


@dataclass
class PairEval:
    record: dict[str, Any]
    threshold: ss.Threshold
    accepted: int
    coverage: float
    decider_minus_slm: ss.PairedGap
    versus_random: ss.PairedGap
    versus_slm: ss.PairedGap


def _evaluate_pair(
    data: Data,
    decider: str,
    slm: str,
    device: str,
    slice_name: str,
    dtype: str,
    d_map: Mapping[tuple[str, str], Unit],
    s_map: Mapping[tuple[str, str], Unit],
    keys: Sequence[tuple[str, str]],
) -> PairEval:
    seed = data.campaign.seed
    calib = [k for k in keys if d_map[k].split == "calib"]
    test = [k for k in keys if d_map[k].split == "test"]
    threshold = ss.tune_threshold(
        [d_map[k].confidence for k in calib],
        [d_map[k].credit for k in calib],
        [s_map[k].credit for k in calib],
    )
    d_units = [d_map[k] for k in test]
    s_units = [s_map[k] for k in test]
    conf = [u.confidence for u in d_units]
    d_credit = [u.credit for u in d_units]
    s_credit = [u.credit for u in s_units]
    groups = [u.group for u in d_units]
    mask = ss.accepted_mask(conf, threshold)
    cascade, coverage = ss.cascade_credits(conf, d_credit, s_credit, threshold)
    chance = ss.random_credits(d_credit, s_credit, coverage) if test else []
    oracle, oracle_coverage = ss.oracle_credits(d_credit, s_credit)
    d_vs_s = ss.paired_gap(d_credit, s_credit, groups, seed=seed)
    versus_random = ss.paired_gap(cascade, chance, groups, seed=seed)
    versus_slm = ss.paired_gap(cascade, s_credit, groups, seed=seed)
    calib_d = [d_map[k].credit for k in calib]
    calib_s = [s_map[k].credit for k in calib]
    calib_conf = [d_map[k].confidence for k in calib]
    calib_cascade, calib_coverage = ss.cascade_credits(calib_conf, calib_d, calib_s, threshold)
    memory_d = data.memory.get((decider, device))
    memory_s = data.memory.get((slm, device))
    latency_cascade = sd.mean(
        [
            d.wall_share + (0.0 if flag else s.wall_share)
            for d, s, flag in zip(d_units, s_units, mask, strict=True)
        ]
    )
    record = {
        "decider": decider,
        "slm": slm,
        "device": device,
        "slice": slice_name,
        "decision_type": dtype,
        "calib": {
            "n": len(calib),
            "threshold": threshold.value,
            "threshold_status": threshold.status,
            "coverage": calib_coverage if calib and threshold.found else 0.0 if calib else None,
            "cascade_accuracy": sd.mean(calib_cascade),
            "decider_accuracy": sd.mean(calib_d),
            "slm_accuracy": sd.mean(calib_s),
        },
        "test": {
            "n": len(test),
            "accepted": sum(mask),
            "coverage": coverage,
            "cascade_accuracy": sd.mean(cascade),
            "decider_accuracy": sd.mean(d_credit),
            "slm_accuracy": sd.mean(s_credit),
            "random_accuracy": sd.mean(chance),
            "oracle_accuracy": sd.mean(oracle),
            "oracle_coverage": oracle_coverage,
            "latency_s": {
                "cascade": latency_cascade,
                "decider": _mean_latency(d_units),
                "slm": _mean_latency(s_units),
            },
            "memory_mib": {
                "cascade": _sum_memory(memory_d, memory_s),
                "decider": memory_d,
                "slm": memory_s,
            },
            # Facultatif (contrat § 5) : (couverture, justesse de la cascade) sur test aux seuils
            # candidats de calib, au plus ss.CURVE_POINTS points, par couverture croissante.
            "curve": [
                list(point) for point in ss.cascade_curve(calib_conf, conf, d_credit, s_credit)
            ],
        },
        "gaps": {"decider_minus_slm": _gap_record(d_vs_s)},
    }
    return PairEval(record, threshold, sum(mask), coverage, d_vs_s, versus_random, versus_slm)


def pairs_summary(data: Data) -> list[dict[str, Any]]:
    models = sorted(data.campaign.models, key=lambda m: m.id)
    deciders = [m.id for m in models if m.engine == "systemone" and not m.hosted]
    slms = [m.id for m in models if m.engine == "slm_probs"]
    evals: list[PairEval] = []
    for decider in deciders:
        for slm in slms:
            for device in DEVICES:
                d_map = _ok_map(data.units.get((decider, device, "all"), ()))
                s_map = _ok_map(data.units.get((slm, device, "all"), ()))
                common = sorted(set(d_map) & set(s_map))
                for slice_name in HEAD_SLICES:
                    keys = [k for k in common if d_map[k].slice == slice_name]
                    types = sorted({d_map[k].dtype for k in keys}) + ([ALL_TYPES] if keys else [])
                    for dtype in types:
                        selected = [
                            k for k in keys if dtype == ALL_TYPES or d_map[k].dtype == dtype
                        ]
                        evals.append(
                            _evaluate_pair(
                                data,
                                decider,
                                slm,
                                device,
                                slice_name,
                                dtype,
                                d_map,
                                s_map,
                                selected,
                            )
                        )
    # Import local : statsmodels charge pandas et pyarrow, que la CLI ne doit pas charger.
    from ..stats.multiple import holm

    reject_random, adjusted_random = holm([e.versus_random.p for e in evals])
    reject_slm, adjusted_slm = holm([e.versus_slm.p for e in evals])
    records = []
    for index, evaluation in enumerate(evals):
        beats = reject_random[index] and evaluation.versus_random.diff > 0
        worse = reject_slm[index] and evaluation.versus_slm.diff < 0
        record = evaluation.record
        record["gaps"]["cascade_minus_random"] = {
            **_gap_record(evaluation.versus_random),
            "p_holm": adjusted_random[index],
        }
        record["gaps"]["cascade_minus_slm"] = {
            **_gap_record(evaluation.versus_slm),
            "p_holm": adjusted_slm[index],
        }
        record["verdict"] = ss.verdict(
            evaluation.threshold,
            accepted=evaluation.accepted,
            coverage=evaluation.coverage,
            decider_minus_slm=evaluation.decider_minus_slm,
            beats_random=beats,
            worse_than_slm=worse,
        )
        records.append(record)
    return records


# --- Robustesse -----------------------------------------------------------------------------


def robustness_summary(data: Data) -> list[dict[str, Any]]:
    seed = data.campaign.seed
    records = []
    for (model, device, mode), units in sorted(data.units.items()):
        if mode != "all":
            continue
        test = [u for u in units if u.status == "ok" and u.split == "test"]
        base = {(u.item_id, u.qid): u for u in test if u.variant == "base"}
        for variant in sorted({u.variant for u in test} - {"base"}):
            for slice_name in HEAD_SLICES:
                pairs = [
                    (base[(u.origin, u.qid)], u)
                    for u in sorted(test, key=lambda x: (x.item_id, x.qid))
                    if u.variant == variant and (u.origin, u.qid) in base and u.slice == slice_name
                ]
                if not pairs:
                    continue
                a = [b.credit for b, _ in pairs]
                b = [v.credit for _, v in pairs]
                groups = [v.group for _, v in pairs]
                only_base, only_variant = discordant_counts(a, b)
                low, high = paired_bootstrap_ci(a, b, groups, seed=seed)
                records.append(
                    {
                        "model": model,
                        "device": device,
                        "slice": slice_name,
                        "variant": variant,
                        "n": len(pairs),
                        "base_accuracy": sd.mean(a),
                        "variant_accuracy": sd.mean(b),
                        "diff": sd.mean(a) - sd.mean(b),
                        "low": low,
                        "high": high,
                        "only_base_right": only_base,
                        "only_variant_right": only_variant,
                        "mcnemar_p": mcnemar_exact(only_base, only_variant),
                    }
                )
    return records


# --- Plafond Gemini -------------------------------------------------------------------------


def _answer_label(row: Mapping[str, Any], qid: str) -> tuple[str, dict[str, float]] | None:
    answer = row["answers"].get(qid)
    if answer is None:
        return None
    probs = answer["probabilities"]
    best = max(probs.values())
    return min(k for k, p in probs.items() if p >= best - sd.TIE_TOL), probs


def _replay_gap(data: Data, model_id: str) -> dict[str, Any]:
    sides = data.replay.get(model_id, {})
    result: dict[str, Any] = {}
    maps: dict[str, dict[tuple[str, str], tuple[str, dict[str, float]]]] = {}
    for role in ("start", "end"):
        entries = {}
        for row in sides.get(role, []):
            if row["status"] != "ok":
                continue
            for qid in row["answers"]:
                label = _answer_label(row, qid)
                if label is not None:
                    entries[(row["item_id"], qid)] = label
        maps[role] = entries
        reported = sorted({r["model_reported"] for r in sides.get(role, []) if r["model_reported"]})
        result[f"model_reported_{role}"] = reported
    common = sorted(set(maps["start"]) & set(maps["end"]))
    result["n"] = len(common)
    result["changed_choice"] = sum(maps["start"][k][0] != maps["end"][k][0] for k in common)
    differences = [
        abs(maps["start"][k][1].get(key, 0.0) - maps["end"][k][1].get(key, 0.0))
        for k in common
        for key in sorted(set(maps["start"][k][1]) | set(maps["end"][k][1]))
    ]
    result["mean_abs_probability_gap"] = sd.mean(differences)
    result["max_abs_probability_gap"] = max(differences) if differences else math.nan
    for role in ("start", "end"):
        correct = []
        for item_id, qid in common:
            question = data.items[item_id]["questions"][qid]
            correct.append(1.0 if maps[role][(item_id, qid)][0] == _answer_key(question) else 0.0)
        result[f"accuracy_{role}"] = sd.mean(correct)
    return result


def ceiling_summary(data: Data) -> list[dict[str, Any]]:
    seed = data.campaign.seed
    records = []
    hosted = [m for m in sorted(data.campaign.models, key=lambda m: m.id) if m.hosted]
    for model in hosted:
        main = [r for (m, _d, mode), rows in data.rows.items() if m == model.id for r in rows]
        dates = sorted(str(r["created_at"])[:10] for r in main)
        reported = sorted({r["model_reported"] for r in main if r["model_reported"]})
        for (m, device, mode), units in sorted(data.units.items()):
            if m != model.id or mode != "all":
                continue
            ceiling = {
                (u.item_id, u.qid): u
                for u in units
                if u.status in ("ok", "blocked")
                and u.split == "test"
                and u.variant == "base"
                and u.cloud_ok
            }
            for slice_name in HEAD_SLICES:
                chosen = {k: u for k, u in ceiling.items() if u.slice == slice_name}
                if not chosen:
                    continue
                locals_ = []
                for (lm, ldev, lmode), lunits in sorted(data.units.items()):
                    if lmode != "all" or lm == model.id:
                        continue
                    other = data.campaign.model(lm)
                    if other.hosted:
                        continue
                    lmap = _ok_map(lunits)
                    keys = sorted(k for k in chosen if k in lmap)
                    if not keys:
                        continue
                    a = [chosen[k].credit for k in keys]
                    b = [lmap[k].credit for k in keys]
                    groups = [chosen[k].group for k in keys]
                    low, high = paired_bootstrap_ci(a, b, groups, seed=seed)
                    locals_.append(
                        {
                            "model": lm,
                            "device": ldev,
                            "n": len(keys),
                            "ceiling_accuracy": sd.mean(a),
                            "local_accuracy": sd.mean(b),
                            "diff": sd.mean(a) - sd.mean(b),
                            "low": low,
                            "high": high,
                        }
                    )
                full = measures(list(chosen.values()))
                records.append(
                    {
                        "model": model.id,
                        "device": device,
                        "slice": slice_name,
                        "n": full["n"],
                        "n_blocked": full["n_blocked"],
                        "coverage": full["coverage"],
                        "accuracy": full["accuracy"],
                        "date_first": dates[0] if dates else None,
                        "date_last": dates[-1] if dates else None,
                        "model_reported": reported,
                        "replay": _replay_gap(data, model.id),
                        "locals_same_subset": locals_,
                    }
                )
    return records


# --- Décider ou rédiger ---------------------------------------------------------------------


def read_writing_scores(campaign: str) -> dict[tuple[str, str], float]:
    """Score de rédaction ``think_off`` moyen sur les graines, par (tag, question), lu dans
    ``grading.jsonl`` (lignes notées ``ok`` seulement) ; vide si la campagne n'a pas de notes."""
    path = paths.grading_path(campaign)
    if not path.exists():
        return {}
    collected: dict[tuple[str, str], list[float]] = defaultdict(list)
    for row in read_jsonl(path):
        parts = str(row.get("key", "")).split("|")
        if len(parts) < 5 or parts[2] != WRITING_TRACK:
            continue
        if row.get("status") != "ok" or row.get("score") is None:
            continue
        collected[(parts[1], "|".join(parts[3:-1]))].append(float(row["score"]))
    return {key: math.fsum(values) / len(values) for key, values in sorted(collected.items())}


def decide_or_write_summary(data: Data, compare: Sequence[str]) -> list[dict[str, Any]]:
    """Par SLM, appareil et tranche de tête (``private`` et ``public`` jamais mêlés)."""
    scores = {c: read_writing_scores(c) for c in compare}
    records = []
    models = sorted(data.campaign.models, key=lambda m: m.id)
    for slm in (m for m in models if m.engine == "slm_probs"):
        tag = slm.tag or slm.id
        for device in DEVICES:
            for slice_name in HEAD_SLICES:
                record = _decide_or_write(data, scores, compare, slm.id, tag, device, slice_name)
                if record is not None:
                    records.append(record)
    return records


def _decide_or_write(
    data: Data,
    scores: Mapping[str, Mapping[tuple[str, str], float]],
    compare: Sequence[str],
    slm_id: str,
    tag: str,
    device: str,
    slice_name: str,
) -> dict[str, Any] | None:
    by_item: dict[str, dict[str, list[float]]] = {}
    origin: dict[str, str] = {}
    for (m, d, mode), units in data.units.items():
        if mode != "all" or d != device:
            continue
        for u in units:
            if (
                u.status == "ok"
                and u.variant == "base"
                and u.split == "test"
                and u.origin_question_id
                and u.slice == slice_name
            ):
                by_item.setdefault(m, {}).setdefault(u.item_id, []).append(u.credit)
                origin[u.item_id] = u.origin_question_id
    if slm_id not in by_item:
        return None
    chosen = next(
        (c for c in compare if any((tag, origin[i]) in scores[c] for i in by_item[slm_id])),
        None,
    )
    record: dict[str, Any] = {"slm": slm_id, "device": device, "slice": slice_name}
    if chosen is None:
        record["status"] = NOT_MEASURED
        return record
    common = sorted(i for i in by_item[slm_id] if (tag, origin[i]) in scores[chosen])
    decisions = {}
    for m in sorted(by_item):
        kept = [i for i in common if i in by_item[m]]
        if kept:
            decisions[m] = {
                "n": len(kept),
                "accuracy": sd.mean([sd.mean(by_item[m][i]) for i in kept]),
            }
    record.update(
        {
            "status": "mesuré",
            "writing_campaign": chosen,
            "n": len(common),
            "writing_score": sd.mean([scores[chosen][(tag, origin[i])] for i in common]),
            "decision_accuracy": decisions,
        }
    )
    return record


# --- Latence et comptes ---------------------------------------------------------------------


def latency_summary(data: Data) -> list[dict[str, Any]]:
    records = []
    for (model, device, mode), rows in sorted(data.rows.items()):
        walls = [
            float(r["wall_s"])
            for r in rows
            if r["status"] == "ok"
            and data.items[r["item_id"]]["variant"] == "base"
            and data.items[r["item_id"]]["split"] == "test"
        ]
        records.append(
            {
                "model": model,
                "device": device,
                "mode": mode,
                "n": len(walls),
                "p50_s": sd.percentile(walls, 50),
                "p95_s": sd.percentile(walls, 95),
            }
        )
    return records


def counts_summary(data: Data) -> list[dict[str, Any]]:
    records = []
    for (model, device, mode), units in sorted(data.units.items()):
        counts = Counter(u.status for u in units)
        records.append(
            {
                "model": model,
                "device": device,
                "mode": mode,
                "units": len(units),
                "error": counts["error"],
                "context_exceeded": counts["context_exceeded"],
                "blocked": counts["blocked"],
            }
        )
    return records


def memory_summary(data: Data) -> list[dict[str, Any]]:
    return [
        {"model": model, "device": device, **values}
        for (model, device), values in sorted(data.memory.items())
    ]


# --- Sorties --------------------------------------------------------------------------------


def clean(value: Any) -> Any:
    """Valeur publiable : ``nan`` et infinis en ``null``, flottants arrondis."""
    if isinstance(value, float):
        return round(value, DECIMALS) if math.isfinite(value) else None
    if isinstance(value, Mapping):
        return {str(k): clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    return value


def _write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.tmp")
    try:
        with open(tmp, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def summarize(data: Data, compare: Sequence[str]) -> dict[str, Any]:
    return {
        "schema": SUMMARY_SCHEMA_ID,
        "campaign": data.campaign.id,
        "set": data.campaign.set_id,
        "seed": data.campaign.seed,
        "compare_campaigns": list(compare),
        "excluded_from_accuracy": {k: list(v) for k, v in sorted(EXCLUDED_FROM_ACCURACY.items())},
        "counts": counts_summary(data),
        "pairs": pairs_summary(data),
        "robustness": robustness_summary(data),
        "ceiling": ceiling_summary(data),
        "decide_or_write": decide_or_write_summary(data, compare),
        "latency": latency_summary(data),
        "memory": memory_summary(data),
        "not_measured": [
            {"id": model_id, "reason": reason}
            for model_id, reason in dc.read_not_measured(
                data.campaign.id, [model.id for model in data.campaign.models]
            )
        ],
    }


def score_decisions(campaign_id: str, compare: Sequence[str] = ()) -> tuple[Path, Path]:
    """Écrit les deux sorties dans le dossier de la campagne ; rend leurs chemins."""
    for other in compare:
        paths.check_id(other, "campagne")
    data = load_data(campaign_id)
    lines = [clean(line) for line in score_lines(data)]
    summary = clean(summarize(data, compare))
    folder = dc.decision_dir(campaign_id)
    scores_path, summary_path = folder / SCORES_FILE, folder / SUMMARY_FILE
    rewrite_jsonl(scores_path, lines)
    _write_bytes(summary_path, pretty_bytes(summary))
    logger.info(
        "Mesures écrites : %d lignes, %d paires (%s, %s)",
        len(lines),
        len(summary["pairs"]),
        scores_path.name,
        summary_path.name,
    )
    return scores_path, summary_path


# --- Commande -------------------------------------------------------------------------------


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--campaign", required=True, help="campagne de décision (kind: decision)")
    parser.add_argument(
        "--compare-campaigns",
        default="",
        help="campagnes de génération (c1,c2…) dont lire le score de rédaction think_off",
    )


def _run(args: argparse.Namespace) -> int:
    setup_logging(COMMAND, None)
    compare = [c for c in str(args.compare_campaigns).split(",") if c]
    try:
        paths.check_id(args.campaign, "campagne")
        paths.require_data_root()
        score_decisions(args.campaign, compare)
    except (ConfigError, ValueError) as exc:
        logger.error("Lancement refusé : %s", exc)
        return 2
    except (ScoringError, JsonlReadError, DecisionSchemaError) as exc:
        logger.error("Mesures impossibles : %s", exc)
        return 1
    return 0


SCORE_DECISIONS = (
    COMMAND,
    "Mesures, seuils et aiguillage simulé d'une campagne de décision "
    "(decision_scores.jsonl, decision_summary.json)",
    _configure,
    _run,
)
