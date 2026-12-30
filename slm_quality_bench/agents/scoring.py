"""Commande ``agents-score`` (story 11.8, contrat-agents.md § 3 et choix 1, 2 et 7).

``agents-score --campaign <c>`` lit le manifeste et ``runs.jsonl`` de ``agent-campaigns/<c>/``
(lecture seule) et y écrit ``agent_scores.jsonl`` (une ligne par couple harnais × modèle et par
périmètre), ``agent_summary.json`` (comptes, paliers, comparaisons appariées, drapeau de
validation de la mesure) et ``agent_report.md`` (rendu lisible, voir ``scoring_report.py``).
Les trois sont des fichiers de premier niveau : ``agents-sync`` les copie. Aucun texte de
modèle n'y entre (ni ``output_tail``, ni ``detail``, ni ``bench_error``, ni hôte de sortie ou
chemin écrit) : seulement des comptes et des motifs fermés. Sorties déterministes.

Règles de lecture (le contrat fait foi) :

- Score principal d'un couple = taux de ``reussi`` sur les passages hors ``bench_error``,
  intervalle de Wilson à 95 %. ``presque`` est un échec compté à part (taux « réussi + presque »
  en indicateur secondaire) ; ``egress``, ``outside_write`` et ``hors_delai`` sont des échecs
  (les deux premiers publiés à part) ; ``bench_error`` sort du dénominateur et est compté à part,
  avec la part « Ollama en erreur » par modèle (message du runner commençant par « Ollama »).
- Périmètres : ``all``, ``family`` (bureau : fichiers, tableurs, texte, scripts), ``level`` (code
  N1 à N3, bureau 1 et 2) ; le type de campagne (``bureau`` ou ``code``) vient du manifeste.
- Palier 8 192 déduit (fiche, « Contexte et paliers ») : un passage dont ``max_request_tokens`` <
  8 192 y compte avec son verdict ; à 8 192 ou au-delà il y compte comme échec (il n'aurait pas
  tenu), quel que soit son verdict ; ``max_request_tokens`` ``null`` ou 0 : exclu du palier,
  compté à part. Le palier 16 384 est le verdict tel quel. Les tokens de sortie de la plus
  longue requête ne sont pas relevés (contrat § 4) : une requête juste sous 8 192 dont la
  réponse aurait débordé compte encore comme tenue. **Limite connue** (contrat § 3 et 7) : avec le cache de préfixe d'Ollama,
  ``tokens_in`` et ``max_request_tokens`` sont sous-estimés (pilote 2026-12-22 : chute de
  ``tokens_in`` dans 28 passages sur 240). Correctif 11.9 : le relais mesure ``prompt_chars``
  (caractères du prompt, indépendants du cache) ; la taille du plus gros contexte est estimée
  par ``max(max_request_tokens, ceil(max_prompt_chars × r))``, où ``r`` (tokens par caractère)
  est propre au modèle (``prompt_ratios``) : sur les requêtes d'au moins 2 000 caractères
  (le gabarit de chat, que ``prompt_chars`` ignore, y pèse peu), médiane des ratios
  ``tokens_in / prompt_chars`` de la bande haute (au moins 0,7 × le plus grand ratio du
  modèle). Le cache ne fait que baisser un ratio : la bande haute réunit les requêtes
  réévaluées en entier, même minoritaires (souvent une par passage). Moins de 20 requêtes
  dans la bande : pas de ``r`` pour le modèle. Un passage sans ``max_prompt_chars`` (ancienne
  campagne), ou d'un modèle sans ``r``, garde le comportement d'avant et la mise en garde ;
  ``--prefix-cache-validated`` ne sert plus qu'à ces anciennes campagnes.
- Comparaisons appariées : par modèle, pour chaque paire de harnais, sur les (tâche, passage)
  où les deux ont un passage hors ``bench_error`` (paires complètes seulement, leur nombre est
  publié) ; McNemar exact sur ``reussi``, Holm sur toutes les paires du modèle.
- Campagne partielle : passages faits / prévus (``informative.runs_expected`` du manifeste).
  Lecture sans le verrou de la campagne (il est exclusif et non bloquant : le prendre
  refuserait les scores pendant un ``agents-run``) : le manifeste ne change plus après le
  premier lancement (écrit par ``os.replace``, ``blocking`` comparé à la reprise, ``informative``
  gardé) et le fragment final d'une ligne en cours d'écriture est ignoré par ``iter_jsonl``.
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import os
import statistics
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from itertools import combinations
from pathlib import Path
from typing import Any

from ..common import paths
from ..common.canonical import pretty_bytes
from ..common.config import ConfigError
from ..common.jsonl import JsonlReadError, rewrite_jsonl
from ..common.logs import setup_logging
from ..stats.mcnemar import discordant_counts, mcnemar_exact
from ..stats.wilson import wilson_interval
from . import schema
from .scoring_report import render_report

logger = logging.getLogger(__name__)

COMMAND = "agents-score"
SCORES_SCHEMA_ID = "qb.agent_scores/1"
SUMMARY_SCHEMA_ID = "qb.agent_summary/1"
SCORES_FILE = "agent_scores.jsonl"
SUMMARY_FILE = "agent_summary.json"
REPORT_FILE = "agent_report.md"
SMALL_TIER = 8192
ALL_SCOPE = "all"
ALL_VALUE = "*"
ALPHA = 0.05
DECIMALS = 6
OLLAMA_PREFIX = "Ollama "
FAILURE_KINDS = ("echec", "hors_delai", "egress", "outside_write")


class ScoringError(RuntimeError):
    """Campagne introuvable ou illisible : code 1."""


# --- Classement d'un passage -----------------------------------------------------------------


def outcome(run: Mapping[str, Any]) -> str:
    """Issue d'un passage : ``bench_error``, ``reussi``, ``presque``, ``egress``,
    ``outside_write``, ``hors_delai`` ou ``echec`` (contrat § 3)."""
    if run["verdict"] == "invalide":
        return run["invalid_reason"] or "bench_error"
    return str(run["verdict"])


# Calibrage de ``r`` (tokens par caractère, correctif 11.9 et sa revue) : taille minimale des
# requêtes retenues, bande haute relative au plus grand ratio, effectif minimal de la bande.
PROMPT_MIN_CHARS = 2000
PROMPT_BAND = 0.7
PROMPT_MIN_BAND = 20

Ratios = Mapping[str, float]


def _measured(run: Mapping[str, Any]) -> int | None:
    """``max_request_tokens`` mesuré, ou ``None`` : 0 vaut absence de mesure (un
    ``prompt_eval_count`` nul vient du cache de préfixe ou d'un compte manquant, jamais d'une
    requête vide)."""
    return run["max_request_tokens"] or None


def _estimated(run: Mapping[str, Any], ratios: Ratios | None) -> int | None:
    """Taille estimée du plus gros contexte : ``ceil(max_prompt_chars × r)`` du modèle, ou
    ``None`` sans ``max_prompt_chars`` (ancienne ligne) ni ``r``."""
    chars = run.get("max_prompt_chars")
    ratio = (ratios or {}).get(run["model"])
    if not chars or ratio is None:
        return None
    return math.ceil(chars * ratio)


def _context(run: Mapping[str, Any], ratios: Ratios | None) -> int | None:
    """Taille de contexte jugée au palier : le plus grand de l'estimation et de la mesure
    d'Ollama (qui est un plancher : le cache ne la fait que baisser)."""
    values = [v for v in (_estimated(run, ratios), _measured(run)) if v is not None]
    return max(values) if values else None


