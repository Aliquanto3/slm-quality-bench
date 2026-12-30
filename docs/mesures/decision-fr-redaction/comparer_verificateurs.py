"""Comparatif en lecture seule des vérificateurs des questions privées (story 4e).

Lit un jeu de référence (JSONL ou YAML) et les fichiers ``<id>_answers.jsonl`` produits par
``verifier_mimo.py``. N'envoie aucune requête et n'écrit jamais de texte de question ni de
réponse brute : seuls des agrégats numériques sont affichés ou enregistrés.

Format du jeu de référence (JSONL ou YAML ``.yaml``/``.yml``) :
    Liste d'unités contenant trois champs obligatoires :
    - ``key`` : identifiant unique ``<id>|<qid>`` (chaîne non vide).
    - ``author_answer`` : réponse inscrite dans le jeu (``str`` ou ``bool``).
    - ``has_error`` : booléen (``true`` si l'unité porte une erreur connue / piégée à
      repérer, ``false`` si l'unité est juste).

Format des réponses (JSONL) :
    Une ligne JSON par unité avec ``key`` (``str``), ``answer`` (``str``, ``bool`` ou
    ``null``), et facultativement ``cost_usd`` (nombre >= 0, défaut ``0.0``) et
    ``duration_s`` (nombre >= 0, défaut ``0.0``).

Codes de sortie : 0 terminé ; 2 argument, fichier ou format invalide.
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import yaml

DEFAULT_BASELINE = "mimo"
PAIR_MODES = ("union", "intersection")


class ComparisonError(ValueError):
    """Entrée invalide (message sans texte privé ni réponse brute)."""


def _is_valid_answer(value: Any) -> bool:
    return isinstance(value, (str, bool))


def _is_non_negative_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value >= 0
    )


def _validate_reference_item(raw: Any, where: str) -> dict[str, Any]:
    if not isinstance(raw, Mapping):
        raise ComparisonError(f"{where} : objet attendu")
    for field in ("key", "author_answer", "has_error"):
        if field not in raw:
            raise ComparisonError(f"{where} : champ obligatoire manquant ({field})")
    key = raw["key"]
    if not isinstance(key, str) or not key.strip():
        raise ComparisonError(f"{where} : champ 'key' invalide (chaîne non vide attendue)")
    if not _is_valid_answer(raw["author_answer"]):
        raise ComparisonError(f"{where} : champ 'author_answer' invalide (str ou bool attendu)")
    if not isinstance(raw["has_error"], bool):
        raise ComparisonError(f"{where} : champ 'has_error' invalide (booléen attendu)")
    return {
        "key": key,
        "author_answer": raw["author_answer"],
        "has_error": raw["has_error"],
    }


def load_reference(path: Path) -> list[dict[str, Any]]:
    """Charge et valide le jeu de référence (JSONL ou YAML)."""
    if not path.exists() or not path.is_file():
        raise ComparisonError(f"Fichier de référence introuvable : {path}")
    suffix = path.suffix.lower()
    raw_items: list[Any]
    if suffix in (".yaml", ".yml"):
        try:
            loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, yaml.YAMLError) as exc:
            raise ComparisonError(f"Référence YAML illisible ({type(exc).__name__})") from None
        if not isinstance(loaded, list):
            raise ComparisonError("La référence YAML doit être une liste d'unités")
        raw_items = loaded
    elif suffix == ".jsonl":
        raw_items = []
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeError) as exc:
            raise ComparisonError(f"Référence JSONL illisible ({type(exc).__name__})") from None
        for idx, line in enumerate(lines, start=1):
            if not line.strip():
                continue
            try:
                raw_items.append(json.loads(line))
            except ValueError:
                raise ComparisonError(f"Référence ligne {idx} : JSON invalide") from None
    else:
        raise ComparisonError(
            f"Format de référence non pris en charge : {suffix!r} (attendu .jsonl, .yaml ou .yml)"
        )
    if not raw_items:
        raise ComparisonError("Le jeu de référence est vide")
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, raw in enumerate(raw_items, start=1):
        item = _validate_reference_item(raw, f"Référence unité {idx}")
        if item["key"] in seen:
            raise ComparisonError(f"Clé en double dans la référence : {item['key']}")
        seen.add(item["key"])
        items.append(item)
    return items


def load_answers(path: Path) -> dict[str, dict[str, Any]]:
    """Charge et valide un fichier ``<id>_answers.jsonl``."""
    if not path.exists() or not path.is_file():
        raise ComparisonError(f"Fichier de réponses introuvable : {path}")
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as exc:
        raise ComparisonError(f"Fichier de réponses illisible ({type(exc).__name__})") from None
    rows: dict[str, dict[str, Any]] = {}
    for idx, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
        except ValueError:
            raise ComparisonError(f"{path.name} ligne {idx} : JSON invalide") from None
        if not isinstance(raw, Mapping):
            raise ComparisonError(f"{path.name} ligne {idx} : objet attendu")
        key = raw.get("key")
        if not isinstance(key, str) or not key.strip():
            raise ComparisonError(f"{path.name} ligne {idx} : champ 'key' invalide")
        if key in rows:
            raise ComparisonError(f"{path.name} : clé en double ({key})")
        if "answer" not in raw:
            raise ComparisonError(f"{path.name} ligne {idx} : champ 'answer' manquant")
        answer = raw["answer"]
        if answer is not None and not _is_valid_answer(answer):
            raise ComparisonError(f"{path.name} ligne {idx} : champ 'answer' invalide")
        cost_usd = raw.get("cost_usd", 0.0)
        if not _is_non_negative_number(cost_usd):
            raise ComparisonError(f"{path.name} ligne {idx} : champ 'cost_usd' invalide")
        duration_s = raw.get("duration_s", 0.0)
        if not _is_non_negative_number(duration_s):
            raise ComparisonError(f"{path.name} ligne {idx} : champ 'duration_s' invalide")
        rows[key] = {
            "key": key,
            "answer": answer,
            "cost_usd": float(cost_usd),
            "duration_s": float(duration_s),
        }
    return rows


def _is_contested(row: Mapping[str, Any] | None, author_answer: str | bool) -> bool:
    if row is None or row["answer"] is None:
        return False
    return row["answer"] != author_answer


def evaluate_candidate(
    candidate_id: str,
    reference: Sequence[Mapping[str, Any]],
    answers: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """Calcule les agrégats d'un candidat sur le jeu de référence."""
    errors_total = 0
    valid_total = 0
    errors_detected = 0
    false_alerts = 0
    unreadable_or_refusal = 0
    cost_usd = 0.0
    duration_s = 0.0
    for unit in reference:
        row = answers.get(unit["key"])
        if unit["has_error"]:
            errors_total += 1
        else:
            valid_total += 1
        if row is None:
            unreadable_or_refusal += 1
            continue
        cost_usd += float(row.get("cost_usd", 0.0))
        duration_s += float(row.get("duration_s", 0.0))
        if row["answer"] is None:
            unreadable_or_refusal += 1
            continue
        contested = _is_contested(row, unit["author_answer"])
        if contested:
            if unit["has_error"]:
                errors_detected += 1
            else:
                false_alerts += 1
    return {
        "id": candidate_id,
        "kind": "candidate",
        "errors_detected": errors_detected,
        "errors_total": errors_total,
        "false_alerts": false_alerts,
        "valid_total": valid_total,
        "unreadable_or_refusal": unreadable_or_refusal,
        "cost_usd": round(cost_usd, 6),
        "duration_s": round(duration_s, 4),
    }


