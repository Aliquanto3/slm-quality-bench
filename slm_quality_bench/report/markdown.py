"""Rapport Markdown en français (AD-6) : produit depuis le résumé ``qb.report/1`` ou ``/2`` seul, sans
texte de question, sortie de modèle ni identifiant de question. Nombres au format français."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

NBSP = " "
NNBSP = " "
DASH = "—"
TRACK_LABELS = {
    "think_off": "Piste sans réflexion (think_off)",
    "think_on": "Piste avec réflexion (think_on)",
}
USAGE_LABELS = {
    "reasoning": "Raisonnement",
    "instructions": "Suivi de consignes",
    "tools": "Appels d'outils",
    "extraction": "Extraction structurée",
    "rag": "Questions sur documents (RAG)",
    "abstention": "Abstention",
    "writing": "Rédaction",
}
SIGN_TEST_NOTE = (
    "Pour les paires dont l'erreur-type groupée est nulle avec une différence non nulle, le "
    "test z est indéfini : `p` vient alors du test exact des signes sur les différences "
    "moyennes par groupe non nulles (binomiale de paramètre 1/2)."
)
METHOD_LABELS = {
    "mcnemar": "McNemar exact apparié, intervalle de Wilson",
    "paired_z": (
        "test z sur la différence appariée (erreur-type groupée), intervalle moyenne ± z·ET, "
        "IC bootstrap apparié de la différence"
    ),
}
METRIC_LABELS = {"instructions_followed": "part de consignes suivies", "f1": "F1"}
CONCLUSION_LABELS = {
    "inconclusive": "sans conclusion (moins de 8 modèles mesurés)",
    "investigate": "ρ négatif : enquête nécessaire",
    "concordant": "concordant (ρ significativement positif)",
    "not_significant": "non significatif (ne disqualifie pas le banc)",
}
VARIANT_LABELS = {"reasoning": "en raisonnement", "non_reasoning": "sans raisonnement"}


# -- Nombres au format français -------------------------------------------------------------


def fr_decimal(value: float | None, digits: int = 3) -> str:
    """``0,624`` ; ``—`` si indéfini."""
    if value is None:
        return DASH
    text = f"{value:.{digits}f}"
    if text.startswith("-") and float(text) == 0:
        text = text[1:]
    return text.replace("-", "−").replace(".", ",")


def fr_percent(value: float | None, digits: int = 1) -> str:
    """``62,4 %`` (espace insécable) ; ``—`` si indéfini."""
    if value is None:
        return DASH
    return f"{fr_decimal(value * 100, digits)}{NBSP}%"


def fr_points(value: float | None, digits: int = 1) -> str:
    """Différence en points de pourcentage, signée : ``+12,5 pts``."""
    if value is None:
        return DASH
    text = fr_decimal(value * 100, digits)
    if not text.startswith("−") and text.strip("0,") != "":
        text = "+" + text
    return f"{text}{NBSP}pts"


def fr_int(value: int | None) -> str:
    """Entier à espace fine insécable : ``12 345``."""
    if value is None:
        return DASH
    return f"{value:,}".replace(",", NNBSP)


def fr_pvalue(value: float | None) -> str:
    if value is None:
        return DASH
    if value < 0.001:
        return f"<{NBSP}0,001"
    return fr_decimal(value, 3)


def fr_interval(low: float | None, high: float | None, *, points: bool = False) -> str:
    if low is None or high is None:
        return DASH
    if points:
        return f"[{fr_points(low)} ; {fr_points(high)}]"
    return f"[{fr_percent(low)} ; {fr_percent(high)}]"


def scope_title(track: str, usage: str | None) -> str:
    if usage is None:
        return f"{TRACK_LABELS[track]} : score global"
    label = USAGE_LABELS[usage]  # seule l'initiale passe en minuscule : « (RAG) » reste un sigle
    return f"{TRACK_LABELS[track]} : {label[0].lower()}{label[1:]}"


LLAMACPP_MARK = "‡"


def engine_mark(summary: Mapping[str, Any]) -> str:
    """``‡`` si la campagne est mesurée sous llama.cpp (AD-19), sinon chaîne vide (une campagne
    Ollama ne porte aucune marque)."""
    return LLAMACPP_MARK if "engine" in summary else ""


def mark_suffix(mark: str) -> str:
    """Marque à coller après un tag : ``NBSP‡`` ou rien."""
    return f"{NBSP}{mark}" if mark else ""


def _tag(model: str, mark: str = "") -> str:
    """Tag en code suivi de la marque du moteur : chaque mention d'un modèle dans le rapport
    d'une campagne llama.cpp porte ``‡`` (AD-19)."""
    return f"`{model}`{mark_suffix(mark)}"


