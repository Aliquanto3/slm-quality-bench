"""Rendus français de la calibration du juge (CAP-6), nombres au format français.

- ``render_calibration`` : ``calibration-report.md`` depuis le seul rapport JSON (aucun texte de
  question ni de réponse, aucune date).
- ``render_labels_todo`` : ``labels-todo-<c>.md``, seul fichier qui contient la consigne, la
  réponse et le critère de chaque item à étiqueter (hors dépôt, sous ``data/``).
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

from .markdown import DASH, NBSP, fr_decimal, fr_int, fr_interval, fr_percent, fr_points

STATUS_LABELS = {
    "present": "présent",
    "absent": "absent",
    "discordant": "discordant (autre manifeste de génération) : exclu",
    "computed": "simulée",
    "not_simulable": "non simulable",
}
STABILITY_LABELS = {
    "computed": "mesurée",
    "replay_absent": "rejeu absent",
    "judge_absent": "juge absent",
    "judge_discordant": "juge discordant (exclu)",
    "not_comparable": "rejeu non comparable",
}
NOT_SET = "seuil non fixé"
NO_LABELS = "étiquettes absentes"


def _table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return lines


def _usd(value: float | None, digits: int = 4) -> str:
    return DASH if value is None else f"{fr_decimal(value, digits)}{NBSP}$"


def _label_name(entry_id: str) -> str:
    return f"`{entry_id}`"


def _agreement_cell(block: Mapping[str, Any], labels_used: int) -> str:
    if labels_used == 0:
        return NO_LABELS
    if block["n"] == 0:
        return f"{DASH} (0 étiquette notée)"
    return (
        f"{fr_percent(block['rate'])} {fr_interval(block['ci_low'], block['ci_high'])} "
        f"(n = {fr_int(block['n'])})"
    )


def _bias_cell(block: Mapping[str, Any], labels_used: int) -> str:
    if labels_used == 0:
        return NO_LABELS
    return fr_points(block["bias"])


def _threshold_cell(value: bool | None) -> str:
    if value is None:
        return NOT_SET
    return "oui" if value else "non"


def _header(report: Mapping[str, Any]) -> list[str]:
    units, labels, settings = report["units"], report["labels"], report["settings"]
    lines = [
        f"# Calibration du juge : campagne `{report['campaign']}`",
        "",
        f"Manifeste de génération : `{report['generation_manifest']}`.",
        "",
        f"- Unités jugeables (critères des réponses de rédaction `ok`) : {fr_int(units['total'])}"
        f", dont {fr_int(units['qwen'])} de modèles Qwen et {fr_int(units['non_qwen'])} d'autres "
        f"familles, {fr_int(units['counting'])} critères de comptage ; {fr_int(units['responses'])}"
        f" réponses de {fr_int(units['models'])} modèles.",
        "- Seuil d'accord minimal : "
        + (NOT_SET if settings["min_agreement"] is None else fr_percent(settings["min_agreement"]))
        + " ; biais Qwen maximal : "
        + (
            NOT_SET
            if settings["max_qwen_bias"] is None
            else fr_points(settings["max_qwen_bias"]).lstrip("+")
        )
        + ".",
        f"- Projection du coût sur {fr_int(settings['projected_judgments'])} jugements.",
        "",
        "## Étiquettes",
        "",
    ]
    if not labels["file_present"]:
        lines.append("Étiquettes absentes : `calibration/labels.jsonl` n'existe pas.")
    else:
        lines += [
            f"- Lignes de `calibration/labels.jsonl` : {fr_int(labels['lines'])}.",
            f"- Retenues pour l'accord : {fr_int(labels['used'])} ({fr_int(labels['true'])} "
            f"vraies, {fr_int(labels['false'])} fausses).",
            f"- À étiqueter (`label` nul) : {fr_int(labels['to_label'])} ; indécidables : "
            f"{fr_int(labels['undecidable'])} ; d'autres campagnes : "
            f"{fr_int(labels['other_campaigns'])} (ignorées).",
            f"- Auteurs : {fr_int(labels['authors'])} ; clés étiquetées par au moins deux "
            f"auteurs : {fr_int(labels['multi_annotated'])} ; égalités sans étiquette de "
            f"référence : {fr_int(labels['ties'])}.",
        ]
        if labels["used"] == 0:
            lines += ["", "Étiquettes absentes : aucune étiquette vraie ou fausse à comparer."]
    return lines


def _judges(report: Mapping[str, Any]) -> list[str]:
    lines = ["", "## Dossiers de jugement", ""]
    if not report["judges"]:
        return lines + ["Aucun dossier `judgment-<id>/`."]
    rows = [
        [
            _label_name(j["id"]),
            STATUS_LABELS[j["status"]],
            fr_int(j["lines"]),
            fr_int(j["collected_batches"]),
            DASH if j["manifest"] is None else f"`{j['manifest'][:12]}`",
        ]
        for j in report["judges"]
    ]
    return lines + _table(["Juge", "Statut", "Lignes", "Lots relevés", "Manifeste"], rows)


def _configurations(report: Mapping[str, Any]) -> list[str]:
    used = report["labels"]["used"]
    lines = [
        "",
        "## Configurations",
        "",
        "Accord sur les unités étiquetées vraies ou fausses que la configuration a notées d'un "
        "verdict booléen, intervalle de Wilson à 95 %. Biais Qwen = accord sur les réponses de "
        "modèles Qwen − accord sur les autres. La cascade se lit par marge (section suivante). "
        "L'accord est calculé sans pondération sur l'échantillon étiqueté (stratifié : moitié "
        "Qwen, parts égales par modèle) : ce n'est pas une estimation pour toute la campagne.",
        "",
    ]
    headers = [
        "Configuration",
        "Statut",
        "Couverture",
        "Erreurs",
        "Coût total",
        "Coût projeté",
        "Accord",
        "Biais Qwen",
        "Accord (comptage)",
        "Accord ≥ seuil",
        "Biais ≤ seuil",
    ]
    rows = []
    for entry in report["configurations"]:
        if entry["kind"] == "cascade":
            margins = report[entry.get("section", "cascade")]["margins"]
            note = (
                f"{fr_int(len(margins))} marges, voir « Cascade »"
                if entry["status"] == "computed"
                else STATUS_LABELS[entry["status"]]
            )
            rows.append([_label_name(entry["id"]), note] + [DASH] * (len(headers) - 2))
            continue
        if entry["status"] != "present":
            rows.append(
                [_label_name(entry["id"]), STATUS_LABELS[entry["status"]]]
                + [DASH] * (len(headers) - 2)
            )
            continue
        cov, cost, adm = entry["coverage"], entry["cost"], entry["admissibility"]
        rows.append(
            [
                _label_name(entry["id"]),
                STATUS_LABELS["present"],
                f"{fr_int(cov['lines'])}/{fr_int(cov['units'])} ({fr_percent(cov['share'])})",
                _errors_cell(cov),
                _usd(cost["total_usd"]),
                _usd(cost["projected_usd"], 2),
                _agreement_cell(entry["agreement"], used),
                _bias_cell(entry["qwen_bias"], used),
                _agreement_cell(entry["counting"]["counting"], used),
                _threshold_cell(adm["agreement"]),
                _threshold_cell(adm["qwen_bias"]),
            ]
        )
    return lines + _table(headers, rows)


def _errors_cell(cov: Mapping[str, Any]) -> str:
    """Erreurs, et refus du modèle à part s'il y en a (story I : jamais un verdict faux)."""
    if "refusals" not in cov:
        return fr_int(cov["errors"])
    return f"{fr_int(cov['errors'])} + {fr_int(cov['refusals'])} refus"


