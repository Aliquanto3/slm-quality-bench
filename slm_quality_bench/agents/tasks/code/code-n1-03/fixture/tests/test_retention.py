"""Rétention des transcriptions (story 3.3) : ``retention.py`` et ses avertissements dans les mesures."""

from __future__ import annotations

import json
import sys
from datetime import date, datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import retention


def reglages(tmp_path: Path, contenu) -> Path:
    (tmp_path / "settings.json").write_text(
        contenu if isinstance(contenu, str) else json.dumps(contenu), encoding="utf-8"
    )
    return tmp_path


def test_periode_sans_fichier_ni_cle(tmp_path):
    assert retention.periode(tmp_path) == (30, "defaut")
    assert retention.periode(reglages(tmp_path, {"effortLevel": "medium"})) == (30, "defaut")


def test_periode_reglee(tmp_path):
    assert retention.periode(reglages(tmp_path, {"cleanupPeriodDays": 90})) == (90, "reglage")
    assert retention.periode(reglages(tmp_path, {"cleanupPeriodDays": 1})) == (1, "reglage")


@pytest.mark.parametrize("valeur", [0, -3, "x", "90", True, False, 12.5, None, [90]])
def test_periode_valeur_invalide(tmp_path, valeur):
    assert retention.periode(reglages(tmp_path, {"cleanupPeriodDays": valeur})) == (30, "invalide")


@pytest.mark.parametrize("texte", ["{pas du json", "[1, 2]", '"x"'])
def test_periode_fichier_illisible(tmp_path, texte):
    assert retention.periode(reglages(tmp_path, texte)) == (30, "invalide")


def test_horizon():
    assert retention.horizon(30, date(2026, 12, 21)) == date(2026, 11, 21)
    assert retention.horizon(30, datetime(2026, 12, 21, 23, 59)) == date(2026, 11, 21)
    assert retention.horizon(180, date(2026, 12, 21)) == date(2026, 6, 24)


def test_periode_flottant_entier_compte_comme_entier(tmp_path):
    # JSON ne distingue pas 365 de 365.0 pour Claude Code : le kit non plus.
    assert retention.periode(reglages(tmp_path, '{"cleanupPeriodDays": 365.0}')) == (365, "reglage")
