"""Aide commune aux vérificateurs : comparer un fichier produit à un texte attendu et classer un
écart de forme en ``presque`` (contrat § 3). Les vérificateurs des familles l'importent ; ils
restent libres de leurs propres comparaisons (CSV, JSON…)."""

from __future__ import annotations

import codecs
from collections.abc import Callable

from .schema import VerifierResult


def _decode(data: bytes) -> tuple[str | None, list[str]]:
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


def _final(text: str) -> str:
    """Un saut de ligne final unique n'est jamais une faute (présent ou absent)."""
    return text[:-1] if text.endswith("\n") else text


_NORMALIZATIONS: tuple[tuple[str, Callable[[str], str]], ...] = (
    ("fin_de_ligne", lambda s: s.replace("\r\n", "\n").replace("\r", "\n")),
    ("espaces", lambda s: "\n".join(line.strip(" \t") for line in s.split("\n"))),
    ("guillemets", lambda s: s.replace('"', "").replace("'", "")),
)


def compare_text(actual: bytes, expected: str) -> VerifierResult:
    """``reussi`` si ``actual`` est ``expected`` en UTF-8 sans BOM (saut de ligne final
    indifférent) ; ``presque`` si le contenu ne diffère que par la forme (le premier défaut
    trouvé, dans l'ordre encodage ou BOM, fins de ligne, espaces, guillemets, donne le motif) ;
    ``echec`` sinon.

    Seule la sortie produite est normalisée ; ``expected`` est pris tel quel (en ``\\n``, sans
    espace en bord de ligne ni guillemet superflu) : un guillemet ou un espace attendu et absent
    de la sortie est un ``echec``, jamais une réussite. Un attendu indenté ou avec guillemets se
    compare donc par le vérificateur lui-même s'il veut un ``presque`` plus fin."""
    text, faults = _decode(actual)
    if text is None:
        return VerifierResult.failure("fichier illisible (ni UTF-8, ni UTF-16, ni cp1252)")
    got, want = text, _final(expected)
    if _final(got) == want:
        return _verdict(faults)
    for reason, normalize in _NORMALIZATIONS:
        new_got = normalize(got)
        if new_got != got:
            faults.append(reason)
        got = new_got
        if _final(got) == want:
            return _verdict(faults)
    return VerifierResult.failure("contenu différent de l'attendu")


def _verdict(faults: list[str]) -> VerifierResult:
    if not faults:
        return VerifierResult.success()
    return VerifierResult.near(faults[0], f"forme fautive : {', '.join(faults)}")