def engine_note(engine: Mapping[str, Any]) -> str:
    """Note de la marque ‡ : moteur, avertissement de comparabilité et écart de calibration
    mesuré par la story 4.1 (ou son absence). Aucun score n'est corrigé."""
    version = engine["version"]
    where = "llama.cpp" + (f" (`{version}`)" if version else "")
    gap = engine["calibration_gap"]
    if gap is None:
        measured = "écart de calibration non encore mesuré"
    else:
        measured = (
            f"écart de calibration mesuré sur `{gap['model']}` (même modèle, deux moteurs ; "
            f"relevé du {gap['date']}, source `{gap['source']}`) : "
            f"{fr_points(gap['global_points'] / 100)} au score global, IC à 95 % "
            f"{fr_interval(gap['ci_low'] / 100, gap['ci_high'] / 100, points=True)} "
            "(llama.cpp moins Ollama)"
        )
    return (
        f"{LLAMACPP_MARK} Résultat mesuré sous {where} et non sous Ollama : à ne comparer aux "
        f"scores Ollama qu'avec cet écart en tête ; {measured}. Aucun score n'est corrigé par "
        "cet écart."
    )


def chart_name(track: str, usage: str | None) -> str:
    return f"{track}-{usage or 'global'}.svg"


# -- Tableaux -------------------------------------------------------------------------------


def _table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return lines


OFFICE_UNFIT = "hors usage"


def office_unfit(summary: Mapping[str, Any]) -> frozenset[str]:
    """Modèles marqués « hors usage » par le registre (règle du 2026-10-29)."""
    return frozenset(
        m["tag"]
        for m in summary["models"]
        if m.get("office_use") is not None and not m["office_use"]["fit"]
    )


def _office_cell(model: Mapping[str, Any]) -> str:
    office = model.get("office_use")
    if office is None:
        return DASH
    if office["fit"]:
        return "oui"
    return f"**{OFFICE_UNFIT}** : {office['reason']} (décision du {office['decided']})"


def _models_table(
    scope: Mapping[str, Any], unfit: frozenset[str] = frozenset(), mark: str = ""
) -> list[str]:
    entries = sorted(
        scope["models"],
        key=lambda e: (e["group"] is None, e["group"] or 0, -(e["mean"] or 0.0)),
    )
    rows = [
        [
            DASH if e["group"] is None else str(e["group"]),
            DASH if e["rank"] is None else str(e["rank"]),
            _tag(e["model"], mark) + (f" ({OFFICE_UNFIT})" if e["model"] in unfit else ""),
            fr_percent(e["mean"]),
            fr_interval(e["ci_low"], e["ci_high"]),
            fr_interval(e["sim_ci_low"], e["sim_ci_high"]),
            fr_decimal(e["se"], 3),
            fr_int(e["n"]),
            f"{fr_percent(e['mean_all'])} ({fr_int(e['n_all'])})",
            fr_percent(e["coverage"]) + ("" if e["eligible"] else " (hors classement)"),
            fr_int(e["excluded"]),
            f"{fr_int(e['context_exceeded_model'])} / {fr_int(e['context_exceeded_bench'])}",
            f"{fr_percent(e['truncation_rate'])} ({fr_int(e['truncated'])}/{fr_int(e['graded'])})",
        ]
        for e in entries
    ]
    headers = [
        "Groupe",
        "Rang",
        "Modèle",
        "Score (unités communes)",
        "IC 95 %",
        "IC simultané",
        "ET groupée",
        "Unités communes",
        "Score (toutes unités définies)",
        "Couverture",
        "Exclues",
        "Contexte dépassé : modèle / banc",
        "Troncature",
    ]
    return _table(headers, rows)