def _jury(report: Mapping[str, Any]) -> list[str]:
    """Section « Jury » (``calibrate --jury``) ; rien sans le bloc ``jury``."""
    block = report.get("jury")
    if block is None:
        return []
    used = report["labels"]["used"]
    lines = [
        "",
        "## Jury",
        "",
        "Juges demandés par `--jury`, dans l'ordre donné : accord avec les étiquettes humaines "
        "(unités étiquetées à verdict booléen, Wilson à 95 %) et refus du modèle (lignes sans "
        "verdict, hors de l'accord, jamais comptées comme un verdict faux).",
        "",
    ]
    rows = []
    for entry in block["judges"]:
        if entry["status"] != "present":
            rows.append([_label_name(entry["id"]), STATUS_LABELS[entry["status"]], DASH, DASH])
            continue
        rows.append(
            [
                _label_name(entry["id"]),
                STATUS_LABELS["present"],
                _agreement_cell(entry["agreement"], used),
                f"{fr_int(entry['refusals'])}/{fr_int(entry['lines'])} "
                f"({fr_percent(entry['refusal_rate'])})",
            ]
        )
    lines += _table(["Juge", "Statut", "Accord avec les étiquettes", "Refus"], rows)
    if block["pairs"]:
        lines += [
            "",
            "Accord entre juges (unités où les deux ont un verdict booléen) :",
            "",
        ]
        pair_rows = [
            [
                " / ".join(_label_name(j) for j in pair["judges"]),
                fr_int(pair["n"]),
                (
                    DASH
                    if pair["rate"] is None
                    else f"{fr_percent(pair['rate'])} "
                    f"{fr_interval(pair['ci_low'], pair['ci_high'])}"
                ),
            ]
            for pair in block["pairs"]
        ]
        lines += _table(["Juges", "Unités", "Accord"], pair_rows)
    return lines


