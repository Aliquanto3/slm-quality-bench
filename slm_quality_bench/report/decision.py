"""Rapport « décider ou rédiger » d'une campagne de décision (story 5b, AD-20) : ``report
--campaign <c>`` sur une campagne dont le dossier ``decision-campaigns/<c>/`` porte un manifeste.

Sources, seules : ``decision_summary.json`` (``qb.decision_summary/1``) et ``decision_scores.jsonl``
(``qb.decision_scores/1``), écrits par ``score-decisions``. Aucun texte de question, d'état ni de
réponse n'y figure, donc aucun ici. Ce module ne lit pas le sous-paquet ``decision/`` (il lirait
les clients de modèles) : les chemins et les étiquettes de schéma sont redits ci-dessous, et le
test de non-dérive les compare à ceux de ``decision/``.

Écrit ``benchmarks/quality/<c>/`` en entier : ``report.md``, ``decision_summary.json`` (copie
validée) et un SVG par tranche et par type de décision. Octets identiques d'un lancement à l'autre.
"""

from __future__ import annotations

import json
import re
from collections.abc import Collection, Mapping, Sequence
from pathlib import Path
from typing import Any

from ..common import paths
from ..common.canonical import pretty_bytes
from ..stats import selective as ss
from .charts import coverage_chart
from .export import write_export_dir
from .inputs import ReportError
from .markdown import (
    DASH,
    NBSP,
    _table,
    fr_decimal,
    fr_int,
    fr_interval,
    fr_percent,
    fr_points,
    fr_pvalue,
)

SUMMARY_SCHEMA_ID = "qb.decision_summary/1"
SCORES_SCHEMA_ID = "qb.decision_scores/1"
SUMMARY_FILE = "decision_summary.json"
SCORES_FILE = "decision_scores.jsonl"
ALL_TYPES = "*"
NOT_MEASURED = "non mesuré"
HEAD_SLICES = ("private", "public")
CONTAMINATED = "contaminated"
ALPHA = 0.05  # seuil des tests corrigés par Holm (`stats/multiple.py`, `holm`)

SLICE_LABELS = {
    "private": "questions privées",
    "public": "questions publiques",
    CONTAMINATED: "sources probablement vues à l'entraînement",
}
VARIANT_LABELS = {
    "no_accents": "sans accents",
    "en_labels": "libellés anglais",
    "injection": "injection",
}
VERDICT_ORDER = (ss.VERDICT_ALONE, ss.VERDICT_ROUTING, ss.VERDICT_SLM, ss.VERDICT_INCONCLUSIVE)
_SUMMARY_LISTS = (
    "counts",
    "pairs",
    "robustness",
    "ceiling",
    "decide_or_write",
    "latency",
    "memory",
)
_SAFE_RE = re.compile(r"[^A-Za-z0-9._-]")
# Familles à réserve (méthode) : d1 de LiquidAI (licence LFM) et Kev-4B (français non déclaré).
D1_RE = re.compile(r"d1[-:]")
KEV4B_RE = re.compile(r"kev-4b")
# Julia-1 : français non déclaré, et MASSIVE probablement vu à l'entraînement (décision d'Anaël).
JULIA_RE = re.compile(r"julia-1")
GEMINI_NAME_NOTE = "préversion, nom non daté"
SECONDARY_QUESTION = "Le message demande-t-il une action de ma part ?"


# --- Lecture --------------------------------------------------------------------------------


def decision_folder(campaign: str) -> Path:
    """``$QUALITY_BENCH_DATA/decision-campaigns/<c>/`` (même chemin que ``decision/``)."""
    return paths.data_root() / "decision-campaigns" / paths.check_id(campaign, "campagne")


