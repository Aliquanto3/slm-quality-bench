"""Mesures de la calibration du juge (CAP-6) : fonctions pures, sans I/O.

- **Unités jugeables** : un critère d'une réponse de rédaction ``ok`` (clé de jugement
  ``<generation_key>|<critère>``), avec le modèle, sa famille (biais Qwen = ``family == "qwen"``)
  et l'heuristique de comptage du critère.
- **Accord** avec les étiquettes humaines ``true``/``false`` sur les unités qu'un juge a notées
  d'un verdict booléen : part d'accord, intervalle de Wilson à 95 %, indulgence (juge vrai,
  humain faux), sévérité (juge faux, humain vrai), unités étiquetées sans ligne ou en ``error``.
- **Biais Qwen** = accord(Qwen) − accord(non-Qwen) ; accord à part des critères de comptage.
- **Coût** : Σ ``cost_usd`` des lots ``collected`` de ``batches.jsonl`` s'il y en a, sinon de
  ``judgment.jsonl`` ; par jugement, et projeté sur ``projected_judgments`` jugements.
- **Cascade** Winnow → Haiku et Winnow → Opus, par marge ``m`` : ``p ≥ 0,5 + m`` → vrai,
  ``p ≤ 0,5 − m`` → faux, sinon (ou ligne ``error``, ou ``p`` nulle) verdict du juge de repli
  (Haiku ou Opus) de la même clé.
- **Stabilité** d'une paire ``<id>`` / ``<id>-replay`` comparable.
- **Admissibilité et proposition** : seulement si les deux seuils sont fournis ; jamais un choix
  appliqué.
- **Échantillon à étiqueter** : tirage déterministe par graine.
- **Mesures qui ne dépendent pas de la part de vrais** (story 11.4) : matrice de confusion,
  TPR, TNR, π de Scott, intervalle de Newcombe du biais Qwen, typologie des critères, mesures
  pondérées par strate du tirage, accord entre humains (α de Krippendorff), taux de verdicts
  inversés au rejeu. Elles s'ajoutent : seuils, admissibilité et proposition ne changent pas.

Aucun texte de question ni de réponse n'entre dans le résultat ; les flottants sont finis ou
``None``.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from ..common.canonical import sha256_hex
from ..stats import agreement as stats_agreement

WINNOW = "winnow"
HAIKU = "haiku"
OPUS = "opus"
MIMO = "mimo"
CASCADE = "winnow-cascade-haiku"
CASCADE_OPUS = "winnow-cascade-opus"
# (identifiant de la cascade, juge de repli, clé de sa section dans le rapport)
CASCADES = ((CASCADE, HAIKU, "cascade"), (CASCADE_OPUS, OPUS, "cascade_opus"))
CASCADE_IDS = tuple(item[0] for item in CASCADES)
REPLAY_SUFFIX = "-replay"
DEFAULT_MARGINS = tuple(step / 100 for step in range(0, 51, 5))
# Volume de la campagne complète (juge-et-calibration.md : (80 × 20 + 40 × 15) réponses × ~5).
DEFAULT_PROJECTED_JUDGMENTS = 11_000
# Champs du bloc ``judge`` d'un manifeste de jugement comparés entre un juge et son rejeu.
COMPARED_JUDGE_FIELDS = (
    "endpoint",
    "model",
    "settings",
    "prompt_template_hash",
    "weights_sha256",
    "server_version",
)
# Tolérance des comparaisons aux seuils (arrondis binaires de 0,8, 0,1…).
EPSILON = 1e-12

# -- Heuristique des critères de comptage ---------------------------------------------------

_NUMBER_WORDS = (
    "deux",
    "trois",
    "quatre",
    "cinq",
    "six",
    "sept",
    "huit",
    "neuf",
    "dix",
    "onze",
    "douze",
    "treize",
    "quatorze",
    "quinze",
    "seize",
    "vingt",
    "trente",
    "quarante",
    "cinquante",
    "soixante",
    "cent",
)
_COUNT_UNITS = (
    "mot",
    "phrase",
    "paragraphe",
    "réplique",
    "ligne",
    "puce",
    "élément",
    "étape",
    "conseil",
    "question",
)
_WORD_NUMBER = "(?:{w})s?(?:-(?:et-)?(?:un|une|{w})s?)*".format(w="|".join(_NUMBER_WORDS))
COUNTING_RE = re.compile(
    r"\b(?:\d+|une?\s+seule?|" + _WORD_NUMBER + r")\s+(?:[\w'’-]+\s+)?"
    r"(?:" + "|".join(_COUNT_UNITS) + r")s?\b",
    re.IGNORECASE,
)


def is_counting(criterion: str) -> bool:
    """Critère qui demande de compter : nombre (chiffres, deux… cent, « un seul »), au plus un
    mot, puis une unité (mots, phrases, paragraphes, répliques, lignes, puces, éléments, étapes,
    conseils, questions)."""
    return COUNTING_RE.search(criterion) is not None


# -- Typologie des critères (heuristique sur le texte, story 11.4) --------------------------

CRITERION_TYPES = ("comptage", "interdit", "forme", "registre", "contenu")
_SUFFIX = r"(?:s|x|e|es|le|les)?"


def _words(*words: str) -> re.Pattern[str]:
    return re.compile(r"\b(?:" + "|".join(words) + r")" + _SUFFIX + r"\b")


_FORBIDDEN_RE = re.compile(
    r"\b(?:exempt(?:e|es|s)? de|sans|aucun|aucune|evite|ni)\b"
    r"|\bne\b[^.?!;]*\bpas\b"
    r"|\bn['’][a-z]+\b[^.?!;]*\bpas\b"
)
_FORM_RE = _words(
    "longueur",
    "format",
    "liste",
    "puce",
    "titre",
    "objet",
    "signature",
    "paragraphe",
    "ligne",
    "tableau",
    "majuscule",
    "structure",
    "salutation",
    "formule",
)
# « ton » seulement en nom, après un déterminant (« le ton », « un ton ») : le possessif
# (« ton texte ») n'est pas un critère de registre.
_TONE_RE = re.compile(r"\b(?:le|un|du|au|ce|son|leur|quel|meme)\s+tons?\b")
_REGISTER_RE = _words(
    "registre",
    "vouvoie",
    "tutoie",
    "poli",
    "courtois",
    "formel",
    "familier",
    "neutre",
    "bienveillant",
)


def _fold(text: str) -> str:
    """Minuscules sans accents (décomposition NFD) pour comparer des mots entiers."""
    decomposed = unicodedata.normalize("NFD", text.lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def criterion_type(text: str) -> str:
    """Type d'un critère d'après le texte de sa question, premier qui s'applique : ``comptage``
    (``is_counting``), ``interdit`` (« exempt de », « sans », « aucun(e) », « évite », « ne … pas »,
    « n'… pas », « ni »), ``forme`` (longueur, format, liste, puces, titre, objet, signature,
    paragraphe, ligne, tableau, majuscule, structure, salutation, formule), ``registre`` (« ton »
    après un déterminant, registre, vouvoie, tutoie, poli, courtois, formel, familier, neutre, bienveillant), sinon
    ``contenu``. Mots entiers, sans tenir compte de la casse ni des accents ; les pluriels et
    féminins réguliers comptent."""
    if is_counting(text):
        return "comptage"
    folded = _fold(text)
    if _FORBIDDEN_RE.search(folded):
        return "interdit"
    if _FORM_RE.search(folded):
        return "forme"
    if _TONE_RE.search(folded) or _REGISTER_RE.search(folded):
        return "registre"
    return "contenu"


# -- Données d'entrée -----------------------------------------------------------------------


@dataclass(frozen=True)
class Unit:
    """Unité jugeable : un critère d'une réponse de rédaction ``ok`` (sans aucun texte)."""

    key: str
    generation_key: str
    model: str
    qwen: bool
    question_id: str
    track: str
    criterion: str
    counting: bool
    private: bool
    criterion_type: str = "contenu"


