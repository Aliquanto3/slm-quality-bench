"""Graphiques SVG écrits à la main (aucune bibliothèque de tracé), à la charte générique v2.1,
thème clair (style « document » d'une figure insérée dans un rapport) : score et IC à 95 % de
chaque modèle d'un périmètre, produits depuis le résumé seul. Une seule série par graphique, donc
``primaire`` pour le point du score (``cat-1``, premier de l'ordre des séries). L'IC est un trait
épais en ``trait-fort`` (au moins 3:1 sur ``surface``, comme toute marque non textuelle), sous le
point. Le renfort de la couleur est la forme : point plein pour le groupe de tête, creux sinon.
Titre et ``aria-label`` en français, nombres au format français."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from xml.sax.saxutils import escape, quoteattr

from .markdown import chart_name, engine_mark, fr_int, fr_percent, mark_suffix, scope_title

# Jetons v2.1 du thème clair (dépôt charte-generique, skills/charte/dist/charte.css), choisis
# par usage.
PRIMARY = "#1D5BC2"  # primaire : point du score, titre
INTERVAL = "#808A97"  # trait-fort : IC, marque non textuelle (>= 3:1 sur surface)
TEXT = "#121821"  # texte
MUTED = "#4F5A68"  # texte-attenue
GRID = "#CED5DF"  # trait : grille décorative
BACKGROUND = "#FFFFFF"  # surface
# Piles de la charte : Sora (titres) et Atkinson Hyperlegible (texte), avec leurs replis.
FONT_TITLE = "Sora, system-ui, 'Segoe UI', Roboto, sans-serif"
FONT = "'Atkinson Hyperlegible', system-ui, 'Segoe UI', Roboto, sans-serif"

WIDTH = 760
LABEL_WIDTH = 220
VALUE_WIDTH = 90
TOP = 64
ROW = 30
BOTTOM = 40


def _x(value: float) -> float:
    plot = WIDTH - LABEL_WIDTH - VALUE_WIDTH - 20
    return LABEL_WIDTH + max(0.0, min(1.0, value)) * plot


def _num(value: float) -> str:
    return f"{value:.1f}"


def _no_score(entry: Mapping[str, Any]) -> str:
    return "sans score" if entry.get("eligible", True) else "hors classement"


def scope_chart(track: str, scope: Mapping[str, Any], mark: str = "") -> str:
    """SVG d'un périmètre : un point (score) et un segment (IC à 95 %) par modèle, dans l'ordre
    des groupes puis des scores. ``mark`` (``‡`` sous llama.cpp) suit le tag de chaque modèle."""
    title = scope_title(track, scope["usage"])
    entries = sorted(
        scope["models"],
        key=lambda e: (e["group"] is None, e["group"] or 0, -(e["mean"] or 0.0)),
    )
    height = TOP + ROW * max(1, len(entries)) + BOTTOM
    described = []
    for e in entries:
        name = e["model"] + mark_suffix(mark)
        if e["mean"] is None:
            described.append(f"{name} : {_no_score(e)}")
        else:
            described.append(
                f"{name} : {fr_percent(e['mean'])} (IC à 95 % de "
                f"{fr_percent(e['ci_low'])} à {fr_percent(e['ci_high'])})"
            )
    label = f"{title}. " + " ; ".join(described) + "."
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" '
        f'viewBox="0 0 {WIDTH} {height}" role="img" aria-label={quoteattr(label)}>',
        f"<title>{escape(title)}</title>",
        f"<desc>{escape(label)}</desc>",
        f'<rect width="{WIDTH}" height="{height}" fill="{BACKGROUND}"/>',
        f'<text x="16" y="28" font-family="{FONT_TITLE}" font-size="16" font-weight="600" '
        f'fill="{PRIMARY}">{escape(title)}</text>',
        f'<text x="16" y="48" font-family="{FONT}" font-size="12" fill="{MUTED}">'
        "Score moyen par unité et IC à 95 % ; point plein : groupe de tête (indiscernable du meneur)</text>",
    ]
    axis_y = TOP + ROW * max(1, len(entries))
    for tick in (0.0, 0.25, 0.5, 0.75, 1.0):
        x = _num(_x(tick))
        parts.append(
            f'<line x1="{x}" y1="{TOP - 6}" x2="{x}" y2="{axis_y}" stroke="{GRID}" '
            'stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{x}" y="{axis_y + 18}" font-family="{FONT}" font-size="11" '
            f'fill="{MUTED}" text-anchor="middle">{escape(fr_percent(tick, 0))}</text>'
        )
    for index, e in enumerate(entries):
        y = TOP + ROW * index + ROW / 2
        parts.append(
            f'<text x="{LABEL_WIDTH - 12}" y="{_num(y + 4)}" font-family="{FONT}" '
            f'font-size="12" fill="{TEXT}" text-anchor="end">{escape(e["model"] + mark_suffix(mark))}</text>'
        )
        if e["mean"] is None:
            parts.append(
                f'<text x="{WIDTH - VALUE_WIDTH}" y="{_num(y + 4)}" font-family="{FONT}" '
                f'font-size="12" fill="{MUTED}">{escape(_no_score(e))}</text>'
            )
            continue
        if e["ci_low"] is not None and e["ci_high"] is not None:
            parts.append(
                f'<line x1="{_num(_x(e["ci_low"]))}" y1="{_num(y)}" '
                f'x2="{_num(_x(e["ci_high"]))}" y2="{_num(y)}" stroke="{INTERVAL}" '
                'stroke-width="4" stroke-linecap="round"/>'
            )
        leader = e["model"] == scope["leader"]
        parts.append(
            f'<circle cx="{_num(_x(e["mean"]))}" cy="{_num(y)}" r="6" '
            f'fill="{PRIMARY if leader or e["group"] == 1 else BACKGROUND}" '
            f'stroke="{PRIMARY}" stroke-width="2"/>'
        )
        parts.append(
            f'<text x="{WIDTH - VALUE_WIDTH}" y="{_num(y + 4)}" font-family="{FONT}" '
            f'font-size="12" fill="{TEXT}">{escape(fr_percent(e["mean"]))}</text>'
        )
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def charts(summary: Mapping[str, Any]) -> dict[str, str]:
    """Nom de fichier (sous ``charts/``) → SVG, un par périmètre de chaque piste."""
    result = {}
    mark = engine_mark(summary)
    for block in summary["tracks"]:
        for scope in block["scopes"]:
            result[chart_name(block["track"], scope["usage"])] = scope_chart(
                block["track"], scope, mark
            )
    return result


# --- Rapport de décision (story 5b) ---------------------------------------------------------

CURVE_HEIGHT = 360
CURVE_LEFT = 60
CURVE_RIGHT = 200
CURVE_TOP = 64
CURVE_BOTTOM = 56


def _cx(coverage: float) -> float:
    plot = WIDTH - CURVE_LEFT - CURVE_RIGHT
    return CURVE_LEFT + max(0.0, min(1.0, coverage)) * plot


def _cy(accuracy: float) -> float:
    plot = CURVE_HEIGHT - CURVE_TOP - CURVE_BOTTOM
    return CURVE_TOP + (1.0 - max(0.0, min(1.0, accuracy))) * plot


def coverage_chart(title: str, pair: Mapping[str, Any]) -> str:
    """SVG couverture/justesse d'une paire (modèle de décision, SLM) d'après le résumé seul :
    la droite du témoin au hasard (du SLM seul à gauche au modèle de décision seul à droite), la
    justesse du SLM seul, le point de la cascade au seuil retenu et la borne de l'oracle ; la
    courbe aux autres seuils candidats si le résumé la porte (``test.curve``, facultatif), jamais
    inventée sinon."""
    test = pair["test"]
    slm, decider = test["slm_accuracy"], test["decider_accuracy"]
    cascade, coverage = test["cascade_accuracy"], test["coverage"]
    oracle, oracle_coverage = test["oracle_accuracy"], test["oracle_coverage"]
    full_title = f"{title} : {pair['decider']} avec {pair['slm']} ({pair['device']})"
    label = (
        f"{full_title}. Cascade : {fr_percent(cascade)} de justesse pour {fr_percent(coverage)} "
        f"des questions traitées par le modèle de décision ; témoin au hasard à la même "
        f"couverture : {fr_percent(test['random_accuracy'])} ; SLM seul : {fr_percent(slm)} ; "
        f"modèle de décision seul : {fr_percent(decider)}."
    )
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{CURVE_HEIGHT}" '
        f'viewBox="0 0 {WIDTH} {CURVE_HEIGHT}" role="img" aria-label={quoteattr(label)}>',
        f"<title>{escape(full_title)}</title>",
        f"<desc>{escape(label)}</desc>",
        f'<rect width="{WIDTH}" height="{CURVE_HEIGHT}" fill="{BACKGROUND}"/>',
        f'<text x="16" y="28" font-family="{FONT_TITLE}" font-size="16" font-weight="600" '
        f'fill="{PRIMARY}">{escape(full_title)}</text>',
        f'<text x="16" y="48" font-family="{FONT}" font-size="12" fill="{MUTED}">'
        "Justesse selon la part des questions traitées par le modèle de décision</text>",
    ]
    base_y = CURVE_HEIGHT - CURVE_BOTTOM
    for tick in (0.0, 0.25, 0.5, 0.75, 1.0):
        x, y = _num(_cx(tick)), _num(_cy(tick))
        parts.append(
            f'<line x1="{x}" y1="{CURVE_TOP}" x2="{x}" y2="{base_y}" stroke="{GRID}" '
            'stroke-width="1"/>'
        )
        parts.append(
            f'<line x1="{CURVE_LEFT}" y1="{y}" x2="{_num(_cx(1.0))}" y2="{y}" stroke="{GRID}" '
            'stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{x}" y="{base_y + 18}" font-family="{FONT}" font-size="11" fill="{MUTED}" '
            f'text-anchor="middle">{escape(fr_percent(tick, 0))}</text>'
        )
        parts.append(
            f'<text x="{CURVE_LEFT - 8}" y="{_num(_cy(tick) + 4)}" font-family="{FONT}" '
            f'font-size="11" fill="{MUTED}" text-anchor="end">{escape(fr_percent(tick, 0))}</text>'
        )
    parts.append(
        f'<text x="{_num(_cx(0.5))}" y="{base_y + 40}" font-family="{FONT}" font-size="12" '
        f'fill="{TEXT}" text-anchor="middle">Part des questions traitées par le modèle de '
        "décision</text>"
    )
    if slm is not None:
        parts.append(
            f'<line x1="{_num(_cx(0.0))}" y1="{_num(_cy(slm))}" x2="{_num(_cx(1.0))}" '
            f'y2="{_num(_cy(slm))}" stroke="{INTERVAL}" stroke-width="2"/>'
        )
        if decider is not None:
            parts.append(
                f'<line x1="{_num(_cx(0.0))}" y1="{_num(_cy(slm))}" x2="{_num(_cx(1.0))}" '
                f'y2="{_num(_cy(decider))}" stroke="{MUTED}" stroke-width="2" '
                'stroke-dasharray="6 4"/>'
            )
    curve = [
        (point[0], point[1])
        for point in test.get("curve") or ()
        if point[0] is not None and point[1] is not None
    ]
    if curve:
        # Courbe mesurée sur test aux seuils candidats (champ facultatif ``test.curve``).
        coords = " ".join(f"{_num(_cx(c))},{_num(_cy(a))}" for c, a in sorted(curve))
        parts.append(
            f'<polyline points="{coords}" fill="none" stroke="{PRIMARY}" stroke-width="2" '
            'stroke-opacity="0.6"/>'
        )
    if oracle is not None and oracle_coverage is not None:
        parts.append(
            f'<circle cx="{_num(_cx(oracle_coverage))}" cy="{_num(_cy(oracle))}" r="6" '
            f'fill="{BACKGROUND}" stroke="{PRIMARY}" stroke-width="2"/>'
        )
    if cascade is not None and coverage is not None:
        parts.append(
            f'<circle cx="{_num(_cx(coverage))}" cy="{_num(_cy(cascade))}" r="6" '
            f'fill="{PRIMARY}" stroke="{PRIMARY}" stroke-width="2"/>'
        )
    legend_x = WIDTH - CURVE_RIGHT + 16
    entries = (
        ("Cascade (seuil retenu)", f"{fr_percent(cascade)}", PRIMARY),
        ("Témoin au hasard", f"{fr_percent(test['random_accuracy'])}", MUTED),
        ("SLM seul", f"{fr_percent(slm)}", INTERVAL),
        ("Borne de l'oracle", f"{fr_percent(oracle)}", PRIMARY),
    )
    if curve:
        entries += (("Courbe aux autres seuils", f"{fr_int(len(curve))} points", PRIMARY),)
    for index, (name, value, color) in enumerate(entries):
        y = CURVE_TOP + 20 + 40 * index
        parts.append(
            f'<text x="{legend_x}" y="{y}" font-family="{FONT}" font-size="12" '
            f'fill="{color}">{escape(name)}</text>'
        )
        parts.append(
            f'<text x="{legend_x}" y="{y + 16}" font-family="{FONT}" font-size="12" '
            f'fill="{TEXT}">{escape(value)}</text>'
        )
    parts.append("</svg>")
    return "\n".join(parts) + "\n"