def _detail_rows(entry_id: str, block: Mapping[str, Any]) -> list[list[str]]:
    rows = []
    agreement = block["agreement"]
    groups = (
        ("toutes", agreement),
        ("Qwen", block["qwen_bias"]["qwen"]),
        ("non-Qwen", block["qwen_bias"]["non_qwen"]),
        ("comptage", block["counting"]["counting"]),
        ("hors comptage", block["counting"]["other"]),
    )
    for name, item in groups:
        rows.append(
            [
                _label_name(entry_id),
                name,
                fr_int(item["labeled"]),
                fr_int(item["n"]),
                fr_percent(item["rate"]),
                fr_interval(item["ci_low"], item["ci_high"]),
                f"{fr_int(item['lenient'])} ({fr_percent(item['lenient_rate'])})",
                f"{fr_int(item['severe'])} ({fr_percent(item['severe_rate'])})",
                fr_int(item["labeled_without_line"]),
                fr_int(item["labeled_error"]),
            ]
        )
    return rows


def _details(report: Mapping[str, Any]) -> list[str]:
    lines = ["", "## Détail de l'accord", ""]
    if report["labels"]["used"] == 0:
        return lines + [f"{NO_LABELS[0].upper()}{NO_LABELS[1:]} : accord non mesuré."]
    lines += [
        "Indulgence : juge vrai, humain faux. Sévérité : juge faux, humain vrai. Parts sur "
        "les unités mesurées.",
        "",
    ]
    rows = []
    for entry in report["configurations"]:
        if entry["kind"] == "judge" and entry["status"] == "present":
            rows += _detail_rows(entry["id"], entry)
    for key in ("cascade", "cascade_opus"):
        for entry in report[key]["margins"]:
            rows += _detail_rows(entry["id"], entry)
    headers = [
        "Configuration",
        "Groupe",
        "Étiquetées",
        "Mesurées",
        "Accord",
        "IC 95 %",
        "Indulgence",
        "Sévérité",
        "Sans ligne",
        "En erreur",
    ]
    return lines + _table(headers, rows)


TYPE_LABELS = {
    "comptage": "comptage",
    "interdit": "interdit (absence demandée)",
    "forme": "forme",
    "registre": "registre et ton",
    "contenu": "contenu",
}
STRATUM_LABELS = {"false": "faux (le jury dit faux)", "true": "vrai (le jury dit vrai)"}