@dataclass(frozen=True)
class Verdict:
    """Ligne de jugement : verdict booléen, ou ``None`` pour une ligne ``error``. ``refused`` :
    ligne refusée par le modèle (champ ``refusal``, story I), une ligne ``error`` comptée à
    part, jamais un verdict faux."""

    verdict: bool | None
    probability: float | None
    cost_usd: float
    refused: bool = False


@dataclass(frozen=True)
class JudgeData:
    """Dossier ``judgment-<id>/`` lu : ``present``, ``absent`` (sans manifeste) ou
    ``discordant`` (manifeste d'une autre génération : exclu, lignes non lues)."""

    id: str
    status: str
    manifest_hash: str | None = None
    judge: Mapping[str, Any] | None = None
    generation_manifest: str | None = None
    verdicts: Mapping[str, Verdict] | None = None
    batch_costs: tuple[float, ...] = ()

    @property
    def present(self) -> bool:
        return self.status == "present"


@dataclass(frozen=True)
class Labels:
    """Étiquettes lues. Comptes **en lignes** de ``labels.jsonl`` : ``lines``, ``to_label``
    (``label`` nul), ``undecidable``, ``other_campaigns``. Comptes **en clés** : ``values``,
    ``campaign_keys``, ``multi_keys``, ``ties``.

    - ``values`` : étiquette de référence ``true``/``false`` par clé de la campagne, la majorité
      stricte des étiquettes ``true``/``false`` des auteurs de la clé (``undecidable`` et nul ne
      votent pas ; un seul auteur garde son étiquette ; une égalité retire la clé) ;
    - ``campaign_keys`` : toutes ses clés présentes, quelle que soit l'étiquette ;
    - ``by_author`` : auteur → {clé → ``True`` | ``False`` | ``"undecidable"``}, lignes non
      nulles de la campagne ;
    - ``multi_keys`` : clés étiquetées (non nul) par au moins deux auteurs ;
    - ``ties`` : clés retirées de ``values`` par une égalité."""

    file_present: bool
    lines: int
    values: Mapping[str, bool]
    to_label: int
    undecidable: int
    other_campaigns: int
    campaign_keys: frozenset[str] = frozenset()  # toutes les clés de la campagne, nulles comprises
    by_author: Mapping[str, Mapping[str, bool | str]] = field(default_factory=dict)
    multi_keys: frozenset[str] = frozenset()
    ties: int = 0


def _finite(value: float | None) -> float | None:
    if value is None or not math.isfinite(value):
        return None
    return float(value)


def _ratio(part: float, whole: float) -> float | None:
    return None if not whole else part / whole


def _wilson(successes: int, n: int) -> tuple[float | None, float | None]:
    """Wilson à 95 % : ``stats.agreement.wilson`` (mêmes valeurs que ``stats.wilson``)."""
    low, high = stats_agreement.wilson(successes, n)
    return _finite(low), _finite(high)


# -- Accord, biais, comptage ----------------------------------------------------------------


def agreement(
    units: Iterable[Unit], labels: Mapping[str, bool], decisions: Mapping[str, bool | None]
) -> dict[str, Any]:
    """Accord sur les unités étiquetées ``true``/``false`` à verdict booléen ; ``decisions`` :
    clé → verdict (``None`` = ligne ``error``), clé absente = aucune ligne."""
    labeled = n = agree = lenient = severe = without_line = errors = 0
    for unit in units:
        human = labels.get(unit.key)
        if human is None:
            continue
        labeled += 1
        if unit.key not in decisions:
            without_line += 1
            continue
        judged = decisions[unit.key]
        if judged is None:
            errors += 1
            continue
        n += 1
        if judged == human:
            agree += 1
        elif judged:
            lenient += 1
        else:
            severe += 1
    low, high = _wilson(agree, n)
    return {
        "labeled": labeled,
        "n": n,
        "agree": agree,
        "rate": _ratio(agree, n),
        "ci_low": low,
        "ci_high": high,
        "lenient": lenient,
        "lenient_rate": _ratio(lenient, n),
        "severe": severe,
        "severe_rate": _ratio(severe, n),
        "labeled_without_line": without_line,
        "labeled_error": errors,
    }