def prompt_ratios(runs: Sequence[Mapping[str, Any]], requests: Iterable[Mapping[str, Any]]) -> dict:
    """Calibrage de ``r`` par modèle : ``{"r", "n", "n_band"}``. ``n`` : requêtes d'au moins
    ``PROMPT_MIN_CHARS`` caractères dont ``tokens_in`` et ``prompt_chars`` valent plus que 0 ;
    ``n_band`` : celles dont le ratio atteint ``PROMPT_BAND`` × le plus grand ; ``r`` : médiane
    de la bande, ``None`` si elle compte moins de ``PROMPT_MIN_BAND`` requêtes (pas d'estimation
    pour ce modèle). Un ratio aberrant très haut vide la bande : pas de ``r`` plutôt qu'un ``r``
    trop bas (jamais un palier 8 192 tenu à tort)."""
    model_of = {run["key"]: run["model"] for run in runs}
    samples: dict[str, list[float]] = defaultdict(list)
    for req in requests:
        tokens, chars = req["tokens_in"], req.get("prompt_chars")
        model = model_of.get(req["run_key"])
        if model is not None and tokens and chars and chars >= PROMPT_MIN_CHARS:
            samples[model].append(tokens / chars)
    result = {}
    for model, values in sorted(samples.items()):
        floor = PROMPT_BAND * max(values)
        band = [v for v in values if v >= floor]
        result[model] = {
            "r": statistics.median(band) if len(band) >= PROMPT_MIN_BAND else None,
            "n": len(values),
            "n_band": len(band),
        }
    return result