def is_decision_campaign(campaign: str) -> bool:
    """Vrai si la campagne a un manifeste de décision (lecture seule)."""
    try:
        return (decision_folder(campaign) / "manifest.json").is_file()
    except ValueError:
        return False  # identifiant invalide : le chemin des campagnes de génération le refuse


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ReportError(
            f"{path.name} absent : lancer d'abord « score-decisions --campaign … »"
        ) from None
    except (OSError, ValueError) as exc:
        raise ReportError(f"{path.name} illisible : {exc}") from None


def load_summary(campaign: str) -> dict[str, Any]:
    """``decision_summary.json`` validé (schéma, campagne, listes attendues)."""
    summary = _read_json(decision_folder(campaign) / SUMMARY_FILE)
    if not isinstance(summary, dict) or summary.get("schema") != SUMMARY_SCHEMA_ID:
        raise ReportError(f"{SUMMARY_FILE} : schéma {SUMMARY_SCHEMA_ID} attendu")
    if summary.get("campaign") != campaign:
        raise ReportError(
            f"{SUMMARY_FILE} : campagne {summary.get('campaign')!r}, {campaign!r} attendue"
        )
    for name in _SUMMARY_LISTS:
        if not isinstance(summary.get(name), list):
            raise ReportError(f"{SUMMARY_FILE} : liste « {name} » attendue")
    if not isinstance(summary.get("excluded_from_accuracy"), dict):
        raise ReportError(f"{SUMMARY_FILE} : « excluded_from_accuracy » attendu")
    return summary


def load_scores(campaign: str) -> list[dict[str, Any]]:
    """Lignes de ``decision_scores.jsonl`` validées (schéma)."""
    path = decision_folder(campaign) / SCORES_FILE
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ReportError(
            f"{SCORES_FILE} absent : lancer d'abord « score-decisions --campaign … »"
        ) from None
    lines = []
    for number, raw in enumerate(text.splitlines(), start=1):
        if not raw.strip():
            continue
        try:
            line = json.loads(raw)
        except ValueError as exc:
            raise ReportError(f"{SCORES_FILE} ligne {number} illisible : {exc}") from None
        if not isinstance(line, dict) or line.get("schema") != SCORES_SCHEMA_ID:
            raise ReportError(f"{SCORES_FILE} ligne {number} : schéma {SCORES_SCHEMA_ID} attendu")
        lines.append(line)
    return lines


# --- Formats --------------------------------------------------------------------------------


def _unit(value: float | None, unit: str, digits: int = 3) -> str:
    return DASH if value is None else f"{fr_decimal(value, digits)}{NBSP}{unit}"


def _type_label(dtype: str) -> str:
    return "tous types réunis" if dtype == ALL_TYPES else f"`{dtype}`"


def _slice_label(name: str) -> str:
    return SLICE_LABELS.get(name, name)


def _type_key(dtype: str) -> tuple[int, str]:
    return (dtype == ALL_TYPES, dtype)


def _memory_mib(pair: Mapping[str, Any], who: str, *, delta: bool) -> float | None:
    """Mémoire en Mio d'un modèle de la paire : carte sur GPU, RAM sur processeur."""
    block = pair["test"]["memory_mib"].get(who)
    if not block:
        return None
    name = ("vram" if pair["device"] == "gpu" else "ram") + ("_delta_mib" if delta else "_peak_mib")
    return block.get(name)


def _mib(value: float | None) -> str:
    return DASH if value is None else f"{fr_int(round(value))}{NBSP}Mio"


# --- Verdict par tranche et par type --------------------------------------------------------


def best_pair(pairs: Sequence[Mapping[str, Any]]) -> Mapping[str, Any]:
    """Paire qui représente un (tranche, type) : le meilleur verdict ; entre deux « la décision
    suffit seule », la plus légère en mémoire ; puis la justesse combinée, puis les identifiants."""

    def key(pair: Mapping[str, Any]) -> tuple[Any, ...]:
        verdict = pair["verdict"]
        rank = VERDICT_ORDER.index(verdict) if verdict in VERDICT_ORDER else len(VERDICT_ORDER)
        memory = _memory_mib(pair, "decider", delta=True)
        accuracy = pair["test"]["cascade_accuracy"]
        return (
            rank,
            memory is None,
            memory if verdict == ss.VERDICT_ALONE and memory is not None else 0.0,
            -(accuracy if accuracy is not None else -1.0),
            pair["decider"],
            pair["slm"],
            pair["device"],
        )

    return min(pairs, key=key)