def qwen_bias(
    units: Sequence[Unit], labels: Mapping[str, bool], decisions: Mapping[str, bool | None]
) -> dict[str, Any]:
    """Accord(Qwen) − accord(non-Qwen), indéfini si un groupe n'a aucune unité mesurée."""
    qwen = agreement((u for u in units if u.qwen), labels, decisions)
    other = agreement((u for u in units if not u.qwen), labels, decisions)
    bias = None
    if qwen["rate"] is not None and other["rate"] is not None:
        bias = qwen["rate"] - other["rate"]
    _, low, high = stats_agreement.newcombe_diff(
        qwen["agree"], qwen["n"], other["agree"], other["n"]
    )
    return {
        "bias": bias,
        "qwen": qwen,
        "non_qwen": other,
        "diff_ci": {"low": _finite(low), "high": _finite(high)},
    }


def classes(
    units: Iterable[Unit], labels: Mapping[str, bool], decisions: Mapping[str, bool | None]
) -> dict[str, Any]:
    """``confusion`` (humain vrai = classe positive) sur les unités étiquetées vrai ou faux que
    la configuration a notées d'un verdict booléen (mêmes unités que ``agreement``)."""
    return stats_agreement.confusion(_pairs(units, labels, decisions))


def _pairs(
    units: Iterable[Unit], labels: Mapping[str, bool], decisions: Mapping[str, bool | None]
) -> list[tuple[bool, bool]]:
    pairs = []
    for unit in units:
        human = labels.get(unit.key)
        judged = decisions.get(unit.key)
        if human is not None and judged is not None:
            pairs.append((human, judged))
    return pairs


def measures(
    units: Sequence[Unit], labels: Mapping[str, bool], decisions: Mapping[str, bool | None]
) -> dict[str, Any]:
    """Accord, biais Qwen et accord à part des critères de comptage d'une configuration."""
    return {
        "agreement": agreement(units, labels, decisions),
        "qwen_bias": qwen_bias(units, labels, decisions),
        "counting": {
            "counting": agreement((u for u in units if u.counting), labels, decisions),
            "other": agreement((u for u in units if not u.counting), labels, decisions),
        },
        "classes": classes(units, labels, decisions),
        "by_criterion_type": {
            name: classes((u for u in units if u.criterion_type == name), labels, decisions)
            for name in CRITERION_TYPES
        },
    }


# -- Coût et couverture ---------------------------------------------------------------------


def judge_cost(data: JudgeData, projected_judgments: int) -> dict[str, Any]:
    """Total facturé (lots ``collected`` s'il y en a, sinon lignes), par jugement et projeté."""
    verdicts = data.verdicts or {}
    if data.batch_costs:
        source, total = "batches", math.fsum(data.batch_costs)
    else:
        source, total = "judgments", math.fsum(v.cost_usd for v in verdicts.values())
    per_judgment = _ratio(total, len(verdicts))
    return {
        "source": source,
        "total_usd": total,
        "lines": len(verdicts),
        "per_judgment_usd": per_judgment,
        "projected_usd": None if per_judgment is None else per_judgment * projected_judgments,
    }


def coverage(units: Sequence[Unit], data: JudgeData) -> dict[str, Any]:
    """Couverture d'un juge ; ``refusals`` (refus du modèle, hors ``errors``) n'est émis que
    s'il y en a : le rapport d'un juge sans refus reste celui d'avant la story I."""
    verdicts = data.verdicts or {}
    refusals = sum(1 for v in verdicts.values() if v.refused)
    errors = sum(1 for v in verdicts.values() if v.verdict is None) - refusals
    entry: dict[str, Any] = {
        "units": len(units),
        "lines": len(verdicts),
        "verdicts": len(verdicts) - errors - refusals,
        "errors": errors,
        "missing": len(units) - len(verdicts),
        "share": _ratio(len(verdicts), len(units)),
    }
    if refusals:
        entry["refusals"] = refusals
    return entry


def decisions_of(data: JudgeData) -> dict[str, bool | None]:
    return {key: v.verdict for key, v in (data.verdicts or {}).items()}


# -- Cascade --------------------------------------------------------------------------------


def cascade_bounds(margin: float) -> tuple[float, float]:
    return round(0.5 - margin, 2), round(0.5 + margin, 2)


def cascade_id(margin: float, base: str = CASCADE) -> str:
    low, high = cascade_bounds(margin)
    return f"{base}@{low:.2f}-{high:.2f}"


def cascade_decisions(
    winnow: Mapping[str, Verdict], haiku: Mapping[str, Verdict], margin: float
) -> tuple[dict[str, bool | None], int, int]:
    """Verdicts de la cascade sur les unités notées par Winnow, nombre d'escalades et
    d'escalades sans ligne du juge de repli (``haiku`` ou Opus : unité alors sans verdict de
    la cascade)."""
    low, high = cascade_bounds(margin)
    decisions: dict[str, bool | None] = {}
    escalated = without_haiku = 0
    for key in sorted(winnow):
        line = winnow[key]
        p = line.probability
        if line.verdict is not None and p is not None and p >= high:
            decisions[key] = True
        elif line.verdict is not None and p is not None and p <= low:
            decisions[key] = False
        else:
            escalated += 1
            fallback = haiku.get(key)
            if fallback is None:
                without_haiku += 1
            else:
                decisions[key] = fallback.verdict
    return decisions, escalated, without_haiku