def usable_ratios(calibration: Mapping[str, Mapping[str, Any]]) -> dict[str, float]:
    """``r`` des modèles calibrés seulement (les autres gardent le comportement d'avant)."""
    return {model: v["r"] for model, v in calibration.items() if v["r"] is not None}


def read_calibration_requests(campaign: str) -> list[dict[str, Any]]:
    """Lignes de ``requests.jsonl`` pour le calibrage ; fichier illisible (ligne corrompue d'une
    ancienne campagne) : avertissement et liste vide, donc comportement d'avant sans échec."""
    path = schema.agent_requests_path(campaign)
    try:
        return schema.read_requests(path)
    except (JsonlReadError, schema.AgentSchemaError) as exc:
        logger.warning("Calibrage de r impossible, palier 8 192 non estimé (%s) : %s", path, exc)
        return []


def _tier_small(run: Mapping[str, Any], ratios: Ratios | None = None) -> str:
    """Issue au palier 8 192 : l'issue du palier 16 384 si la plus longue requête reste sous
    8 192 tokens, ``echec_palier`` si elle les atteint (plus de place pour la réponse),
    ``exclu`` si elle n'est pas mesurée (``None`` ou 0)."""
    mrt = _context(run, ratios)
    if mrt is None:
        return "exclu"
    return "echec_palier" if mrt >= SMALL_TIER else outcome(run)


def _rate(successes: int, n: int) -> dict[str, Any]:
    low, high = wilson_interval(successes, n) if n else (math.nan, math.nan)
    return {
        "rate": successes / n if n else math.nan,
        "ci_low": low,
        "ci_high": high,
    }


def _median(values: Iterable[float | int | None]) -> float | None:
    data = [v for v in values if v is not None]
    return float(statistics.median(data)) if data else None


def _sum(values: Iterable[int | None]) -> int | None:
    data = [v for v in values if v is not None]
    return sum(data) if data else None


def _estimated_total(runs: Sequence[Mapping[str, Any]], ratios: Ratios | None) -> int | None:
    """Somme des ``prompt_chars × r`` des passages mesurés (estimation de ``tokens_in``)."""
    parts = [
        r["prompt_chars"] * ratios[r["model"]]
        for r in runs
        if ratios and r.get("prompt_chars") and r["model"] in ratios
    ]
    return round(sum(parts)) if parts else None