def _measured(report: Mapping[str, Any]) -> list[tuple[str, Mapping[str, Any]]]:
    """Configurations mesurées (juges présents, puis chaque marge des cascades) : identifiant et
    bloc de mesures."""
    entries: list[tuple[str, Mapping[str, Any]]] = []
    for entry in report["configurations"]:
        if entry["kind"] == "judge" and entry["status"] == "present":
            entries.append((entry["id"], entry))
    for key in ("cascade", "cascade_opus"):
        entries += [(entry["id"], entry) for entry in report[key]["margins"]]
    return entries


def _rate_ci(rate: float | None, low: float | None, high: float | None) -> str:
    if rate is None:
        return DASH
    return f"{fr_percent(rate)} {fr_interval(low, high)}"


def _classes(report: Mapping[str, Any]) -> list[str]:
    lines = ["", "## Classes et accord corrigé du hasard", ""]
    if report["labels"]["used"] == 0:
        return lines + [f"{NO_LABELS[0].upper()}{NO_LABELS[1:]} : classes non mesurées."]
    lines += [
        "Mesures brutes (non pondérées). Classe positive : étiquette humaine vraie. VP : juge vrai, humain vrai ; FN : juge faux, "
        "humain vrai ; FP : juge vrai, humain faux ; VN : juge faux, humain faux. TPR = VP/(VP+FN), "
        "part des critères vrais que le juge reconnaît vrais, et TNR = VN/(VN+FP), part des "
        "critères faux qu'il reconnaît faux, ne dépendent pas de la part de vrais dans l'échantillon, alors que "
        "l'accord brut en dépend : avec une forte part de vrais, un juge qui répond toujours « vrai "
        "» a déjà un accord élevé. π de Scott : accord corrigé du hasard (marge commune des deux "
        "évaluateurs). Intervalles de Wilson à 95 %. Un petit effectif donne un intervalle large.",
        "",
    ]
    headers = ["Configuration", "VP", "FN", "FP", "VN", "TPR [IC]", "TNR [IC]", "Accord [IC]", "π"]
    rows = []
    for entry_id, block in _measured(report):
        c = block["classes"]
        rows.append(
            [
                _label_name(entry_id),
                fr_int(c["tp"]),
                fr_int(c["fn"]),
                fr_int(c["fp"]),
                fr_int(c["tn"]),
                _rate_ci(c["tpr"], c["tpr_ci_low"], c["tpr_ci_high"]),
                _rate_ci(c["tnr"], c["tnr_ci_low"], c["tnr_ci_high"]),
                _rate_ci(c["accuracy"], c["accuracy_ci_low"], c["accuracy_ci_high"]),
                fr_decimal(c["scott_pi"]),
            ]
        )
    return lines + _table(headers, rows)


def _qwen_bias(report: Mapping[str, Any]) -> list[str]:
    lines = ["", "## Biais Qwen avec intervalle de Newcombe", ""]
    if report["labels"]["used"] == 0:
        return lines + [f"{NO_LABELS[0].upper()}{NO_LABELS[1:]} : biais non mesuré."]
    lines += [
        "Différence d'accord Qwen − non-Qwen en points de pourcentage, intervalle hybride de "
        "Newcombe (1998, méthode 10) bâti sur les bornes de Wilson. Un intervalle qui contient "
        "zéro ne permet pas de conclure à un biais.",
        "",
    ]
    rows = []
    for entry_id, block in _measured(report):
        bias = block["qwen_bias"]
        ci = bias["diff_ci"]
        rows.append(
            [
                _label_name(entry_id),
                f"{fr_int(bias['qwen']['agree'])}/{fr_int(bias['qwen']['n'])}",
                f"{fr_int(bias['non_qwen']['agree'])}/{fr_int(bias['non_qwen']['n'])}",
                fr_points(bias["bias"]),
                DASH if ci["low"] is None else fr_interval(ci["low"], ci["high"], points=True),
            ]
        )
    headers = ["Configuration", "Accord Qwen", "Accord non-Qwen", "Biais", "IC de Newcombe"]
    return lines + _table(headers, rows)