def cascade(
    units: Sequence[Unit],
    labels: Mapping[str, bool],
    winnow: JudgeData,
    haiku: JudgeData,
    margins: Sequence[float],
    projected_judgments: int,
    base: str = CASCADE,
) -> list[dict[str, Any]]:
    """Une entrée par marge : bornes, identifiant, part escaladée, coût, accord et biais.
    ``haiku`` est le juge de repli (Haiku ou Opus), ``base`` l'identifiant de la cascade."""
    haiku_cost = judge_cost(haiku, projected_judgments)["per_judgment_usd"]
    winnow_lines = winnow.verdicts or {}
    entries = []
    for margin in margins:
        decisions, escalated, without_haiku = cascade_decisions(
            winnow_lines, haiku.verdicts or {}, margin
        )
        low, high = cascade_bounds(margin)
        if escalated == 0:
            cost: float | None = 0.0
        else:
            cost = None if haiku_cost is None else haiku_cost * escalated
        per_judgment = None if cost is None else _ratio(cost, len(winnow_lines))
        entries.append(
            {
                "id": cascade_id(margin, base),
                "margin": margin,
                "low": low,
                "high": high,
                "winnow_lines": len(winnow_lines),
                "escalated": escalated,
                "escalated_share": _ratio(escalated, len(winnow_lines)),
                "escalated_without_fallback": without_haiku,
                "cost": {
                    "total_usd": cost,
                    "per_judgment_usd": per_judgment,
                    "projected_usd": (
                        None if per_judgment is None else per_judgment * projected_judgments
                    ),
                },
                **measures(units, labels, decisions),
            }
        )
    return entries


# -- Stabilité ------------------------------------------------------------------------------


def first_difference(a: Any, b: Any, where: str) -> str | None:
    """Chemin du premier champ différent entre deux valeurs JSON (clés triées), ou ``None``."""
    if isinstance(a, dict) and isinstance(b, dict):
        for key in sorted(set(a) | set(b)):
            if key not in a or key not in b:
                return f"{where}.{key}"
            found = first_difference(a[key], b[key], f"{where}.{key}")
            if found is not None:
                return found
        return None
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return where
        for index, (x, y) in enumerate(zip(a, b, strict=True)):
            found = first_difference(x, y, f"{where}[{index}]")
            if found is not None:
                return found
        return None
    return None if a == b and type(a) is type(b) else where


def stability(base: JudgeData, replay: JudgeData | None) -> dict[str, Any]:
    """Part de verdicts identiques entre un juge et son rejeu ``<id>-replay``."""
    entry: dict[str, Any] = {
        "judge": base.id,
        "replay": base.id + REPLAY_SUFFIX,
        "status": "computed",
        "field": None,
        "n": 0,
        "identical": 0,
        "rate": None,
        "ci_low": None,
        "ci_high": None,
        "changed": 0,
        "flip_rate": None,
        "flip_ci_low": None,
        "flip_ci_high": None,
        "true_to_false": 0,
        "false_to_true": 0,
        "judge_only": 0,
        "replay_only": 0,
    }
    if replay is None or replay.status == "absent":
        entry["status"] = "replay_absent"
        return entry
    if base.status != "present":
        entry["status"] = f"judge_{base.status}"
        return entry
    assert base.judge is not None and replay.judge is not None  # noqa: S101 (manifestes lus)
    for name in COMPARED_JUDGE_FIELDS:
        found = first_difference(base.judge.get(name), replay.judge.get(name), name)
        if found is not None:
            entry.update(status="not_comparable", field=found)
            return entry
    if base.generation_manifest != replay.generation_manifest or not replay.present:
        entry.update(status="not_comparable", field="generation_manifest")
        return entry
    first, second = base.verdicts or {}, replay.verdicts or {}
    for key in sorted(set(first) | set(second)):
        if key not in second:
            entry["judge_only"] += 1
            continue
        if key not in first:
            entry["replay_only"] += 1
            continue
        a, b = first[key].verdict, second[key].verdict
        if a is None or b is None:
            continue
        entry["n"] += 1
        if a == b:
            entry["identical"] += 1
        elif a:
            entry["true_to_false"] += 1
        else:
            entry["false_to_true"] += 1
    entry["changed"] = entry["n"] - entry["identical"]
    entry["rate"] = _ratio(entry["identical"], entry["n"])
    entry["ci_low"], entry["ci_high"] = _wilson(entry["identical"], entry["n"])
    entry["flip_rate"] = _ratio(entry["changed"], entry["n"])
    entry["flip_ci_low"], entry["flip_ci_high"] = _wilson(entry["changed"], entry["n"])
    return entry


# -- Admissibilité et proposition -----------------------------------------------------------


def admissibility(
    block: Mapping[str, Any], min_agreement: float | None, max_qwen_bias: float | None
) -> dict[str, bool | None]:
    """Chaque critère : ``None`` = seuil non fixé ; biais indéfini = non admissible."""
    rate = block["agreement"]["rate"]
    bias = block["qwen_bias"]["bias"]
    agreement_ok = None
    if min_agreement is not None:
        agreement_ok = rate is not None and rate >= min_agreement - EPSILON
    bias_ok = None
    if max_qwen_bias is not None:
        bias_ok = bias is not None and abs(bias) <= max_qwen_bias + EPSILON
    admissible = None
    if agreement_ok is not None and bias_ok is not None:
        admissible = agreement_ok and bias_ok
    return {"agreement": agreement_ok, "qwen_bias": bias_ok, "admissible": admissible}