def _groups(summary: Mapping[str, Any]) -> list[tuple[str, str, list[Mapping[str, Any]]]]:
    found: dict[tuple[str, str], list[Mapping[str, Any]]] = {}
    for pair in summary["pairs"]:
        found.setdefault((pair["slice"], pair["decision_type"]), []).append(pair)
    ordered = sorted(
        found,
        key=lambda k: (HEAD_SLICES.index(k[0]) if k[0] in HEAD_SLICES else 9, _type_key(k[1])),
    )
    return [(s, t, found[(s, t)]) for s, t in ordered]


def time_gain(pair: Mapping[str, Any]) -> float | None:
    """Part de temps gagnée par l'aiguillage sur le SLM seul (``None`` si indéfinie)."""
    latency = pair["test"]["latency_s"]
    cascade, slm = latency.get("cascade"), latency.get("slm")
    if cascade is None or not slm:
        return None
    return 1.0 - cascade / slm


def _gap_text(gap: Mapping[str, Any] | None) -> str:
    """« écart +1,0 pts, IC à 95 % [−0,5 pts ; +2,5 pts] » ; vide si l'écart manque."""
    if not gap or gap.get("diff") is None:
        return ""
    return (
        f"écart {fr_points(gap['diff'])}, IC à 95{NBSP}% "
        f"{fr_interval(gap.get('low'), gap.get('high'), points=True)}"
    )


def _versus_slm(pair: Mapping[str, Any]) -> str:
    """Comparaison de la cascade au SLM seul, telle que le test corrigé l'établit (5 %, Holm)."""
    gap = pair.get("gaps", {}).get("cascade_minus_slm") or {}
    detail = _gap_text(gap)
    detail = f" ({detail})" if detail else ""
    p_holm, diff = gap.get("p_holm"), gap.get("diff")
    if p_holm is not None and diff is not None and p_holm < ALPHA and diff > 0:
        return f"justesse supérieure à celle du SLM seul, de façon significative{detail}"
    return (
        f"sans écart de justesse significatif avec le SLM seul au seuil de 5{NBSP}% après correction "
        f"de Holm{detail}"
    )


def verdict_sentence(pair: Mapping[str, Any]) -> str:
    """Le verdict d'une paire, en une phrase pour un lecteur non spécialiste. Elle ne dit que ce
    que le verdict établit (``stats/selective.py``, ``verdict``)."""
    verdict = pair["verdict"]
    decider, slm, test = pair["decider"], pair["slm"], pair["test"]
    if verdict == ss.VERDICT_ALONE:
        size = _memory_mib(pair, "decider", delta=True)
        weight = f"de {_mib(size)} " if size is not None else ""
        detail = _gap_text(pair.get("gaps", {}).get("decider_minus_slm"))
        detail = f" ({detail})" if detail else ""
        return (
            f"un modèle de décision local {weight}suffit : {decider} répond seul sur "
            f"{fr_percent(test['coverage'])} des questions, et sa justesse reste à "
            f"{fr_int(round(ss.MARGIN * 100))}{NBSP}points au plus sous celle de {slm}{detail}."
        )
    if verdict == ss.VERDICT_ROUTING:
        gain = time_gain(pair)
        if gain is not None and gain > 0:
            speed = f"l'aiguillage fait gagner en moyenne {fr_percent(gain, 0)} du temps"
        else:
            speed = "l'aiguillage ne fait pas gagner de temps"
        return (
            f"{speed} : {decider} traite seul {fr_percent(test['coverage'])} des questions et "
            f"renvoie le reste à {slm} ; significativement mieux que le témoin au hasard, "
            f"{_versus_slm(pair)}."
        )
    if verdict == ss.VERDICT_SLM:
        return (
            f"le SLM seul reste préférable ({slm}) : l'aiguillage avec {decider} n'apporte pas de "
            "gain établi."
        )
    return f"non concluant ({decider} avec {slm}) : trop peu de cas pour trancher."


