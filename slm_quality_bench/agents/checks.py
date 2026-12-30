"""Aide commune aux vérificateurs : décoder un fichier produit (``decode_text``), le comparer à un
texte attendu et classer un écart de forme en ``presque`` (contrat § 3). Les vérificateurs des familles l'importent ; ils
restent libres de leurs propres comparaisons (CSV, JSON…)."""

from __future__ import annotations

import codecs
from collections.abc import Callable

from .schema import VerifierResult

# Défaut de ``compare_text(crlf_ok=…)``, tenu ici seul (contrat § 3) : la tour est sous Windows,
# où Python (mode texte) et PowerShell écrivent CRLF ; ce n'est une faute que si la consigne
# impose LF.
CRLF_OK = True


def decode_text(data: bytes) -> tuple[str | None, list[str]]:
    """Texte et défauts d'encodage : UTF-16 avec BOM ou cp1252 → ``encodage`` ; BOM UTF-8 →
    ``bom``. ``None`` si rien ne décode."""
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        try:
            return data.decode("utf-16"), ["encodage"]
        except UnicodeDecodeError:
            return None, []
    if data.startswith(codecs.BOM_UTF8):
        try:
            return data[len(codecs.BOM_UTF8) :].decode("utf-8"), ["bom"]
        except UnicodeDecodeError:
            return None, []
    try:
        return data.decode("utf-8"), []
    except UnicodeDecodeError:
        pass
    try:
        return data.decode("cp1252"), ["encodage"]
    except UnicodeDecodeError:
        return None, []


_decode = decode_text  # ancien nom, gardé


def _final(text: str) -> str:
    """Un saut de ligne final unique n'est jamais une faute (présent ou absent)."""
    return text[:-1] if text.endswith("\n") else text


_NORMALIZATIONS: tuple[tuple[str, Callable[[str], str]], ...] = (
    ("fin_de_ligne", lambda s: s.replace("\r\n", "\n").replace("\r", "\n")),
    ("espaces", lambda s: "\n".join(line.strip(" \t") for line in s.split("\n"))),
    ("guillemets", lambda s: s.replace('"', "").replace("'", "")),
)


def compare_text(actual: bytes, expected: str, *, crlf_ok: bool = CRLF_OK) -> VerifierResult:
    """``reussi`` si ``actual`` est ``expected`` en UTF-8 sans BOM (saut de ligne final
    indifférent ; avec ``crlf_ok``, des fins de ligne CRLF valent LF sans motif, ``expected``
    étant écrit en LF ; une tâche dont la consigne impose LF passe ``crlf_ok=False``) ;
    ``presque`` si le contenu ne diffère que par la forme (le premier défaut trouvé,
    dans l'ordre encodage ou BOM, fins de ligne, espaces, guillemets, donne le motif) ; ``echec``
    sinon.

    Une étape de normalisation ne compte que si elle change la sortie produite ; la sortie
    normalisée est alors comparée à ``expected`` tel quel, puis à ``expected`` passé par les
    mêmes étapes (une apostrophe attendue, « l'eau », n'empêche pas de classer en ``presque``
    une sortie entourée de guillemets), à condition que la sortie (fins de ligne en ``\\n``)
    contienne l'attendu, dans l'ordre : elle n'a fait qu'ajouter des espaces ou des guillemets.
    Un guillemet ou un espace attendu et absent de la sortie reste donc un ``echec``, même si la
    sortie a d'autres défauts de forme."""
    text, faults = decode_text(actual)
    if text is None:
        return VerifierResult.failure("fichier illisible (ni UTF-8, ni UTF-16, ni cp1252)")
    if crlf_ok:
        text = text.replace("\r\n", "\n")  # un CR isolé reste un défaut ``fin_de_ligne``
    got, want, normalized_want = text, _final(expected), expected
    adds_only = _contains_in_order(_NORMALIZATIONS[0][1](text), want)
    if _final(got) == want:
        return _verdict(faults)
    for reason, normalize in _NORMALIZATIONS:
        new_got, normalized_want = normalize(got), normalize(normalized_want)
        if new_got == got:
            continue  # l'étape ne touche pas la sortie : aucun défaut, rien de nouveau à comparer
        faults.append(reason)
        got = new_got
        if _final(got) == want or (adds_only and _final(got) == _final(normalized_want)):
            return _verdict(faults)
    return VerifierResult.failure("contenu différent de l'attendu")


def _contains_in_order(text: str, sub: str) -> bool:
    """Vrai si ``sub`` s'obtient en retirant des caractères de ``text`` (sous-suite)."""
    chars = iter(text)
    return all(c in chars for c in sub)


def _verdict(faults: list[str]) -> VerifierResult:
    if not faults:
        return VerifierResult.success()
    return VerifierResult.near(faults[0], f"forme fautive : {', '.join(faults)}")