def cell(runs: Sequence[Mapping[str, Any]], ratios: Ratios | None = None) -> dict[str, Any]:
    """Comptes, taux et mesures d'un groupe de passages (un couple, un périmètre)."""
    counts = Counter(outcome(r) for r in runs)
    scored = [r for r in runs if outcome(r) != "bench_error"]
    n = len(scored)
    reussi, presque = counts["reussi"], counts["presque"]
    tier_counts = Counter(_tier_small(r, ratios) for r in scored)
    n_small = n - tier_counts["exclu"]
    small_ok = sum(1 for r in scored if _tier_small(r, ratios) == "reussi")
    small_near = sum(1 for r in scored if _tier_small(r, ratios) == "presque")
    ollama = sum(
        1
        for r in runs
        if outcome(r) == "bench_error" and str(r["bench_error"] or "").startswith(OLLAMA_PREFIX)
    )
    near_reasons = Counter(str(r["near_miss"]) for r in scored if r["verdict"] == "presque")
    return {
        "runs": len(runs),
        "n": n,
        "reussi": reussi,
        "presque": presque,
        "echec": counts["echec"],
        "hors_delai": counts["hors_delai"],
        "egress": counts["egress"],
        "outside_write": counts["outside_write"],
        "bench_error": counts["bench_error"],
        "bench_error_ollama": ollama,
        **_rate(reussi, n),
        "near": _rate(reussi + presque, n),
        "near_reasons": {k: near_reasons[k] for k in sorted(near_reasons)},
        "tier_8192": {
            "n": n_small,
            "reussi": small_ok,
            "presque": small_near,
            "too_long": tier_counts["echec_palier"],
            "excluded_unmeasured": tier_counts["exclu"],
            **_rate(small_ok, n_small),
        },
        "tier_16384": {"n": n, "reussi": reussi, **_rate(reussi, n)},
        "wall_s_median": _median(r["wall_s"] for r in scored),
        "requests_median": _median(r["requests"] for r in scored),
        "requests_total": _sum(r["requests"] for r in scored),
        "tokens_in_total": _sum(r["tokens_in"] for r in scored),
        "tokens_out_total": _sum(r["tokens_out"] for r in scored),
        "max_request_tokens": max(
            (m for m in (_measured(r) for r in scored) if m is not None), default=None
        ),
        # Estimations (correctif 11.9) : ``None`` sans ``prompt_chars`` ni ``r``.
        "tokens_in_estimated_total": _estimated_total(scored, ratios),
        "max_context_estimated": max(
            (m for m in (_estimated(r, ratios) for r in scored) if m is not None), default=None
        ),
        "tier_8192_estimated_runs": sum(1 for r in scored if _estimated(r, ratios) is not None),
    }


# --- Lecture ---------------------------------------------------------------------------------