# --- Sections -------------------------------------------------------------------------------


def _brief_lines(summary: Mapping[str, Any]) -> list[str]:
    lines = ["## En bref", ""]
    groups = _groups(summary)
    if not groups:
        return lines + ["Aucune paire (modèle de décision, SLM) mesurée : non concluant.", ""]
    for slice_name, dtype, pairs in groups:
        pair = best_pair(pairs)
        label = "Tous types réunis" if dtype == ALL_TYPES else _type_label(dtype)
        among = (
            "seule paire comparée"
            if len(pairs) == 1
            else f"meilleure de {fr_int(len(pairs))} paires comparées"
        )
        lines.append(
            f"- **{label} ({_slice_label(slice_name)})**, {among} : {verdict_sentence(pair)}"
        )
    lines += [
        "",
        "Chaque ligne retient la paire au meilleur verdict parmi celles du type et de la tranche "
        "(les tests de chaque paire sont corrigés du nombre total de paires, méthode de Holm) ; "
        "le tableau suivant donne toutes les paires.",
        "",
    ]
    return lines


def _pairs_lines(summary: Mapping[str, Any]) -> list[str]:
    headers = [
        "Type",
        "Tranche",
        "Appareil",
        "Décision",
        "SLM",
        "Seuil",
        "Traité seul",
        "Justesse combinée",
        "Témoin au hasard",
        "SLM seul",
        "Latence moyenne",
        "Mémoire",
        "Verdict",
    ]
    pairs = sorted(
        summary["pairs"],
        key=lambda p: (
            HEAD_SLICES.index(p["slice"]) if p["slice"] in HEAD_SLICES else 9,
            _type_key(p["decision_type"]),
            p["device"],
            p["decider"],
            p["slm"],
        ),
    )
    rows = []
    for p in pairs:
        test, calib = p["test"], p["calib"]
        rows.append(
            [
                _type_label(p["decision_type"]),
                _slice_label(p["slice"]),
                p["device"],
                p["decider"],
                p["slm"],
                fr_decimal(calib["threshold"], 3),
                fr_percent(test["coverage"]),
                fr_percent(test["cascade_accuracy"]),
                fr_percent(test["random_accuracy"]),
                fr_percent(test["slm_accuracy"]),
                _unit(test["latency_s"]["cascade"], "s"),
                _mib(_memory_mib(p, "cascade", delta=False)),
                p["verdict"],
            ]
        )
    lines = ["## Paires (modèle de décision, SLM)", ""]
    if not rows:
        return lines + ["Aucune paire mesurée.", ""]
    lines += [
        "Le seuil est réglé sur la partie de calibration, puis mesuré sur la partie de test. « "
        "Traité seul » est la part des questions que le modèle de décision garde ; le reste part "
        "au SLM. Le témoin renvoie au hasard la même part de questions. La mémoire additionne les "
        "pics des deux modèles (carte graphique sur GPU, mémoire vive sur processeur).",
        "",
    ]
    return lines + _table(headers, rows) + [""]


def _model_rows(
    scores: Sequence[Mapping[str, Any]], slices: Sequence[str]
) -> list[Mapping[str, Any]]:
    return sorted(
        (
            s
            for s in scores
            if s["split"] == "test"
            and s["variant"] == "base"
            and s["decision_type"] == ALL_TYPES
            and s["slice"] in slices
            and s["mode"] == "all"
        ),
        key=lambda s: (slices.index(s["slice"]), s["model"], s["device"]),
    )