def proposal(
    candidates: Sequence[Mapping[str, Any]],
    min_agreement: float | None,
    max_qwen_bias: float | None,
) -> dict[str, Any] | None:
    """Proposition (jamais appliquée) : accord maximal, puis coût projeté minimal, puis ordre
    des configurations ; ``None`` sans les deux seuils."""
    if min_agreement is None or max_qwen_bias is None:
        return None
    admissible = [c for c in candidates if c["admissibility"]["admissible"]]
    result: dict[str, Any] = {
        "status": "none_admissible",
        "id": None,
        "agreement": None,
        "qwen_bias": None,
        "projected_usd": None,
        "candidates": len(candidates),
        "admissible": [c["id"] for c in admissible],
    }
    if not admissible:
        return result

    def rank(item: tuple[int, Mapping[str, Any]]) -> tuple[float, float, int]:
        index, candidate = item
        cost = candidate["projected_usd"]
        return (-candidate["agreement"], math.inf if cost is None else cost, index)

    _, best = min(enumerate(admissible), key=rank)
    result.update(
        status="proposed",
        id=best["id"],
        agreement=best["agreement"],
        qwen_bias=best["qwen_bias"],
        projected_usd=best["projected_usd"],
    )
    return result


# -- Pondération par strate (décision 3) ----------------------------------------------------

STRATA = ("false", "true")
BOOTSTRAP_SEED = 0


@dataclass(frozen=True)
class Strata:
    """Strates du tirage stratifié relues des manifestes ``sample-<c>-*.json`` : ``jury`` (celui du
    premier manifeste par nom), ``manifests`` (noms, ordre alphabétique) et ``assignment`` (clé →
    ``"false"`` ou ``"true"``, pour chaque unité publique à verdict booléen de tout le jury,
    recalculée depuis les verdicts actuels). ``status`` : ``computed`` ou ``jury_unavailable``
    (un juge du jury absent, discordant ou sans ligne : aucune strate). ``recorded`` : par
    manifeste, ``(nom, population « false », population « true », même jury que retenu)``, tailles
    consignées au tirage, comparées aux tailles recalculées."""

    jury: tuple[str, ...]
    manifests: tuple[str, ...]
    assignment: Mapping[str, str]
    status: str = "computed"
    recorded: tuple[tuple[str, int, int, bool], ...] = ()


def stratum_of(false_votes: int, jury_size: int) -> str:
    """« false » si plus de la moitié du jury dit faux, sinon « true » (égalité comprise)."""
    return "false" if false_votes * 2 > jury_size else "true"


def assign_strata(
    units: Iterable[Unit], jury: Sequence[str], judges: Mapping[str, JudgeData]
) -> dict[str, str] | None:
    """Strate de chaque unité publique dont tout le jury a un verdict booléen ; ``None`` si un
    juge du jury n'est pas présent."""
    if any(j not in judges or not judges[j].present for j in jury):
        return None
    lines = [judges[j].verdicts or {} for j in jury]
    assignment: dict[str, str] = {}
    for unit in units:
        if unit.private:
            continue
        verdicts = [line[unit.key].verdict if unit.key in line else None for line in lines]
        if any(v is None for v in verdicts):
            continue
        assignment[unit.key] = stratum_of(sum(1 for v in verdicts if not v), len(jury))
    return assignment


def _estimate(value: float | None, draws: Sequence[float | None], n: int) -> dict[str, Any]:
    """Mesure pondérée : ``ci_low``/``ci_high`` = Wilson à effectif efficace (``n_eff``, borné à
    ``n``) ; ``bootstrap_ci_low``/``bootstrap_ci_high`` = percentiles 2,5 et 97,5, gardés pour
    information (largeur nulle dès qu'une strate est unanime)."""
    if value is None:
        return {
            "value": None,
            "n": n,
            "n_eff": None,
            "ci_low": None,
            "ci_high": None,
            "bootstrap_ci_low": None,
            "bootstrap_ci_high": None,
        }
    n_eff, low, high = stats_agreement.effective_wilson(
        value, stats_agreement.bootstrap_variance(draws), n
    )
    boot_low, boot_high = stats_agreement.percentile_interval(draws)
    return {
        "value": _finite(value),
        "n": n,
        "n_eff": _finite(n_eff),
        "ci_low": _finite(low),
        "ci_high": _finite(high),
        "bootstrap_ci_low": _finite(boot_low),
        "bootstrap_ci_high": _finite(boot_high),
    }


def stratified_block(
    config_id: str,
    units: Sequence[Unit],
    labels: Mapping[str, bool],
    decisions: Mapping[str, bool | None],
    assignment: Mapping[str, str],
    weights: Mapping[str, float],
) -> dict[str, Any]:
    """Accord, TPR et TNR pondérés d'une configuration. IC : Wilson à effectif efficace
    ``n_eff = p(1 − p) / Var``, ``Var`` = variance du bootstrap stratifié (rééchantillon dans
    chaque strate, 1 000 tirages, graine 0), ``n_eff`` borné à l'effectif réel de la mesure ;
    percentiles du bootstrap gardés à côté. Une strate de poids non nul sans unité
    étiquetée notée rend les trois mesures ``None`` (``not_estimable``)."""
    pairs: dict[str, list[tuple[bool, bool]]] = {name: [] for name in STRATA}
    for unit in units:
        stratum = assignment.get(unit.key)
        human = labels.get(unit.key)
        judged = decisions.get(unit.key)
        if stratum is not None and human is not None and judged is not None:
            pairs[stratum].append((human, judged))
    entry: dict[str, Any] = {"id": config_id, "n": {name: len(pairs[name]) for name in STRATA}}
    # Effectif réel de chaque mesure (borne de n_eff) : unités notées, humains vrais, humains faux,
    # dans les strates de poids non nul.
    counted = [pair for name in STRATA if weights.get(name, 0.0) > 0 for pair in pairs[name]]
    positives = sum(1 for human, _ in counted if human)
    sizes = (len(counted), positives, len(counted) - positives)
    acc, tpr, tnr = stratified_rates_of(pairs, weights)
    if acc is None:
        entry.update(
            status="not_estimable",
            accuracy=_estimate(None, [], sizes[0]),
            tpr=_estimate(None, [], sizes[1]),
            tnr=_estimate(None, [], sizes[2]),
        )
        return entry
    draws = stats_agreement.bootstrap_strata_draws(
        pairs, lambda sample: stratified_rates_of(sample, weights), seed=BOOTSTRAP_SEED
    )
    entry.update(
        status="estimable",
        accuracy=_estimate(acc, draws[0], sizes[0]),
        tpr=_estimate(tpr, draws[1], sizes[1]),
        tnr=_estimate(tnr, draws[2], sizes[2]),
    )
    return entry