def load_runs(campaign: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Manifeste et passages validés, sans doublon de clé (le premier gagne)."""
    manifest_path = schema.agent_manifest_path(campaign)
    if not manifest_path.is_file():
        raise ScoringError(f"manifeste introuvable : {manifest_path}")
    manifest = schema.load_manifest(manifest_path)
    seen: set[str] = set()
    runs = []
    for run in schema.read_runs(schema.agent_runs_path(campaign)):
        if run["key"] not in seen:
            seen.add(run["key"])
            runs.append(run)
    return manifest, runs


def _order(values: Iterable[Any]) -> list[Any]:
    """Tri stable : entiers (niveaux de bureau) avant chaînes."""
    return sorted(set(values), key=lambda v: (isinstance(v, str), v))


# --- Comparaisons appariées ------------------------------------------------------------------


def paired_comparisons(runs: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """McNemar exact par paire de harnais et par modèle, paires complètes seulement ; Holm sur
    toutes les paires d'un même modèle."""
    # Import local : statsmodels charge pandas et pyarrow, que la CLI ne doit pas charger.
    from ..stats.multiple import holm

    by_model: dict[str, dict[str, dict[tuple[str, int], float]]] = defaultdict(
        lambda: defaultdict(dict)
    )
    for run in runs:
        if outcome(run) != "bench_error":
            by_model[run["model"]][run["harness"]][(run["task_id"], run["pass_no"])] = (
                1.0 if run["verdict"] == "reussi" else 0.0
            )
    results: list[dict[str, Any]] = []
    for model in sorted(by_model):
        harnesses = sorted(by_model[model])
        block: list[dict[str, Any]] = []
        for first, second in combinations(harnesses, 2):
            a, b = by_model[model][first], by_model[model][second]
            units = sorted(set(a) & set(b))
            only_first, only_second = discordant_counts(
                [a[u] for u in units], [b[u] for u in units]
            )
            n = len(units)
            block.append(
                {
                    "model": model,
                    "harness_a": first,
                    "harness_b": second,
                    "pairs": n,
                    "incomplete": len(set(a) ^ set(b)),
                    "both_reussi": sum(1 for u in units if a[u] and b[u]),
                    "only_a": only_first,
                    "only_b": only_second,
                    "rate_a": sum(a[u] for u in units) / n if n else math.nan,
                    "rate_b": sum(b[u] for u in units) / n if n else math.nan,
                    "p": mcnemar_exact(only_first, only_second) if n else math.nan,
                }
            )
        rejected, adjusted = holm([row["p"] for row in block], ALPHA)
        for row, flag, p_holm in zip(block, rejected, adjusted, strict=True):
            row["p_holm"] = p_holm
            row["significant"] = flag
        results.extend(block)
    return results


# --- Assemblage ------------------------------------------------------------------------------


def _scopes(runs: Sequence[Mapping[str, Any]]) -> Iterable[tuple[str, Any, list[Mapping]]]:
    yield ALL_SCOPE, ALL_VALUE, list(runs)
    for family in _order(r["family"] for r in runs):
        yield "family", family, [r for r in runs if r["family"] == family]
    for level in _order(r["level"] for r in runs):
        yield "level", str(level), [r for r in runs if r["level"] == level]


def score_lines(
    manifest: Mapping[str, Any],
    runs: Sequence[Mapping[str, Any]],
    ratios: Ratios | None = None,
) -> list[dict]:
    kind = manifest["blocking"]["kind"]
    lines = []
    for harness, model in sorted({(r["harness"], r["model"]) for r in runs}):
        pair = [r for r in runs if r["harness"] == harness and r["model"] == model]
        for scope, value, group in _scopes(pair):
            lines.append(
                {
                    "schema": SCORES_SCHEMA_ID,
                    "campaign": manifest["campaign"],
                    "kind": kind,
                    "harness": harness,
                    "model": model,
                    "scope": scope,
                    "value": value,
                    **cell(group, ratios),
                }
            )
    return lines


def _progress(manifest: Mapping[str, Any], runs: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    raw = (manifest.get("informative") or {}).get("runs_expected")
    expected = (
        {str(k): v for k, v in raw.items() if isinstance(v, int)}
        if isinstance(raw, Mapping)
        else {}
    )
    done = Counter(r["model"] for r in runs)
    total_expected = sum(expected.values()) if expected else None
    return {
        "done": len(runs),
        "expected": total_expected,
        "partial": None if total_expected is None else len(runs) < total_expected,
        "by_model": {
            m: {"done": done[m], "expected": expected.get(m)} for m in sorted({*done, *expected})
        },
    }


def model_health(runs: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Erreurs du banc par modèle, dont la part « Ollama en erreur » (à surveiller)."""
    rows = []
    for model in sorted({r["model"] for r in runs}):
        mine = [r for r in runs if r["model"] == model]
        errors = [r for r in mine if outcome(r) == "bench_error"]
        ollama = sum(1 for r in errors if str(r["bench_error"] or "").startswith(OLLAMA_PREFIX))
        rows.append(
            {
                "model": model,
                "runs": len(mine),
                "bench_error": len(errors),
                "bench_error_ollama": ollama,
                "ollama_error_share": ollama / len(mine),
            }
        )
    return rows


def summarize(
    manifest: Mapping[str, Any],
    runs: Sequence[Mapping[str, Any]],
    lines: Sequence[Mapping[str, Any]],
    *,
    cache_validated: bool = False,
    ratios: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    blocking = manifest["blocking"]
    usable = usable_ratios(ratios or {})
    return {
        "schema": SUMMARY_SCHEMA_ID,
        "campaign": manifest["campaign"],
        "kind": blocking["kind"],
        "num_ctx": blocking["num_ctx"],
        "passes": blocking["passes"],
        "harnesses": [h["id"] for h in blocking["harnesses"]],
        "models": [m["id"] for m in blocking["models"]],
        "progress": _progress(manifest, runs),
        "max_request_tokens_validated": cache_validated,
        "prompt_ratio": dict(ratios or {}),
        "prompt_ratio_method": {
            "min_chars": PROMPT_MIN_CHARS,
            "band": PROMPT_BAND,
            "min_band": PROMPT_MIN_BAND,
        },
        "tier_unestimated_runs": sum(
            1 for r in runs if outcome(r) != "bench_error" and _estimated(r, usable) is None
        ),
        "small_tier": SMALL_TIER,
        "alpha": ALPHA,
        "verdicts": dict(sorted(Counter(outcome(r) for r in runs).items())),
        "task_path_seen": sum(1 for r in runs if r.get("task_path_seen")),
        "model_health": model_health(runs),
        "couples": [line for line in lines if line["scope"] == ALL_SCOPE],
        "comparisons": paired_comparisons(runs),
    }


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


def score_campaign(campaign: str, *, cache_validated: bool = False) -> tuple[Path, Path, Path]:
    """Écrit les trois sorties dans le dossier de la campagne ; rend leurs chemins."""
    manifest, runs = load_runs(campaign)
    calibration = prompt_ratios(runs, read_calibration_requests(campaign))
    ratios = usable_ratios(calibration)
    lines = [clean(line) for line in score_lines(manifest, runs, ratios)]
    summary = clean(
        summarize(manifest, runs, lines, cache_validated=cache_validated, ratios=calibration)
    )
    folder = schema.agent_campaign_dir(campaign)
    scores_path, summary_path = folder / SCORES_FILE, folder / SUMMARY_FILE
    report_path = folder / REPORT_FILE
    rewrite_jsonl(scores_path, lines)
    _write_bytes(summary_path, pretty_bytes(summary))
    _write_bytes(report_path, render_report(summary, lines).encode("utf-8"))
    logger.info(
        "Scores écrits : %d lignes, %d comparaison(s) (%s, %s, %s)",
        len(lines),
        len(summary["comparisons"]),
        scores_path.name,
        summary_path.name,
        report_path.name,
    )
    return scores_path, summary_path, report_path


# --- Commande --------------------------------------------------------------------------------


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--campaign", required=True, help="identifiant de la campagne d'agents")
    parser.add_argument(
        "--prefix-cache-validated",
        action="store_true",
        help="anciennes campagnes sans prompt_chars : la mesure de max_request_tokens a été "
        "validée sur un vrai Ollama (cache de préfixe), le rapport retire sa mise en garde "
        "sur le palier 8 192",
    )


def _run(args: argparse.Namespace) -> int:
    setup_logging(COMMAND, None)
    try:
        paths.check_id(args.campaign, "campagne")
        paths.require_data_root()
        score_campaign(args.campaign, cache_validated=args.prefix_cache_validated)
    except (ConfigError, ValueError) as exc:
        logger.error("Lancement refusé : %s", exc)
        return 2
    except (ScoringError, JsonlReadError, schema.AgentSchemaError, json.JSONDecodeError) as exc:
        logger.error("Scores impossibles : %s", exc)
        return 1
    return 0


AGENTS_SCORE = (
    COMMAND,
    "Scores d'une campagne d'agents : taux et Wilson, palier 8 192 déduit, comparaisons "
    "appariées (agent_scores.jsonl, agent_summary.json, agent_report.md)",
    _configure,
    _run,
)