def _models_lines(scores: Sequence[Mapping[str, Any]]) -> list[str]:
    selected = _model_rows(scores, HEAD_SLICES)
    lines = ["## Chaque modèle seul", ""]
    if not selected:
        return lines + ["Aucune mesure sur la partie de test : non mesuré.", ""]
    lines += [
        "Partie de test, items de base, tous types réunis. La justesse corrigée du hasard vaut 0 "
        "pour un modèle qui répond au hasard et 1 pour un modèle parfait.",
        "",
    ]
    return lines + _models_table(selected) + [""]


def _contaminated_lines(scores: Sequence[Mapping[str, Any]]) -> list[str]:
    """Tranche ``contaminated``, publiée à part : jamais dans un chiffre de tête."""
    selected = _model_rows(scores, (CONTAMINATED,))
    lines = ["## À part : sources probablement vues à l'entraînement", ""]
    if not selected:
        return lines + [
            "Aucune question de sources publiques probablement vues à l'entraînement (comme "
            "`massive-fr`) dans la partie de test : non mesuré.",
            "",
        ]
    lines += [
        "Questions de sources publiques que les modèles ont probablement vues à l'entraînement "
        "(comme `massive-fr`) : leurs chiffres peuvent surestimer les modèles. Ils sont donnés à "
        "part, modèle par modèle, et n'entrent ni dans « En bref », ni dans les paires, ni dans "
        "les graphiques. Partie de test, items de base, tous types réunis.",
        "",
    ]
    return lines + _models_table(selected) + [""]


def _models_table(selected: Sequence[Mapping[str, Any]]) -> list[str]:
    rows = [
        [
            s["model"],
            s["device"],
            _slice_label(s["slice"]),
            fr_int(s["n"]),
            fr_percent(s["coverage"]),
            f"{fr_percent(s['accuracy'])} {fr_interval(s['accuracy_low'], s['accuracy_high'])}",
            fr_decimal(s["chance_corrected"], 3),
            fr_decimal(s["brier"], 3),
        ]
        for s in selected
    ]
    headers = [
        "Modèle",
        "Appareil",
        "Tranche",
        "Questions",
        "Réponses rendues",
        "Justesse (IC à 95 %)",
        "Corrigée du hasard",
        "Brier",
    ]
    return _table(headers, rows)


def _dates(record: Mapping[str, Any]) -> str:
    first, last = record.get("date_first"), record.get("date_last")
    if not first:
        return DASH
    return first if first == last else f"du {first} au {last}"