def _comparisons_table(scope: Mapping[str, Any], mark: str = "") -> list[str]:
    binary = scope["method"] == "mcnemar"
    headers = ["Modèle", "Unités", "Différence", "ET appariée", "IC 95 %"]
    headers += ["b", "c"] if binary else ["IC bootstrap"]
    headers += ["Corrélation", "p", "p (Holm)", "Distingué"]
    rows = []
    for c in scope["comparisons"]:
        row = [
            _tag(c["model"], mark),
            fr_int(c["n"]),
            fr_points(c["diff"]),
            fr_decimal(c["se"], 3),
            fr_interval(c["ci_low"], c["ci_high"], points=True),
        ]
        if binary:
            row += [fr_int(c["b"]), fr_int(c["c"])]
        else:
            row += [fr_interval(c["bootstrap_ci_low"], c["bootstrap_ci_high"], points=True)]
        row += [
            fr_decimal(c["correlation"], 2),
            fr_pvalue(c["p"]),
            fr_pvalue(c["p_holm"]),
            "oui" if c["reject"] else "non",
        ]
        rows.append(row)
    lines = _table(headers, rows)
    if any(c["p_method"] == "sign" for c in scope["comparisons"]):
        lines += ["", SIGN_TEST_NOTE]
    return lines


def _matrix_lines(scope: Mapping[str, Any], mark: str = "") -> list[str]:
    wins = []
    for pair in scope["matrix"]:
        if not pair["reject"] or pair["diff"] is None or pair["diff"] == 0:
            continue
        winner, loser = (pair["a"], pair["b"]) if pair["diff"] > 0 else (pair["b"], pair["a"])
        wins.append(
            f"- {_tag(winner, mark)} devant {_tag(loser, mark)} ({fr_points(abs(pair['diff']))}, "
            f"p BH {fr_pvalue(pair['p_bh'])})"
        )
    if not wins:
        wins = ["Aucune paire distinguée après correction de Benjamini-Hochberg."]
    if any(pair["p_method"] == "sign" for pair in scope["matrix"]):
        wins += ["", SIGN_TEST_NOTE]
    return wins


def _continuous_lines(block: Mapping[str, Any], mark: str = "") -> list[str]:
    label = METRIC_LABELS[block["metric"]]
    lines = [
        f"Métrique continue : {label} (`{block['metric']}`), meneur "
        f"{DASH if block['leader'] is None else _tag(block['leader'], mark)}.",
        "",
    ]
    rows = [
        [
            _tag(e["model"], mark),
            fr_percent(e["mean"]),
            fr_int(e["n"]),
            f"{fr_percent(e['mean_all'])} ({fr_int(e['n_all'])})",
            fr_percent(e["coverage"]) + ("" if e["eligible"] else " (hors classement)"),
            fr_int(e["excluded"]),
        ]
        for e in block["models"]
    ]
    lines += _table(
        [
            "Modèle",
            "Moyenne (unités communes)",
            "Unités communes",
            "Moyenne (toutes)",
            "Couverture",
            "Exclues",
        ],
        rows,
    )
    if block["comparisons"]:
        lines += ["", "Différence au meneur, IC bootstrap apparié à 95 % :", ""]
        rows = [
            [
                _tag(c["model"], mark),
                fr_int(c["n"]),
                fr_points(c["diff"]),
                fr_interval(c["bootstrap_ci_low"], c["bootstrap_ci_high"], points=True),
            ]
            for c in block["comparisons"]
        ]
        lines += _table(["Modèle", "Unités", "Différence", "IC bootstrap"], rows)
    return lines