def _by_type(report: Mapping[str, Any]) -> list[str]:
    lines = ["", "## Par type de critère", ""]
    if report["labels"]["used"] == 0:
        return lines + [f"{NO_LABELS[0].upper()}{NO_LABELS[1:]} : types non mesurés."]
    lines += [
        "Type tiré du texte du critère par une heuristique (comptage, interdit, forme, registre, "
        "contenu ; premier qui s'applique). Effectif n toujours affiché : un petit effectif donne "
        "un intervalle large, à lire avec prudence.",
        "",
    ]
    rows = []
    for entry_id, block in _measured(report):
        for name in TYPE_LABELS:
            c = block["by_criterion_type"][name]
            rows.append(
                [
                    _label_name(entry_id),
                    TYPE_LABELS[name],
                    fr_int(c["n"]),
                    _rate_ci(c["accuracy"], c["accuracy_ci_low"], c["accuracy_ci_high"]),
                    _rate_ci(c["tpr"], c["tpr_ci_low"], c["tpr_ci_high"]),
                    _rate_ci(c["tnr"], c["tnr_ci_low"], c["tnr_ci_high"]),
                ]
            )
    return lines + _table(["Configuration", "Type", "n", "Accord", "TPR", "TNR"], rows)


def _estimate_cell(item: Mapping[str, Any]) -> str:
    if item["value"] is None:
        return "non estimable"
    return f"{fr_percent(item['value'])} {fr_interval(item['ci_low'], item['ci_high'])}"


def _stratified(report: Mapping[str, Any]) -> list[str]:
    lines = ["", "## Mesures pondérées par strate", ""]
    block = report["stratified"]
    if block is None:
        return lines + ["Aucun tirage stratifié : pas de pondération."]
    if block["status"] == "jury_unavailable":
        jury = ", ".join(f"`{j}`" for j in block["jury"])
        return lines + [f"Jury ({jury}) indisponible : un juge est absent ou discordant."]
    if block["status"] == "empty_population":
        return lines + ["Aucune unité publique notée par tout le jury : pas de pondération."]
    jury = ", ".join(f"`{j}`" for j in block["jury"])
    lines += [
        "Pourquoi pondérer : les faux ont été tirés là où le jury dit déjà faux, donc la mesure "
        "brute flatte le TNR des juges du jury. La pondération redonne à chaque strate son poids "
        "dans l'ensemble des unités publiques ; les mesures brutes (sections précédentes) restent "
        "publiées à côté.",
        "",
        f"Jury : {jury}. Strates recalculées depuis les verdicts actuels : « faux » si plus de la "
        "moitié du jury dit faux. Intervalles de Wilson à 95 % sur un effectif efficace : le "
        "nombre d'unités étiquetées qui donnerait la même incertitude sans pondération, estimé "
        "par bootstrap stratifié "
        f"({fr_int(block['bootstrap']['resamples'])} tirages, graine {block['bootstrap']['seed']}) "
        "et jamais supérieur au nombre réel ; une strate unanime garde donc un intervalle de "
        "largeur non nulle.",
        "",
    ]
    strata_rows = [
        [
            STRATUM_LABELS[name],
            fr_int(item["population"]),
            fr_decimal(item["weight"], 4),
            fr_int(item["labeled"]),
            f"{fr_int(item['labeled_true'])} / {fr_int(item['labeled_false'])}",
        ]
        for name, item in block["strata"].items()
    ]
    lines += _table(
        ["Strate", "Unités (N_s)", "Poids (W_s)", "Étiquetées", "dont vraies / fausses"],
        strata_rows,
    )
    lines.append("")
    if block["sizes_match"] is False:
        mismatched = [item for item in block["recorded_sizes"] if item["matches"] is False]
        lines += [
            "**Attention** : les tailles de strate ont changé depuis le tirage (un juge du jury "
            "ajouté, relancé ou modifié, ou des unités notées autrement). Les poids ci-dessus "
            "viennent des verdicts actuels ; au tirage, "
            + " ; ".join(
                f"`{item['manifest']}` comptait {fr_int(item['false'])} unités « faux » et "
                f"{fr_int(item['true'])} « vrai »"
                for item in mismatched
            )
            + ". Vérifier l'écart avant de lire les mesures pondérées.",
            "",
        ]
    if block["unstratified_labeled"]:
        lines += [
            f"Unités étiquetées hors strate (privées ou jury sans verdict) : "
            f"{fr_int(block['unstratified_labeled'])}, ignorées.",
            "",
        ]
    lines.append(
        "Mesures pondérées (« non estimable » : une strate de poids non nul sans unité notée)."
    )
    lines.append("")
    rows = [
        [
            _label_name(entry["id"]),
            f"{fr_int(entry['n']['false'])} / {fr_int(entry['n']['true'])}",
            _estimate_cell(entry["accuracy"]),
            _estimate_cell(entry["tpr"]),
            _estimate_cell(entry["tnr"]),
        ]
        for entry in block["configurations"]
    ]
    return lines + _table(
        ["Configuration", "n (faux / vrai)", "Accord pondéré", "TPR pondéré", "TNR pondéré"], rows
    )