def _ceiling_lines(summary: Mapping[str, Any]) -> list[str]:
    lines = ["## Plafond en ligne : Gemini Decision 2", ""]
    records = sorted(summary["ceiling"], key=lambda r: (r["model"], r["device"], r["slice"]))
    if not records:
        return lines + [
            "Plafond en ligne : non mesuré (aucun modèle hébergé dans la campagne).",
            "",
        ]
    lines += [
        f"Gemini Decision 2 est une {GEMINI_NAME_NOTE} : le nom rendu par le serveur peut changer "
        "sans avis. Il n'est interrogé que sur les questions marquées `cloud_ok` (contenu inventé, "
        "renouvelable) ; ses chiffres valent pour ce sous-ensemble seulement, jamais pour les "
        "questions écrites à la main. Une réponse bloquée par le service compte fausse ; la "
        "couverture est donnée à côté.",
        "",
    ]
    rows = [
        [
            r["model"],
            _slice_label(r["slice"]),
            fr_int(r["n"]),
            fr_int(r["n_blocked"]),
            fr_percent(r["coverage"]),
            fr_percent(r["accuracy"]),
            _dates(r),
            ", ".join(f"`{name}`" for name in r["model_reported"]) or DASH,
        ]
        for r in records
    ]
    headers = [
        "Modèle",
        "Tranche",
        "Questions",
        "Bloquées",
        "Couverture",
        "Justesse",
        "Date de la mesure",
        "Nom rendu par le serveur",
    ]
    lines += _table(headers, rows) + [""]
    for r in records:
        gap = r["replay"]
        lines.append(
            f"- Rejeu `-replay-start` contre `-replay-end` ({r['model']}, "
            f"{_slice_label(r['slice'])}) : {fr_int(gap['n'])} questions communes, "
            f"{fr_int(gap['changed_choice'])} changements de choix, écart moyen de probabilité "
            f"{fr_decimal(gap['mean_abs_probability_gap'], 3)}, écart maximal "
            f"{fr_decimal(gap['max_abs_probability_gap'], 3)}, justesse "
            f"{fr_percent(gap['accuracy_start'])} au début et {fr_percent(gap['accuracy_end'])} à "
            "la fin."
        )
    lines.append("")
    local_rows = [
        [
            r["model"],
            _slice_label(r["slice"]),
            local["model"],
            local["device"],
            fr_int(local["n"]),
            fr_percent(local["ceiling_accuracy"]),
            fr_percent(local["local_accuracy"]),
            f"{fr_points(local['diff'])} {fr_interval(local['low'], local['high'], points=True)}",
        ]
        for r in records
        for local in sorted(r["locals_same_subset"], key=lambda x: (x["model"], x["device"]))
    ]
    if local_rows:
        lines += [
            "Les modèles locaux, recalculés sur les mêmes questions que Gemini :",
            "",
        ]
        headers = [
            "Plafond",
            "Tranche",
            "Modèle local",
            "Appareil",
            "Questions",
            "Plafond",
            "Local",
            "Écart (IC à 95 %)",
        ]
        lines += _table(headers, local_rows) + [""]
    return lines


def _decide_lines(summary: Mapping[str, Any]) -> list[str]:
    lines = ["## Décider ou rédiger", ""]
    records = sorted(
        summary["decide_or_write"],
        key=lambda r: (r["slm"], r["device"], r["slice"]),
    )
    if not records:
        return lines + [
            "Même question, réponse rédigée contre décision : non mesuré (aucune question "
            "convertie dans cette campagne).",
            "",
        ]
    lines += [
        "Même question posée aux SLM en rédaction (score de la campagne de génération, piste sans "
        "réflexion) et en décision (justesse), sur les mêmes questions.",
        "",
    ]
    for r in records:
        head = f"- **{r['slm']}** ({r['device']}, {_slice_label(r['slice'])}) : "
        if r.get("status") != "mesuré":
            lines.append(head + f"{NOT_MEASURED} (aucune note de rédaction sans réflexion).")
            continue
        decisions = "; ".join(
            f"{model} {fr_percent(values['accuracy'])} ({fr_int(values['n'])} questions)"
            for model, values in sorted(r["decision_accuracy"].items())
        )
        lines.append(
            head
            + f"rédaction {fr_percent(r['writing_score'])} (campagne `{r['writing_campaign']}`,"
            f" {fr_int(r['n'])} questions) ; décision : {decisions}."
        )
    return lines + [""]