def _scope_lines(
    track: str,
    scope: Mapping[str, Any],
    level: str,
    unfit: frozenset[str] = frozenset(),
    mark: str = "",
) -> list[str]:
    usage = scope["usage"]
    title = "Score global" if usage is None else f"{USAGE_LABELS[usage]} (`{usage}`)"
    leader = scope["leader"]
    lines = [
        f"{level} {title}",
        "",
        f"Méthode : {METHOD_LABELS[scope['method']]}. Unités : {fr_int(scope['units'])}, dont "
        f"{fr_int(scope['common_units'])} communes aux modèles classés (classement, meneur et "
        f"comparaisons). Meneur : {DASH if leader is None else _tag(leader, mark)}.",
        "",
    ]
    ineligible = [e for e in scope["models"] if not e["eligible"]]
    if ineligible:
        names = ", ".join(
            f"{_tag(e['model'], mark)} ({fr_percent(e['coverage'])})" for e in ineligible
        )
        lines += [
            f"Avertissement : hors classement, couverture sous le seuil : {names}. Leur score "
            "sur leurs seules unités définies est publié sans rang, groupe ni comparaison.",
            "",
        ]
    lines += [
        f"![{scope_title(track, usage)}](charts/{chart_name(track, usage)})",
        "",
    ]
    lines += _models_table(scope, unfit, mark)
    if scope["comparisons"]:
        lines += [
            "",
            "Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du "
            "périmètre) :",
            "",
        ]
        lines += _comparisons_table(scope, mark)
    lines += ["", "Matrice exploratoire « qui bat qui » (BH) :", ""]
    lines += _matrix_lines(scope, mark)
    if scope["continuous"] is not None:
        lines += [""] + _continuous_lines(scope["continuous"], mark)
    return lines + [""]


def _k_lines(block: Mapping[str, Any], mark: str = "") -> list[str]:
    lines = ["### Conclusion transversale (k̂_Bonferroni)", ""]
    if block["leader"] is None or not block["models"]:
        return lines + ["Sans objet : moins de deux modèles comparables.", ""]
    lines += [
        f"Nombre d'usages, sur {fr_int(block['usages'])}, où le meneur global "
        f"{_tag(block['leader'], mark)} bat chaque modèle au seuil α/m = "
        f"{fr_decimal(block['alpha_per_test'], 4)} :",
        "",
    ]
    rows = [
        [_tag(m["model"], mark), f"{fr_int(m['wins'])} / {fr_int(m['tests'])}"]
        for m in block["models"]
    ]
    return lines + _table(["Modèle", "Usages gagnés"], rows) + [""]


def _spearman_lines(block: Mapping[str, Any], mark: str = "") -> list[str]:
    lines = ["### Validation externe (Spearman contre l'indice AA)", ""]
    variant = VARIANT_LABELS[block["variant"]]
    if block["status"] == "absent":
        lines += [f"Indice AA absent : aucune référence pour l'indice {variant}.", ""]
        return lines + _aa_columns_lines(block, mark)
    lines += [
        f"Indice AA {variant}, modèles mesurés appariés par tag : {fr_int(block['n'])}.",
        "",
        f"- ρ = {fr_decimal(block['rho'], 3)}, p unilatérale = {fr_pvalue(block['p'])}, "
        f"IC bootstrap à 95 % [{fr_decimal(block['ci_low'], 3)} ; "
        f"{fr_decimal(block['ci_high'], 3)}]",
        f"- Conclusion : {CONCLUSION_LABELS[block['conclusion']]}.",
        "",
    ]
    return lines + _aa_columns_lines(block, mark)