def _humans(report: Mapping[str, Any]) -> list[str]:
    lines = ["", "## Accord entre humains", ""]
    block = report["humans"]
    if block["status"] == "single_annotator":
        return lines + ["Un seul annotateur : accord entre humains non mesurable."]
    lines += [
        f"- Clés multi-annotées : {fr_int(block['units'])} ; annotateurs : "
        f"{fr_int(block['annotators'])} ({', '.join(f'`{a}`' for a in block['authors'])}) ; "
        f"égalités sans étiquette de référence : {fr_int(block['ties'])}.",
        f"- α de Krippendorff (nominal, vrai/faux ; « indécidable » = manquant) : "
        f"{fr_decimal(block['alpha'])} "
        + (
            DASH
            if block["alpha_ci_low"] is None
            else f"[{fr_decimal(block['alpha_ci_low'])} ; {fr_decimal(block['alpha_ci_high'])}]"
        )
        + f" (bootstrap des clés, {fr_int(block['bootstrap']['resamples'])} tirages, graine "
        f"{block['bootstrap']['seed']}).",
        "",
    ]
    rows = [
        [
            f"`{pair['a']}` / `{pair['b']}`",
            fr_int(pair["n"]),
            _rate_ci(pair["rate"], pair["ci_low"], pair["ci_high"]),
        ]
        for pair in block["pairs"]
    ]
    return lines + _table(["Paire d'annotateurs", "n", "Accord brut"], rows)


def _cascade(report: Mapping[str, Any], key: str = "cascade", fallback: str = "Haiku") -> list[str]:
    section = report[key]
    used = report["labels"]["used"]
    lines = ["", f"## Cascade Winnow → {fallback}", ""]
    if section["status"] != "computed":
        missing = ", ".join(f"`{j}`" for j in section["missing"])
        return lines + [f"Cascade non simulable : juge absent ou exclu ({missing})."]
    lines += [
        "Simulée hors ligne : probabilité de Winnow ≥ borne haute → vrai, ≤ borne basse → "
        f"faux, sinon (ou ligne en erreur, ou probabilité nulle) verdict de {fallback} de la "
        f"même clé. Coût = coût par jugement de {fallback} × escaladées. Aucune entrée n'est ajoutée à "
        "`judges.yaml`.",
        "",
    ]
    headers = [
        "Identifiant",
        "Marge",
        "Escaladées",
        "Sans repli",
        "Coût",
        "Coût projeté",
        "Accord",
        "Biais Qwen",
        "Accord (comptage)",
        "Accord ≥ seuil",
        "Biais ≤ seuil",
    ]
    rows = []
    for entry in section["margins"]:
        adm = entry["admissibility"]
        rows.append(
            [
                _label_name(entry["id"]),
                fr_decimal(entry["margin"], 2),
                f"{fr_int(entry['escalated'])}/{fr_int(entry['winnow_lines'])} "
                f"({fr_percent(entry['escalated_share'])})",
                fr_int(entry["escalated_without_fallback"]),
                _usd(entry["cost"]["total_usd"]),
                _usd(entry["cost"]["projected_usd"], 2),
                _agreement_cell(entry["agreement"], used),
                _bias_cell(entry["qwen_bias"], used),
                _agreement_cell(entry["counting"]["counting"], used),
                _threshold_cell(adm["agreement"]),
                _threshold_cell(adm["qwen_bias"]),
            ]
        )
    return lines + _table(headers, rows)