def stratified_rates_of(
    pairs: Mapping[str, Sequence[tuple[bool, bool]]], weights: Mapping[str, float]
) -> tuple[float | None, float | None, float | None]:
    return stats_agreement.stratified_rates(pairs, weights)


def stratified_report(
    strata: Strata,
    units: Sequence[Unit],
    labels: Labels,
    entries: Sequence[tuple[str, Mapping[str, bool | None]]],
) -> dict[str, Any]:
    """Bloc ``stratified`` du rapport : jury, ``N_s``, ``W_s``, unités étiquetées par strate, et
    les mesures pondérées de chaque configuration de ``entries`` (identifiant, verdicts)."""
    block: dict[str, Any] = {
        "status": strata.status,
        "jury": list(strata.jury),
        "manifests": list(strata.manifests),
        "population": len(strata.assignment),
        "strata": {},
        "unstratified_labeled": 0,
        "recorded_sizes": [],
        "sizes_match": None,
        "bootstrap": {"resamples": stats_agreement.BOOTSTRAP_RESAMPLES, "seed": BOOTSTRAP_SEED},
        "configurations": [],
    }
    if strata.status != "computed":
        return block
    population = len(strata.assignment)
    sizes = {name: sum(1 for s in strata.assignment.values() if s == name) for name in STRATA}
    # Tailles consignées au tirage contre tailles recalculées (jury retenu seulement) : un juge
    # ajouté ou modifié depuis le tirage déplace les W_s ; l'écart est publié, jamais corrigé.
    block["recorded_sizes"] = [
        {
            "manifest": name,
            "false": recorded_false,
            "true": recorded_true,
            "same_jury": same_jury,
            "matches": (
                (recorded_false, recorded_true) == (sizes["false"], sizes["true"])
                if same_jury
                else None
            ),
        }
        for name, recorded_false, recorded_true, same_jury in strata.recorded
    ]
    compared = [item["matches"] for item in block["recorded_sizes"] if item["same_jury"]]
    block["sizes_match"] = all(compared) if compared else None
    weights = {name: (sizes[name] / population if population else 0.0) for name in STRATA}
    labeled = {
        name: [k for k in labels.values if strata.assignment.get(k) == name] for name in STRATA
    }
    block["strata"] = {
        name: {
            "population": sizes[name],
            "weight": weights[name],
            "labeled": len(labeled[name]),
            "labeled_true": sum(1 for k in labeled[name] if labels.values[k]),
            "labeled_false": sum(1 for k in labeled[name] if not labels.values[k]),
        }
        for name in STRATA
    }
    block["unstratified_labeled"] = sum(1 for k in labels.values if k not in strata.assignment)
    if not population:
        block["status"] = "empty_population"
        return block
    block["configurations"] = [
        stratified_block(config_id, units, labels.values, decisions, strata.assignment, weights)
        for config_id, decisions in entries
    ]
    return block


# -- Accord entre humains -------------------------------------------------------------------


def humans_report(labels: Labels) -> dict[str, Any]:
    """Accord entre annotateurs sur les clés multi-annotées : α de Krippendorff nominal sur
    {vrai, faux} (``undecidable`` = manquant), IC bootstrap (unités = clés, graine 0), nombre
    d'unités, d'annotateurs et d'égalités, accord brut de chaque paire d'annotateurs sur les clés
    étiquetées vrai ou faux par les deux. Pseudonymes cités tels qu'écrits."""
    if not labels.multi_keys:
        return {"status": "single_annotator", "ties": labels.ties}
    authors = sorted(
        a for a, votes in labels.by_author.items() if any(k in labels.multi_keys for k in votes)
    )

    def booleans(author: str) -> dict[str, bool]:
        return {k: v for k, v in labels.by_author[author].items() if isinstance(v, bool)}

    values = {author: booleans(author) for author in authors}
    keys = sorted(labels.multi_keys)
    units = [[values[a][k] for a in authors if k in values[a]] for k in keys]
    alpha = stats_agreement.krippendorff_alpha_nominal(units)
    low, high = stats_agreement.bootstrap_ci(
        units, stats_agreement.krippendorff_alpha_nominal, seed=BOOTSTRAP_SEED
    )
    pairs = []
    for i, first in enumerate(authors):
        for second in authors[i + 1 :]:
            shared = sorted(set(values[first]) & set(values[second]))
            agree = sum(1 for k in shared if values[first][k] == values[second][k])
            ci_low, ci_high = _wilson(agree, len(shared))
            pairs.append(
                {
                    "a": first,
                    "b": second,
                    "n": len(shared),
                    "agree": agree,
                    "rate": _ratio(agree, len(shared)),
                    "ci_low": ci_low,
                    "ci_high": ci_high,
                }
            )
    return {
        "status": "computed",
        "units": len(keys),
        "annotators": len(authors),
        "authors": authors,
        "ties": labels.ties,
        "alpha": _finite(alpha),
        "alpha_ci_low": _finite(low),
        "alpha_ci_high": _finite(high),
        "bootstrap": {"resamples": stats_agreement.BOOTSTRAP_RESAMPLES, "seed": BOOTSTRAP_SEED},
        "pairs": pairs,
    }