def _aa_columns_lines(block: Mapping[str, Any], mark: str = "") -> list[str]:
    """Colonne de référence et colonne « dernière version » (story 1.2) ; vide sans ces champs."""
    if "rows" not in block:
        return []
    latest = block["latest"]
    reference_label = "AA référence" + (f" v{block['version']}" if "version" in block else "")
    headers = ["Modèle", "Score global", reference_label]
    if latest["status"] != "absent":
        headers.append(f"AA dernière version v{latest['version']}")
    rows = []
    for row in block["rows"]:
        cells = [
            _tag(row["model"], mark),
            fr_percent(row["mean"]),
            fr_decimal(row["reference"], 1),
        ]
        if latest["status"] != "absent":
            cells.append(fr_decimal(row["latest"], 1))
        rows.append(cells)
    lines = _table(headers, rows) + [""]
    if latest["status"] == "absent":
        return lines + ["Aucun relevé d'une version plus récente que la référence.", ""]
    title = f"Dernière version v{latest['version']} (relevé du {latest['date']})"
    if latest["status"] == "too_few":
        return lines + [
            f"{title}, modèles mesurés appariés par tag : {fr_int(latest['n'])}.",
            "",
            "- Corrélation : trop peu de modèles notés (au moins 3 attendus).",
            "",
        ]
    return lines + [
        f"{title}, modèles mesurés appariés par tag : {fr_int(latest['n'])}.",
        "",
        f"- ρ = {fr_decimal(latest['rho'], 3)}, p unilatérale = {fr_pvalue(latest['p'])}, "
        f"IC bootstrap à 95 % [{fr_decimal(latest['ci_low'], 3)} ; "
        f"{fr_decimal(latest['ci_high'], 3)}]",
        f"- Conclusion : {CONCLUSION_LABELS[latest['conclusion']]}.",
        "",
    ]