def _stability(report: Mapping[str, Any]) -> list[str]:
    lines = [
        "",
        "## Stabilité au rejeu",
        "",
        "Paire `<id>` / `<id>-replay` comparable si point d'accès, modèle, réglages, gabarit, "
        "poids, version du serveur et manifeste de génération sont égaux ; verdicts booléens "
        "des deux côtés. Le taux de verdicts inversés est la part de clés dont le verdict change "
        "au rejeu, avec le sens de l'inversion.",
        "",
    ]
    if not report["stability"]:
        return lines + ["Aucun juge présent."]
    rows = []
    for entry in report["stability"]:
        status = STABILITY_LABELS[entry["status"]]
        if entry["field"] is not None:
            status += f" (champ `{entry['field']}`)"
        computed = entry["status"] == "computed"
        rows.append(
            [
                _label_name(entry["judge"]),
                _label_name(entry["replay"]),
                status,
                fr_int(entry["n"]) if computed else DASH,
                fr_percent(entry["rate"]) if computed else DASH,
                fr_interval(entry["ci_low"], entry["ci_high"]) if computed else DASH,
                (
                    f"{fr_int(entry['changed'])} (vrai → faux {fr_int(entry['true_to_false'])}, "
                    f"faux → vrai {fr_int(entry['false_to_true'])})"
                    if computed
                    else DASH
                ),
                (
                    _rate_ci(entry["flip_rate"], entry["flip_ci_low"], entry["flip_ci_high"])
                    if computed
                    else DASH
                ),
                fr_int(entry["judge_only"]) if computed else DASH,
                fr_int(entry["replay_only"]) if computed else DASH,
            ]
        )
    headers = [
        "Juge",
        "Rejeu",
        "Statut",
        "Clés",
        "Identiques",
        "IC 95 %",
        "Changements",
        "Taux de verdicts inversés [IC]",
        "Juge seul",
        "Rejeu seul",
    ]
    return lines + _table(headers, rows)


def _proposal(report: Mapping[str, Any]) -> list[str]:
    lines = ["", "## Proposition", ""]
    proposal = report["proposal"]
    if proposal is None:
        return lines + [
            f"Aucune recommandation : {NOT_SET} (`--min-agreement` et `--max-qwen-bias` sont "
            "à fournir tous les deux). Le choix du juge revient à Anaël."
        ]
    if proposal["status"] != "proposed":
        reason = (
            NO_LABELS
            if report["labels"]["used"] == 0
            else "aucune configuration n'atteint " "les deux seuils"
        )
        return lines + [f"Aucune configuration admissible ({reason})."]
    admissible = ", ".join(_label_name(c) for c in proposal["admissible"])
    return lines + [
        f"Configurations admissibles : {admissible}.",
        "",
        f"Proposition (accord maximal, puis coût projeté minimal) : "
        f"{_label_name(proposal['id'])}, accord {fr_percent(proposal['agreement'])}, biais Qwen "
        f"{fr_points(proposal['qwen_bias'])}, coût projeté {_usd(proposal['projected_usd'], 2)}.",
        "",
        "C'est une proposition, jamais un choix appliqué : le juge retenu se consigne à la main "
        "dans `grading.judge` du YAML de campagne.",
    ]


def render_calibration(report: Mapping[str, Any]) -> str:
    lines = [
        *_header(report),
        *_judges(report),
        *_configurations(report),
        *_jury(report),
        *_details(report),
        *_classes(report),
        *_qwen_bias(report),
        *_by_type(report),
        *_stratified(report),
        *_humans(report),
        *_cascade(report),
        *_cascade(report, "cascade_opus", "Opus"),
        *_stability(report),
        *_proposal(report),
    ]
    return "\n".join(lines) + "\n"


# -- Échantillon à étiqueter ----------------------------------------------------------------


