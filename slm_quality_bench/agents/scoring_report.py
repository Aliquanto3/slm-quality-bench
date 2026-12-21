"""Rendu Markdown d'une campagne d'agents (story 11.8) : lit le résumé et les lignes de scores
déjà nettoyés de ``scoring.py``, jamais les passages. Aucun contenu de modèle : seuls des comptes
et des motifs fermés (ni ``output_tail``, ni ``detail``, ni message du banc). Un rapport peut
finir sur une page publique. Octets identiques d'un lancement à l'autre.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

NBSP = " "
DASH = "—"

NEAR_LABELS = {
    "encodage": "encodage",
    "bom": "BOM",
    "fin_de_ligne": "fin de ligne",
    "espaces": "espaces",
    "guillemets": "guillemets",
    "autre": "autre",
}
KIND_LABELS = {"bureau": "tâches de bureau", "code": "tâches de code"}
SCOPE_LABELS = {"family": "famille", "level": "niveau"}


def _num(value: float | None, digits: int = 1) -> str:
    if value is None:
        return DASH
    return f"{value:.{digits}f}".replace("-", "−").replace(".", ",")


def _pct(value: float | None) -> str:
    return DASH if value is None else f"{_num(value * 100)}{NBSP}%"


def _int(value: int | None) -> str:
    return DASH if value is None else f"{value:,}".replace(",", " ")


def _ci(row: Mapping[str, Any]) -> str:
    low, high = row.get("ci_low"), row.get("ci_high")
    if low is None or high is None:
        return DASH
    return f"[{_num(low * 100)} ; {_num(high * 100)}]"


def _p(value: float | None) -> str:
    if value is None:
        return DASH
    return f"<{NBSP}0,001" if value < 0.001 else _num(value, 3)


def _table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return lines


def _progress_lines(summary: Mapping[str, Any]) -> list[str]:
    progress = summary["progress"]
    done, expected = progress["done"], progress["expected"]
    if expected is None:
        return [f"Passages joués : {_int(done)} (nombre prévu inconnu : manifeste sans prévision)."]
    if not progress["partial"]:
        return [f"Campagne complète : {_int(done)} passages sur {_int(expected)} prévus."]
    lines = [
        f"**Campagne partielle** : {_int(done)} passages faits sur {_int(expected)} prévus "
        f"({_pct(done / expected)}). Les chiffres ci-dessous sont provisoires.",
        "",
    ]
    rows = [
        [model, _int(part["done"]), _int(part["expected"])]
        for model, part in progress["by_model"].items()
    ]
    return lines + _table(["Modèle", "Faits", "Prévus"], rows)


def _main_table(couples: Sequence[Mapping[str, Any]]) -> list[str]:
    headers = [
        "Harnais",
        "Modèle",
        "n",
        "Réussi",
        "IC 95 % (Wilson)",
        "Presque",
        "Réussi + presque",
        "Échec",
        "Hors délai",
        "Egress",
        "Écriture hors zone",
        "Erreur du banc",
    ]
    rows = [
        [
            c["harness"],
            c["model"],
            _int(c["n"]),
            f"{_pct(c['rate'])} ({_int(c['reussi'])})",
            _ci(c),
            _int(c["presque"]),
            _pct(c["near"]["rate"]),
            _int(c["echec"]),
            _int(c["hors_delai"]),
            _int(c["egress"]),
            _int(c["outside_write"]),
            _int(c["bench_error"]),
        ]
        for c in couples
    ]
    return _table(headers, rows)


def _near_lines(couples: Sequence[Mapping[str, Any]]) -> list[str]:
    rows = [
        [c["harness"], c["model"]]
        + [_int(c["near_reasons"].get(reason, 0)) for reason in NEAR_LABELS]
        for c in couples
        if c["presque"]
    ]
    if not rows:
        return ["Aucun passage « presque »."]
    return _table(["Harnais", "Modèle", *NEAR_LABELS.values()], rows)


def _ratio_lines(summary: Mapping[str, Any]) -> list[str]:
    ratios = summary.get("prompt_ratio") or {}
    if not ratios:
        return []
    method = summary.get("prompt_ratio_method") or {}
    min_chars = _int(method.get("min_chars"))
    band = _num(method.get("band"))
    min_band = _int(method.get("min_band"))
    rows = [
        [model, _num(v["r"], 3), _int(v["n"]), _int(v["n_band"])]
        for model, v in sorted(ratios.items())
    ]
    return [
        f"Taille du contexte **estimée** : `max_prompt_chars × r`, où `r` (tokens par caractère) "
        f"est la médiane de `tokens_in / prompt_chars` sur les requêtes du modèle d'au moins "
        f"{min_chars} caractères dont le ratio atteint {band} × le plus grand (le cache de "
        "préfixe ne fait que baisser ce ratio : la bande haute réunit les requêtes réévaluées "
        "en entier) ; le plus grand de l'estimation et de `max_request_tokens` est retenu. "
        f"Moins de {min_band} requêtes dans la bande : pas de `r`, le modèle garde la mesure "
        "d'Ollama.",
        "",
        *_table(["Modèle", "r (tokens par caractère)", "Requêtes", "Dans la bande"], rows),
        "",
    ]


def _tier_lines(summary: Mapping[str, Any], couples: Sequence[Mapping[str, Any]]) -> list[str]:
    validated = bool(summary["max_request_tokens_validated"])
    lines: list[str] = _ratio_lines(summary)
    calibrated = any(v["r"] is not None for v in (summary.get("prompt_ratio") or {}).values())
    if calibrated and not summary.get("tier_unestimated_runs"):
        # Tous les passages sont estimés : mise en garde allégée, r reste une estimation.
        lines += [
            "> **Palier estimé.** `r` est calibré sur les requêtes de la campagne, sans comptage "
            "par le tokenizer du modèle : le palier 8 192 repose sur cette estimation (`r` et "
            "son effectif ci-dessus).",
            "",
        ]
    elif not validated:
        lines += [
            "> **Mesure non validée.** `max_request_tokens` vient de `prompt_eval_count` d'Ollama : "
            "avec le cache de préfixe, `tokens_in` et peut-être la plus longue requête sont "
            "sous-estimés, donc le palier 8 192 déduit est optimiste. À lever par une mesure sur "
            "un vrai Ollama (pilote), puis `agents-score --prefix-cache-validated`.",
            "",
        ]
    else:
        lines += ["Mesure de `max_request_tokens` validée sur un vrai Ollama.", ""]
    lines += [
        "### Palier 8 192 (déduit)",
        "",
        "Un passage dont la plus longue requête atteint 8 192 tokens d'entrée y compte comme un "
        "échec, quel que soit son verdict (colonne « Trop longs », réussis au palier 16 384 "
        "compris) ; un passage sans mesure (nulle ou absente) en est exclu. La réponse de la "
        "plus longue requête n'est pas comptée : le palier reste une borne optimiste.",
        "",
    ]
    rows = [
        [
            c["harness"],
            c["model"],
            _int(c["tier_8192"]["n"]),
            f"{_pct(c['tier_8192']['rate'])} ({_int(c['tier_8192']['reussi'])})",
            _ci(c["tier_8192"]),
            _int(c["tier_8192"]["too_long"]),
            _int(c["tier_8192"]["excluded_unmeasured"]),
        ]
        for c in couples
    ]
    lines += _table(
        ["Harnais", "Modèle", "n", "Réussi", "IC 95 % (Wilson)", "Trop longs", "Sans mesure"], rows
    )
    lines += ["", "### Palier 16 384 (mesuré)", ""]
    rows = [
        [
            c["harness"],
            c["model"],
            _int(c["tier_16384"]["n"]),
            f"{_pct(c['tier_16384']['rate'])} ({_int(c['tier_16384']['reussi'])})",
            _ci(c["tier_16384"]),
        ]
        for c in couples
    ]
    return lines + _table(["Harnais", "Modèle", "n", "Réussi", "IC 95 % (Wilson)"], rows)


def _scope_lines(lines: Sequence[Mapping[str, Any]], scope: str) -> list[str]:
    rows = [
        [
            line["harness"],
            line["model"],
            str(line["value"]),
            _int(line["n"]),
            f"{_pct(line['rate'])} ({_int(line['reussi'])})",
            _ci(line),
        ]
        for line in lines
        if line["scope"] == scope
    ]
    if not rows:
        return []
    return _table(
        ["Harnais", "Modèle", SCOPE_LABELS[scope].capitalize(), "n", "Réussi", "IC 95 % (Wilson)"],
        rows,
    )


def _measures_lines(couples: Sequence[Mapping[str, Any]]) -> list[str]:
    # Colonne des tokens estimés seulement si une estimation existe (anciennes campagnes : rien).
    estimated = any(c.get("tokens_in_estimated_total") is not None for c in couples)
    rows = [
        [
            c["harness"],
            c["model"],
            _num(c["wall_s_median"]),
            _num(c["requests_median"]),
            _int(c["requests_total"]),
            _int(c["tokens_in_total"]),
            *([_int(c.get("tokens_in_estimated_total"))] if estimated else []),
            _int(c["tokens_out_total"]),
            _int(c["max_request_tokens"]),
        ]
        for c in couples
    ]
    return _table(
        [
            "Harnais",
            "Modèle",
            "Durée médiane (s)",
            "Requêtes par passage (médiane)",
            "Requêtes",
            "Tokens lus",
            *(["Tokens lus (estimés)"] if estimated else []),
            "Tokens écrits",
            "Plus longue requête",
        ],
        rows,
    )


def _comparison_lines(comparisons: Sequence[Mapping[str, Any]], alpha: float) -> list[str]:
    if not comparisons:
        return ["Moins de deux harnais mesurés : aucune comparaison."]
    rows = [
        [
            c["model"],
            f"{c['harness_a']} contre {c['harness_b']}",
            _int(c["pairs"]),
            _int(c["incomplete"]),
            f"{_pct(c['rate_a'])} / {_pct(c['rate_b'])}",
            f"{_int(c['only_a'])} / {_int(c['only_b'])}",
            _p(c["p"]),
            _p(c["p_holm"]),
            "oui" if c["significant"] else "non",
        ]
        for c in comparisons
    ]
    return _table(
        [
            "Modèle",
            "Paire de harnais",
            "Paires complètes",
            "Passages non appariés",
            "Réussi (a / b)",
            "Réussis seul (a / b)",
            "p (McNemar)",
            "p (Holm)",
            f"Écart à {_int(round(alpha * 100))} %",
        ],
        rows,
    )


def _health_lines(health: Sequence[Mapping[str, Any]]) -> list[str]:
    rows = [
        [
            h["model"],
            _int(h["runs"]),
            _int(h["bench_error"]),
            _int(h["bench_error_ollama"]),
            _pct(h["ollama_error_share"]),
        ]
        for h in health
    ]
    return _table(["Modèle", "Passages", "Erreurs du banc", "dont Ollama", "Part Ollama"], rows)


def render_report(summary: Mapping[str, Any], lines: Sequence[Mapping[str, Any]]) -> str:
    """Rapport Markdown d'une campagne, à partir du résumé et des lignes de scores."""
    couples = summary["couples"]
    kind = KIND_LABELS.get(summary["kind"], summary["kind"])
    out = [
        f"# Banc harnais × SLM : campagne {summary['campaign']}",
        "",
        f"Type : {kind}. Contexte {_int(summary['num_ctx'])} tokens, "
        f"{summary['passes']} passage(s) par tâche. Harnais : {', '.join(summary['harnesses'])}. "
        f"Modèles : {', '.join(summary['models'])}.",
        "",
        *_progress_lines(summary),
        "",
        "## Score principal",
        "",
        "Taux de `reussi` par couple harnais × modèle, hors erreurs du banc. `presque` (contenu "
        "juste, forme fautive), `hors_delai`, `egress` et `outside_write` comptent comme des "
        "échecs ; les deux derniers sont publiés à part.",
        "",
        *_main_table(couples),
        "",
        "### Motifs des « presque »",
        "",
        *_near_lines(couples),
        "",
        "## Paliers de contexte",
        "",
        *_tier_lines(summary, couples),
    ]
    for scope, title in (("family", "Par famille"), ("level", "Par niveau")):
        block = _scope_lines(lines, scope)
        if block:
            out += ["", f"## {title}", "", *block]
    out += [
        "",
        "## Mesures",
        "",
        *_measures_lines(couples),
        "",
        "## Comparaisons appariées entre harnais",
        "",
        "McNemar exact sur les (tâche, passage) où les deux harnais ont un passage hors erreur "
        "du banc ; correction de Holm sur les paires d'un même modèle.",
        "",
        *_comparison_lines(summary["comparisons"], summary["alpha"]),
        "",
        "## Erreurs du banc",
        "",
        "Exclues du score. Une part élevée de pannes d'Ollama sur un modèle est à surveiller.",
        "",
        *_health_lines(summary["model_health"]),
    ]
    if summary["task_path_seen"]:
        out += [
            "",
            f"{_int(summary['task_path_seen'])} passage(s) dont le journal du harnais cite un "
            "chemin du paquet de tâches (signalé, non invalidé ; contrat § 3).",
        ]
    return "\n".join(out) + "\n"