def render(summary: Mapping[str, Any]) -> str:
    """Rapport Markdown complet de la campagne."""
    completeness = summary["completeness"]
    method = summary["method"]
    lines = [f"# Rapport de la campagne {summary['campaign']}", ""]
    if summary["partial"]:
        lines += [
            "> **Rapport partiel** : lignes manquantes, discordantes ou en attente du juge "
            "écartées et comptées (voir « Complétude »).",
            "",
        ]
    lines += [
        f"Jeu `{summary['set']['id']}` (empreinte `{summary['set']['hash'][:12]}`), manifeste "
        f"de génération `{summary['generation_manifest'][:12]}`, "
        f"{fr_int(summary['k'])} tirage(s) par question. Seuil α = "
        f"{fr_decimal(method['alpha'], 2)} ; bootstrap : {fr_int(method['bootstrap_resamples'])} "
        f"tirages, graine {method['bootstrap_seed']}.",
        "",
        "Unité statistique : (modèle, piste, unité) ; les questions d'une unité sont agrégées "
        "par minimum, puis les seeds par moyenne. Une unité sans score (erreur du banc, contexte "
        "du banc dépassé ; avec --partial, ligne absente, discordante ou en attente du juge) est "
        "écartée et comptée dans « Exclues ». Un contexte du modèle dépassé (le prompt seul ne "
        "tient pas dans son contexte maximal déclaré, moins une marge de 256 tokens) vaut un "
        "échec (score 0) ; un dépassement dû au plafond de réponse, au palier ou au plafond de "
        "la configuration est un contexte du banc dépassé. Un modèle est classé sur un "
        "périmètre si sa couverture (unités définies sur unités du périmètre) atteint "
        f"{fr_percent(method['common_min_coverage'])}. Le classement, le meneur, les groupes "
        "indiscernables, les comparaisons et la corrélation de Spearman portent sur les modèles "
        "classés et sur les unités définies pour chacun d'eux ; le score sur toutes les unités "
        "définies de chaque modèle est publié à côté, avec son effectif et sa couverture.",
        "",
    ]
    for excluded in method.get("excluded_sources", []):
        lines += [
            f"Source `{excluded['source']}` exclue du score et de la couverture de tous les "
            f"modèles (décision du {excluded['decided']}) : {excluded['reason']}. Ses lignes "
            "restent générées, notées et exportées.",
            "",
        ]
    lines += [
        "## Complétude",
        "",
    ]
    rows = [
        ["Clés attendues", fr_int(completeness["expected"])],
        ["Lignes retenues", fr_int(completeness["retained"])],
        ["Génération manquante", fr_int(completeness["generation_missing"])],
        ["Génération discordante", fr_int(completeness["generation_discordant"])],
        ["Correction manquante", fr_int(completeness["grading_missing"])],
        ["Correction discordante", fr_int(completeness["grading_discordant"])],
        ["En attente du juge", fr_int(completeness["awaiting_judgment"])],
        ["Configuration", "discordante" if completeness["config_discordant"] else "concordante"],
    ]
    lines += _table(["Contrôle", "Valeur"], rows) + ["", "## Modèles", ""]
    mark = engine_mark(summary)
    rows = [
        [
            _tag(m["tag"], mark),
            m["family"],
            ", ".join(m["tracks"]),
            f"`{m['digest'].split(':')[-1][:12]}`",
            _office_cell(m),
        ]
        for m in summary["models"]
    ]
    lines += _table(["Modèle", "Famille", "Pistes", "Empreinte", "Usage bureautique"], rows)
    lines += [""]
    if mark:
        lines += [f"> {engine_note(summary['engine'])}", ""]
    silent = [m for m in summary["models"] if m.get("silent_truncations")]
    if silent:
        counts = ", ".join(
            f"{_tag(m['tag'], mark)} {fr_int(m['silent_truncations'])}" for m in silent
        )
        lines += [
            "Prompts tronqués en silence par Ollama, reclassés en dépassement de contexte à "
            f"limite du banc (unités nulles, hors comparaisons) : {counts}.",
            "",
        ]
    unfit = office_unfit(summary)
    if unfit:
        names = ", ".join(_tag(tag, mark) for tag in sorted(unfit))
        lines += [
            f"Modèles {OFFICE_UNFIT} (règle du 2026-10-29 : au moins 1 Gio de VRAM libre aux "
            "paliers 8 192 et 16 384, au plus 20 h projetées) : "
            f"{names}. Leurs scores sont publiés et classés comme les autres ; ils sont à "
            "exclure des recommandations.",
            "",
        ]
    for block in summary["tracks"]:
        lines += [f"## {TRACK_LABELS[block['track']]}", ""]
        for scope in block["scopes"]:
            lines += _scope_lines(
                block["track"],
                scope,
                "###" if scope["usage"] is None else "####",
                unfit,
                mark,
            )
        lines += _k_lines(block["k_bonferroni"], mark)
        lines += _spearman_lines(block["spearman"], mark)
    aa = summary["aa_reference"]
    lines += ["## Références", ""]
    if aa is None:
        lines += ["Indice AA absent : aucun fichier `references/aa-AAAA-MM-JJ.json`."]
    else:
        version = f" v{aa['version']} (référence)" if "version" in aa else ""
        lines += [f"Indice AA{version} du {aa['date']} : `{aa['path']}` (sha256 `{aa['sha256']}`)."]
        latest = aa.get("latest")
        if latest is not None:
            lines += [
                "",
                f"Indice AA v{latest['version']} (dernière version) du {latest['date']} : "
                f"`{latest['path']}` (sha256 `{latest['sha256']}`).",
            ]
    for warning in summary.get("aa_warnings", []):
        lines += ["", f"Avertissement : {warning}"]
    return "\n".join(lines).rstrip("\n") + "\n"