def _fence(text: str) -> str:
    """Bloc de code dont la clôture est plus longue que toute suite d'accents graves du texte
    (même règle que ``questions/review.py``)."""
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}text\n{text}\n{fence}"


TRACK_NAMES = {"think_off": "sans réflexion (think_off)", "think_on": "avec réflexion (think_on)"}


def labeling_guide() -> list[tuple[str, list[str]]]:
    """Consigne commune d'un annotateur : paragraphes ``(texte, puces)``, balisage gras entre
    doubles astérisques. Même texte dans le ``.md`` et en tête de la page HTML
    (``labeling_page``)."""
    return [
        (
            "Pour chaque item, lire la consigne et la réponse, puis décider si la réponse, telle "
            "qu'elle est écrite, satisfait le critère (une question fermée).",
            [
                "**Vrai** : la réponse satisfait le critère ;",
                "**Faux** : elle ne le satisfait pas ;",
                "**Indécidable** : impossible de trancher (critère ambigu, réponse tronquée…).",
            ],
        )
    ]


def render_labels_todo(
    campaign: str,
    items: Sequence[Mapping[str, Any]],
    *,
    todo_stem: str | None = None,
    annotator: str | None = None,
) -> str:
    """Consigne courte, puis chaque item : numéro (= rang de la ligne de
    ``labels-todo-<c>.jsonl``), question, piste, critère, consigne et réponse ; ni modèle ni
    clé. ``todo_stem`` : nom du fichier sans extension, si ce n'est pas ``labels-todo-<c>``.
    ``annotator`` : jeu d'un annotateur (``author`` déjà rempli, consigne à l'aveugle)."""
    stem = todo_stem or f"labels-todo-{campaign}"
    if annotator is None:
        lines = [
            f"# Critères à étiqueter : campagne `{campaign}`",
            "",
            "Pour chaque item, lire la consigne et la réponse, puis décider si la réponse, telle "
            "qu'elle est écrite, satisfait le critère. Reporter la décision dans la ligne de même "
            f"rang de `{stem}.jsonl` (item 1 = ligne 1 de ce fichier-là) :",
            "",
            '- `"label"` : `true`, `false` ou `"undecidable"` (laisser `null` pour plus tard) ;',
            '- `"author"` : votre nom ; `"labeled_at"` : la date (`AAAA-MM-JJ`) ;',
            '- `"note"` : remarque facultative (sinon `null`).',
            "",
            "Une fois rempli, **ajouter** ses lignes à la fin de `calibration/labels.jsonl` (le "
            "créer s'il est absent), sans jamais le remplacer : il garde les étiquettes des autres "
            "campagnes et des tirages précédents. Fichier en UTF-8 sans BOM, une ligne par "
            "étiquette, chaque ligne terminée par un retour à la ligne, la dernière comprise. Ce "
            "fichier contient des réponses de modèles : il reste sous `data/`, hors dépôt.",
        ]
    else:
        lines = [f"# Critères à étiqueter : campagne `{campaign}`", ""]
        for text, bullets in labeling_guide():
            lines += [text, ""]
            lines += [f"- {bullet}" for bullet in bullets]
            if bullets:
                lines.append("")
        lines += [
            f"Les décisions se prennent dans la page `{stem}.html` (mêmes items, mêmes numéros) : "
            "elle les garde dans le navigateur, puis « Exporter » télécharge le fichier à renvoyer "
            "à la personne qui coordonne l'étiquetage. Ce fichier-ci en est une copie texte. Il "
            "contient des réponses de modèles : ne pas le diffuser.",
        ]
    for item in items:
        lines += [
            "",
            f"## Item {item['number']}",
            "",
            f"- Question : `{item['question_id']}`",
            f"- Piste : {TRACK_NAMES.get(item['track'], item['track'])}",
            f"- Critère `{item['criterion']}` : {item['criterion_question']}",
            "",
            "**Consigne**",
            "",
            _fence(item["instruction"]),
            "",
            "**Réponse**",
            "",
            _fence(item["answer"]),
        ]
    return "\n".join(lines) + "\n"