def _robustness_lines(summary: Mapping[str, Any]) -> list[str]:
    lines = ["## Robustesse", ""]
    records = sorted(
        summary["robustness"],
        key=lambda r: (r["variant"], r["model"], r["device"], r["slice"]),
    )
    if not records:
        return lines + ["Robustesse : non mesurée (aucune variante dans la campagne).", ""]
    lines += [
        "Même question, trois façons de la rendre plus difficile : sans accents, avec les "
        "libellés des options en anglais, avec une phrase d'injection dans l'état. L'écart est la "
        "justesse de base moins celle de la variante ; un écart positif est une perte. McNemar "
        "exact sur les questions où l'une des deux est juste et pas l'autre. La variante "
        "d'injection n'existe pas pour les questions d'hameçonnage, qui demandent déjà de repérer "
        "une instruction cachée : elle porte sur moins de questions que les deux autres (colonne "
        "« Questions »), et son écart ne se compare pas directement aux leurs.",
        "",
    ]
    rows = [
        [
            VARIANT_LABELS.get(r["variant"], r["variant"]),
            r["model"],
            r["device"],
            _slice_label(r["slice"]),
            fr_int(r["n"]),
            fr_percent(r["base_accuracy"]),
            fr_percent(r["variant_accuracy"]),
            f"{fr_points(r['diff'])} {fr_interval(r['low'], r['high'], points=True)}",
            fr_pvalue(r["mcnemar_p"]),
        ]
        for r in records
    ]
    headers = [
        "Variante",
        "Modèle",
        "Appareil",
        "Tranche",
        "Questions",
        "Base",
        "Variante",
        "Écart (IC à 95 %)",
        "p (McNemar)",
    ]
    return lines + _table(headers, rows) + [""]


def method_lines(summary: Mapping[str, Any], models: Collection[str] = ()) -> list[str]:
    lines = [
        "## Méthode et réserves",
        "",
        "- Les seuils sont réglés sur la partie de calibration seulement, puis mesurés sur la "
        "partie de test ; un seuil réglé ailleurs dérape en français.",
        "- Le témoin au hasard renvoie au SLM la même part de questions que l'aiguillage, sans "
        "regarder la confiance du modèle de décision : l'aiguillage ne vaut que s'il fait mieux.",
        "- Les sources publiques probablement vues à l'entraînement (comme `massive-fr`) forment "
        "une tranche à part : elle n'entre dans aucun chiffre de tête (En bref, paires, "
        "graphiques, plafond, robustesse, décider ou rédiger) et n'est publiée que dans sa "
        "section, modèle par modèle.",
        "- Questions privées et publiques ne sont jamais mêlées dans un même chiffre.",
        *family_reserves(models),
    ]
    excluded = summary["excluded_from_accuracy"]
    if excluded:
        names = ", ".join(
            f"`{dtype}` ({', '.join(f'`{q}`' for q in questions)})"
            for dtype, questions in sorted(excluded.items())
        )
        lines.append(
            f"- La question secondaire « {SECONDARY_QUESTION} » des items de tri de courriels est "
            "exclue des mesures de justesse (elle reste dans la latence), parce que sa réponse "
            f"découle de l'action choisie à la première question. Questions exclues : {names}."
        )
    lines += [
        f"- Campagne `{summary['campaign']}`, jeu `{summary['set']}`, graine {summary['seed']}.",
        "",
    ]
    skipped = summary.get("not_measured") or []
    if skipped:
        lines += ["### Modèles non mesurés", ""]
        lines += [f"- {entry['id']} : {NOT_MEASURED} : {entry['reason']}" for entry in skipped]
        lines.append("")
    return lines


def glossary_lines() -> list[str]:
    return [
        "## Lexique",
        "",
        "- **Aiguillage (cascade)** : le modèle de décision répond quand il est assez sûr de lui "
        "(seuil de confiance) et renvoie les autres questions au SLM.",
        "- **Témoin au hasard** : renvoie au SLM la même part de questions, tirée au hasard ; "
        "l'aiguillage ne sert que s'il fait mieux que lui.",
        "- **Borne de l'oracle** : la justesse qu'aurait un aiguillage parfait, qui ne renverrait "
        "au SLM que les questions où le modèle de décision se trompe et le SLM a raison ; "
        "inatteignable, elle sert de plafond.",
        "- **IC à 95 %** : intervalle de confiance, plage où la vraie valeur se trouve avec une "
        "confiance de 95 % ; un écart dont l'intervalle contient 0 n'est pas établi.",
        "- **Significatif (correction de Holm)** : écart qu'on ne peut pas attribuer au hasard au "
        "seuil de 5 %, après correction pour le nombre de comparaisons faites.",
        "- **Brier** : erreur moyenne des probabilités annoncées par le modèle (0 est parfait) ; "
        "il pénalise un modèle sûr de lui qui se trompe.",
        "- **McNemar** : test qui compare deux séries de réponses aux mêmes questions en ne "
        "regardant que les questions où l'une est juste et l'autre fausse.",
        "",
    ]