# -- Rapport --------------------------------------------------------------------------------


def configuration_order(judge_ids: Iterable[str]) -> list[str]:
    """``winnow``, les cascades (Haiku, Opus), ``mimo``, ``haiku``, ``opus``, puis les autres
    juges (ordre alphabétique), hors ``*-replay``."""
    known = {WINNOW, MIMO, HAIKU, OPUS}
    others = sorted({j for j in judge_ids if not j.endswith(REPLAY_SUFFIX)} - known)
    return [WINNOW, CASCADE, CASCADE_OPUS, MIMO, HAIKU, OPUS, *others]


def jury_report(
    units: Sequence[Unit],
    labels: Mapping[str, bool],
    judges: Mapping[str, JudgeData],
    jury: Sequence[str],
) -> dict[str, Any]:
    """Bloc ``jury`` (``calibrate --jury``) : pour chaque juge listé, dans l'ordre donné, statut,
    accord avec les étiquettes humaines, unités jugées et refus du modèle (taux sur les lignes) ;
    puis l'accord de chaque paire de juges présents sur les unités où les deux ont un verdict
    booléen. Un refus n'est jamais un verdict faux : il sort de l'accord comme une erreur."""
    entries: list[dict[str, Any]] = []
    present: list[JudgeData] = []
    for judge_id in jury:
        data = judges.get(judge_id, JudgeData(judge_id, "absent"))
        entry: dict[str, Any] = {"id": judge_id, "status": data.status}
        if data.present:
            present.append(data)
            verdicts = data.verdicts or {}
            refusals = sum(1 for v in verdicts.values() if v.refused)
            entry["lines"] = len(verdicts)
            entry["refusals"] = refusals
            entry["refusal_rate"] = _ratio(refusals, len(verdicts))
            entry["agreement"] = agreement(units, labels, decisions_of(data))
        entries.append(entry)
    pairs: list[dict[str, Any]] = []
    for index, first in enumerate(present):
        for second in present[index + 1 :]:
            a, b = decisions_of(first), decisions_of(second)
            n = agree = 0
            for unit in units:
                left, right = a.get(unit.key), b.get(unit.key)
                if left is None or right is None:
                    continue
                n += 1
                agree += left == right
            low, high = _wilson(agree, n)
            pairs.append(
                {
                    "judges": [first.id, second.id],
                    "n": n,
                    "agree": agree,
                    "rate": _ratio(agree, n),
                    "ci_low": low,
                    "ci_high": high,
                }
            )
    return {"judges": entries, "pairs": pairs}


def _units_summary(units: Sequence[Unit]) -> dict[str, int]:
    return {
        "total": len(units),
        "qwen": sum(1 for u in units if u.qwen),
        "non_qwen": sum(1 for u in units if not u.qwen),
        "counting": sum(1 for u in units if u.counting),
        "private": sum(1 for u in units if u.private),
        "models": len({u.model for u in units}),
        "responses": len({u.generation_key for u in units}),
    }


def _judge_entry(data: JudgeData) -> dict[str, Any]:
    return {
        "id": data.id,
        "status": data.status,
        "manifest": data.manifest_hash,
        "lines": len(data.verdicts or {}),
        "collected_batches": len(data.batch_costs),
    }