def evaluate_pair(
    id_a: str,
    id_b: str,
    mode: str,
    reference: Sequence[Mapping[str, Any]],
    answers_a: Mapping[str, Mapping[str, Any]],
    answers_b: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """Calcule les agrégats d'une paire ``(id_a, id_b)`` en mode ``union`` ou ``intersection``."""
    if mode not in PAIR_MODES:
        raise ComparisonError(f"Mode de paire invalide : {mode!r}")
    errors_total = 0
    valid_total = 0
    errors_detected = 0
    false_alerts = 0
    unreadable_or_refusal = 0
    cost_usd = 0.0
    duration_s = 0.0
    for unit in reference:
        row_a = answers_a.get(unit["key"])
        row_b = answers_b.get(unit["key"])
        if unit["has_error"]:
            errors_total += 1
        else:
            valid_total += 1
        if row_a is not None:
            cost_usd += float(row_a.get("cost_usd", 0.0))
            duration_s += float(row_a.get("duration_s", 0.0))
        if row_b is not None:
            cost_usd += float(row_b.get("cost_usd", 0.0))
            duration_s += float(row_b.get("duration_s", 0.0))
        if row_a is None or row_a["answer"] is None or row_b is None or row_b["answer"] is None:
            unreadable_or_refusal += 1
        contested_a = _is_contested(row_a, unit["author_answer"])
        contested_b = _is_contested(row_b, unit["author_answer"])
        contested = (
            (contested_a or contested_b) if mode == "union" else (contested_a and contested_b)
        )
        if contested:
            if unit["has_error"]:
                errors_detected += 1
            else:
                false_alerts += 1
    return {
        "id": f"{id_a}+{id_b}:{mode}",
        "kind": "pair",
        "pair": [id_a, id_b],
        "mode": mode,
        "errors_detected": errors_detected,
        "errors_total": errors_total,
        "false_alerts": false_alerts,
        "valid_total": valid_total,
        "unreadable_or_refusal": unreadable_or_refusal,
        "cost_usd": round(cost_usd, 6),
        "duration_s": round(duration_s, 4),
    }


def choose_best(
    options: Sequence[Mapping[str, Any]],
    baseline_errors: int,
    *,
    exclude_ids: set[str] | None = None,
) -> dict[str, Any] | None:
    """Retient l'option >= ``baseline_errors`` avec le moins de fausses alertes, puis coût, puis id."""
    excluded = exclude_ids or set()
    eligible = [
        opt
        for opt in options
        if opt["id"] not in excluded and opt["errors_detected"] >= baseline_errors
    ]
    if not eligible:
        return None
    best = min(
        eligible,
        key=lambda opt: (opt["false_alerts"], opt["cost_usd"], opt["id"]),
    )
    return dict(best)


def compare(
    reference: Sequence[Mapping[str, Any]],
    candidates: Mapping[str, Mapping[str, Mapping[str, Any]]],
    *,
    baseline: str = DEFAULT_BASELINE,
) -> dict[str, Any]:
    """Compare candidats et paires ordonnées distinctes contre la baseline."""
    if not candidates:
        raise ComparisonError("Au moins un candidat est requis")
    if baseline not in candidates:
        raise ComparisonError(f"Baseline {baseline!r} absente des candidats")
    candidate_ids = list(candidates.keys())
    candidate_results = [
        evaluate_candidate(cid, reference, candidates[cid]) for cid in candidate_ids
    ]
    baseline_result = next(r for r in candidate_results if r["id"] == baseline)
    pair_results: list[dict[str, Any]] = []
    for id_a, id_b in itertools.combinations(candidate_ids, 2):
        for mode in PAIR_MODES:
            pair_results.append(
                evaluate_pair(id_a, id_b, mode, reference, candidates[id_a], candidates[id_b])
            )
    baseline_errors = baseline_result["errors_detected"]
    best_candidate = choose_best(candidate_results, baseline_errors)
    best_candidate_non_baseline = choose_best(
        candidate_results, baseline_errors, exclude_ids={baseline}
    )
    best_overall = choose_best([*candidate_results, *pair_results], baseline_errors)
    return {
        "baseline": baseline,
        "baseline_errors_detected": baseline_errors,
        "reference_total": len(reference),
        "errors_total": baseline_result["errors_total"],
        "valid_total": baseline_result["valid_total"],
        "candidates": candidate_results,
        "pairs": pair_results,
        "choice": {
            "best_candidate": best_candidate,
            "best_candidate_non_baseline": best_candidate_non_baseline,
            "best_overall": best_overall,
        },
    }


def render_markdown(report: Mapping[str, Any]) -> str:
    """Rend le rapport en Markdown (agrégats seuls)."""
    lines = [
        "# Comparatif des vérificateurs",
        "",
        f"Référence : {report['reference_total']} unités "
        f"({report['errors_total']} avec erreur, {report['valid_total']} justes). "
        f"Baseline : `{report['baseline']}` ({report['baseline_errors_detected']} erreurs repérées).",
        "",
        "## Candidats",
        "",
        "| Candidat | Erreurs repérées | Fausses alertes | Illisibles / refus | Coût ($) | Durée (s) |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for row in report["candidates"]:
        lines.append(
            f"| `{row['id']}` | {row['errors_detected']}/{row['errors_total']} "
            f"| {row['false_alerts']}/{row['valid_total']} | {row['unreadable_or_refusal']} "
            f"| {row['cost_usd']:.6f} | {row['duration_s']:.3f} |"
        )
    if report["pairs"]:
        lines += [
            "",
            "## Paires",
            "",
            "| Paire | Mode | Erreurs repérées | Fausses alertes | Illisibles / refus | Coût ($) | Durée (s) |",
            "|---|---|---:|---:|---:|---:|---:|",
        ]
        for row in report["pairs"]:
            pair_label = f"`{row['pair'][0]} + {row['pair'][1]}`"
            lines.append(
                f"| {pair_label} | {row['mode']} | {row['errors_detected']}/{row['errors_total']} "
                f"| {row['false_alerts']}/{row['valid_total']} | {row['unreadable_or_refusal']} "
                f"| {row['cost_usd']:.6f} | {row['duration_s']:.3f} |"
            )
    choice = report["choice"]
    lines += ["", "## Règle de choix", ""]
    if choice["best_candidate_non_baseline"] is None:
        lines.append(
            f"- Meilleur candidat hors baseline (`{report['baseline']}`) : "
            "aucun candidat hors baseline n'atteint la baseline."
        )
    else:
        best_nb = choice["best_candidate_non_baseline"]
        lines.append(
            f"- Meilleur candidat hors baseline : `{best_nb['id']}` "
            f"({best_nb['errors_detected']} erreurs, {best_nb['false_alerts']} fausses alertes, "
            f"{best_nb['cost_usd']:.6f} $)."
        )
    if choice["best_candidate"] is None:
        lines.append(
            "- Meilleur candidat (baseline incluse) : aucune option n'atteint la baseline."
        )
    else:
        best_c = choice["best_candidate"]
        lines.append(
            f"- Meilleur candidat (baseline incluse) : `{best_c['id']}` "
            f"({best_c['errors_detected']} erreurs, {best_c['false_alerts']} fausses alertes, "
            f"{best_c['cost_usd']:.6f} $)."
        )
    if choice["best_overall"] is None:
        lines.append(
            "- Meilleure option (candidats + paires) : aucune option n'atteint la baseline."
        )
    else:
        best_all = choice["best_overall"]
        lines.append(
            f"- Meilleure option (candidats + paires) : `{best_all['id']}` "
            f"({best_all['errors_detected']} erreurs, {best_all['false_alerts']} fausses alertes, "
            f"{best_all['cost_usd']:.6f} $)."
        )
    return "\n".join(lines) + "\n"


def _parse_candidate_spec(spec: str) -> tuple[str, Path]:
    if "=" not in spec:
        raise ComparisonError(f"Format --answers invalide : {spec!r} (attendu <id>=<chemin>)")
    candidate_id, raw_path = spec.split("=", 1)
    candidate_id = candidate_id.strip()
    raw_path = raw_path.strip()
    if not candidate_id or not raw_path:
        raise ComparisonError(f"Format --answers invalide : {spec!r} (attendu <id>=<chemin>)")
    return candidate_id, Path(raw_path)


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--reference", type=Path, required=True, help="jeu de référence (.jsonl ou .yaml)"
    )
    parser.add_argument(
        "--answers",
        action="append",
        required=True,
        help="candidat au format <id>=<chemin> (répétable)",
    )
    parser.add_argument(
        "--baseline",
        default=DEFAULT_BASELINE,
        help=f"identifiant de la baseline (défaut : {DEFAULT_BASELINE})",
    )
    parser.add_argument("--json", action="store_true", help="sortie au format JSON")
    parser.add_argument("--output", type=Path, help="fichier de sortie optionnel")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        reference = load_reference(args.reference)
        candidates: dict[str, dict[str, dict[str, Any]]] = {}
        for spec in args.answers:
            candidate_id, path = _parse_candidate_spec(spec)
            if candidate_id in candidates:
                raise ComparisonError(f"Candidat en double : {candidate_id!r}")
            candidates[candidate_id] = load_answers(path)
        report = compare(reference, candidates, baseline=args.baseline)
    except ComparisonError as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 2
    output = (
        json.dumps(report, indent=2, ensure_ascii=False) + "\n"
        if args.json
        else render_markdown(report)
    )
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output, encoding="utf-8")
    else:
        print(output, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