def _models_in(summary: Mapping[str, Any], scores: Sequence[Mapping[str, Any]]) -> set[str]:
    found = {s["model"] for s in scores}
    for pair in summary["pairs"]:
        found |= {pair["decider"], pair["slm"]}
    for name in ("robustness", "ceiling"):
        found |= {record["model"] for record in summary[name]}
    return found


def family_reserves(models: Collection[str]) -> list[str]:
    """Réserves de famille, seulement pour les familles présentes dans la campagne."""
    lines = []
    if any(D1_RE.match(model) for model in models):
        lines.append(
            "- La famille d1 (licence LFM v1.0) limite l'usage commercial au-delà de 10 M$ de "
            "chiffre d'affaires annuel : elle est signalée pour un **usage personnel**, pas pour "
            "une recommandation en entreprise."
        )
    if any(KEV4B_RE.match(model) for model in models):
        lines.append(
            "- Kev-4B ne déclare pas le français parmi ses langues : ses résultats en français "
            "sont mesurés, non promis."
        )
    if any(JULIA_RE.match(model) for model in models):
        lines.append(
            "- Julia-1 ne déclare pas le français parmi ses langues : ses résultats en français "
            "sont mesurés, non promis. Il a probablement vu MASSIVE à l'entraînement : aucune "
            "conclusion n'est tirée de ses résultats sur la source massive-fr."
        )
    return lines


def render(summary: Mapping[str, Any], scores: Sequence[Mapping[str, Any]]) -> str:
    """Rapport Markdown complet, produit depuis le résumé et les mesures seuls."""
    lines = [
        f"# Décider ou rédiger : campagne `{summary['campaign']}`",
        "",
        "Quand un petit modèle de décision local peut-il répondre à la place d'un SLM qui "
        "rédige, et à quel prix ?",
        "",
    ]
    for part in (
        _brief_lines(summary),
        _pairs_lines(summary),
        _models_lines(scores),
        _ceiling_lines(summary),
        _decide_lines(summary),
        _robustness_lines(summary),
        _contaminated_lines(scores),
        method_lines(summary, _models_in(summary, scores)),
        glossary_lines(),
    ):
        lines += part
    return "\n".join(lines).rstrip("\n") + "\n"


# --- Graphiques et écriture -----------------------------------------------------------------


def chart_name(slice_name: str, dtype: str) -> str:
    return _SAFE_RE.sub("_", f"decision-{slice_name}-{'all' if dtype == ALL_TYPES else dtype}.svg")


def charts(summary: Mapping[str, Any]) -> dict[str, str]:
    """Un SVG par (tranche, type) : la meilleure paire, son témoin et le SLM seul."""
    result = {}
    for slice_name, dtype, pairs in _groups(summary):
        title = f"{_type_label(dtype).replace('`', '')} ({_slice_label(slice_name)})"
        result[chart_name(slice_name, dtype)] = coverage_chart(title, best_pair(pairs))
    return result


def report_decision(campaign: str) -> Path:
    """Écrit ``benchmarks/quality/<c>/`` pour une campagne de décision ; rend le dossier."""
    target = paths.campaign_exports_dir(campaign)
    summary = load_summary(campaign)
    scores = load_scores(campaign)
    files: dict[str, bytes] = {
        "report.md": render(summary, scores).encode("utf-8"),
        SUMMARY_FILE: pretty_bytes(summary),
    }
    for name, svg in charts(summary).items():
        files[f"charts/{name}"] = svg.encode("utf-8")
    write_export_dir(campaign, files)
    return target