def build_report(
    *,
    campaign: str,
    generation_manifest: str,
    units: Sequence[Unit],
    judges: Mapping[str, JudgeData],
    labels: Labels,
    min_agreement: float | None,
    max_qwen_bias: float | None,
    margins: Sequence[float],
    projected_judgments: int,
    strata: Strata | None = None,
    jury: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Rapport de calibration (JSON) : aucune date, aucun texte, ordre fixe. ``strata`` : strates
    du tirage stratifié (``None`` : aucun manifeste, ``stratified`` vaut ``None``). ``jury``
    (``calibrate --jury``) : bloc ``jury`` ajouté ; sans lui, rapport inchangé."""
    order = configuration_order(judges)
    configurations: list[dict[str, Any]] = []
    candidates: list[dict[str, Any]] = []

    def candidate(entry_id: str, block: Mapping[str, Any], cost: Mapping[str, Any]) -> dict:
        verdict = admissibility(block, min_agreement, max_qwen_bias)
        if block["agreement"]["rate"] is not None:
            candidates.append(
                {
                    "id": entry_id,
                    "agreement": block["agreement"]["rate"],
                    "qwen_bias": block["qwen_bias"]["bias"],
                    "projected_usd": cost["projected_usd"],
                    "admissibility": verdict,
                }
            )
        return verdict

    cascade_sections: dict[str, dict[str, Any]] = {
        key: {"status": "computed", "missing": [], "margins": []} for _, _, key in CASCADES
    }
    cascade_specs = {cascade_name: (fallback, key) for cascade_name, fallback, key in CASCADES}
    weighted_inputs: list[tuple[str, Mapping[str, bool | None]]] = []
    for config_id in order:
        if config_id in cascade_specs:
            fallback_id, section_key = cascade_specs[config_id]
            cascade_section = cascade_sections[section_key]
            missing = [j for j in (WINNOW, fallback_id) if j not in judges or not judges[j].present]
            entry: dict[str, Any] = {"id": config_id, "kind": "cascade", "section": section_key}
            if missing:
                cascade_section.update(status="not_simulable", missing=missing)
                entry["status"] = "not_simulable"
            else:
                cascade_section["margins"] = cascade(
                    units,
                    labels.values,
                    judges[WINNOW],
                    judges[fallback_id],
                    margins,
                    projected_judgments,
                    config_id,
                )
                for margin_entry in cascade_section["margins"]:
                    margin_entry["admissibility"] = candidate(
                        margin_entry["id"], margin_entry, margin_entry["cost"]
                    )
                    weighted_inputs.append(
                        (
                            margin_entry["id"],
                            cascade_decisions(
                                judges[WINNOW].verdicts or {},
                                judges[fallback_id].verdicts or {},
                                margin_entry["margin"],
                            )[0],
                        )
                    )
                entry["status"] = "computed"
            configurations.append(entry)
            continue
        data = judges.get(config_id, JudgeData(config_id, "absent"))
        entry = {"id": config_id, "kind": "judge", "status": data.status}
        if data.present:
            entry["coverage"] = coverage(units, data)
            entry["cost"] = judge_cost(data, projected_judgments)
            entry.update(measures(units, labels.values, decisions_of(data)))
            entry["admissibility"] = candidate(config_id, entry, entry["cost"])
            weighted_inputs.append((config_id, decisions_of(data)))
        configurations.append(entry)

    stability_entries = []
    for config_id in order:
        if config_id in CASCADE_IDS:
            continue
        base = judges.get(config_id, JudgeData(config_id, "absent"))
        replay = judges.get(config_id + REPLAY_SUFFIX)
        if base.status == "absent" and (replay is None or replay.status == "absent"):
            continue
        stability_entries.append(stability(base, replay))

    report = {
        "campaign": campaign,
        "generation_manifest": generation_manifest,
        "units": _units_summary(units),
        "labels": {
            "file_present": labels.file_present,
            "lines": labels.lines,
            "used": len(labels.values),
            "true": sum(1 for v in labels.values.values() if v),
            "false": sum(1 for v in labels.values.values() if not v),
            "undecidable": labels.undecidable,
            "to_label": labels.to_label,
            "other_campaigns": labels.other_campaigns,
            "authors": len(labels.by_author),
            "multi_annotated": len(labels.multi_keys),
            "ties": labels.ties,
        },
        "settings": {
            "min_agreement": min_agreement,
            "max_qwen_bias": max_qwen_bias,
            "cascade_margins": list(margins),
            "projected_judgments": projected_judgments,
        },
        "judges": [_judge_entry(judges[j]) for j in sorted(judges)],
        "configurations": configurations,
        "cascade": cascade_sections["cascade"],
        "cascade_opus": cascade_sections["cascade_opus"],
        "stability": stability_entries,
        "stratified": (
            None if strata is None else stratified_report(strata, units, labels, weighted_inputs)
        ),
        "humans": humans_report(labels),
        "proposal": proposal(candidates, min_agreement, max_qwen_bias),
    }
    if jury is not None:
        report["jury"] = jury_report(units, labels.values, judges, jury)
    return report


# -- Échantillon à étiqueter ----------------------------------------------------------------


def _hash_key(seed: int, salt: str) -> Callable[[str], tuple[str, str]]:
    return lambda key: (sha256_hex([seed, salt, key]), key)


def _model_items(units: Sequence[Unit], quota: int, seed: int) -> list[Unit]:
    """Réponses triées par empreinte, un critère par réponse et par tour jusqu'au quota."""
    by_response: dict[str, list[Unit]] = {}
    for unit in units:
        by_response.setdefault(unit.generation_key, []).append(unit)
    order = _hash_key(seed, "calibration")
    responses = [
        sorted(by_response[gk], key=lambda u: order(u.key)) for gk in sorted(by_response, key=order)
    ]
    chosen: list[Unit] = []
    depth = 0
    while len(chosen) < quota and any(depth < len(r) for r in responses):
        for criteria in responses:
            if depth < len(criteria) and len(chosen) < quota:
                chosen.append(criteria[depth])
        depth += 1
    return chosen


def order_items(units: Sequence[Unit], seed: int) -> list[Unit]:
    """Ordre final des items à étiqueter : empreinte ``[seed, "calibration-order", key]``."""
    order = _hash_key(seed, "calibration-order")
    return sorted(units, key=lambda u: order(u.key))


def order_items_for(units: Sequence[Unit], seed: int, annotator: str) -> list[Unit]:
    """Ordre propre à un annotateur : empreinte ``[seed, "calibration-order", A, key]``."""
    return sorted(
        units, key=lambda u: (sha256_hex([seed, "calibration-order", annotator, u.key]), u.key)
    )


@dataclass(frozen=True)
class Sample:
    items: list[Unit]
    quotas: dict[str, int]  # modèle → quota
    drawn: dict[str, int]  # modèle → critères tirés
    groups: dict[str, int]  # « qwen » / « non_qwen » → quota du groupe


def draw_sample(units: Sequence[Unit], size: int, seed: int) -> Sample:
    """Moitié Qwen, moitié non-Qwen (tout à un groupe si l'autre est vide ; un éventuel reste
    au groupe Qwen), partagé à parts égales entre les modèles du groupe (reste aux premiers
    tags) ; ordre final par empreinte ``[seed, "calibration-order", key]``."""
    groups = {
        "qwen": [u for u in units if u.qwen],
        "non_qwen": [u for u in units if not u.qwen],
    }
    if groups["qwen"] and groups["non_qwen"]:
        group_quotas = {"qwen": size - size // 2, "non_qwen": size // 2}
    else:
        group_quotas = {name: (size if members else 0) for name, members in groups.items()}
    quotas: dict[str, int] = {}
    drawn: dict[str, int] = {}
    items: list[Unit] = []
    for name in ("qwen", "non_qwen"):
        models = sorted({u.model for u in groups[name]})
        if not models:
            continue
        share, rest = divmod(group_quotas[name], len(models))
        for index, model in enumerate(models):
            quota = share + (1 if index < rest else 0)
            chosen = _model_items([u for u in groups[name] if u.model == model], quota, seed)
            quotas[model], drawn[model] = quota, len(chosen)
            items.extend(chosen)
    order = _hash_key(seed, "calibration-order")
    items.sort(key=lambda u: order(u.key))
    return Sample(items=items, quotas=quotas, drawn=drawn, groups=group_quotas)
