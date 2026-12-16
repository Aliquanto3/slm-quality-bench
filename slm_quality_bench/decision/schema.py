"""Schémas ``qb.decision/1`` (une ligne de ``decisions.jsonl``) et ``qb.decision_manifest/1``
(``manifest.json`` d'une campagne de décision), contrat § 3 et § 4 (AD-20). Seuls ``decision/``
et ``report/decision.py`` les lisent (exception à REVIEW §2, écrite dans AD-20).

Écart au contrat, signalé : un modèle hébergé (Gemini) n'a ni carte ni processeur local ; ses
lignes portent ``device: cloud``. ``cost_usd`` est un champ facultatif (lignes hébergées) : il
sert au plafond cumulé ``max_cost_usd`` à la reprise.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import jsonschema

DECISION_SCHEMA_ID = "qb.decision/1"
MANIFEST_SCHEMA_ID = "qb.decision_manifest/1"
ENGINES = ("systemone", "slm_probs")
BACKENDS = ("ollama", "llamacpp", "gemini")
DEVICES = ("gpu", "cpu", "cloud")
MODES = ("single", "all")
STATUSES = ("ok", "error", "blocked", "context_exceeded")

_TEXT = {"type": "string", "minLength": 1}
_MAYBE_TEXT = {"type": ["string", "null"]}
_HASH = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
_PROBABILITY = {"type": "number", "minimum": 0, "maximum": 1}

DECISION_V1: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "schema",
        "key",
        "manifest",
        "campaign",
        "model",
        "engine",
        "backend",
        "device",
        "item_id",
        "split",
        "variant",
        "decision_type",
        "mode",
        "status",
        "answers",
        "wall_s",
        "tokens",
        "model_reported",
        "error",
        "created_at",
    ],
    "properties": {
        "schema": {"const": DECISION_SCHEMA_ID},
        "key": _TEXT,
        "manifest": _HASH,
        "campaign": _TEXT,
        "model": _TEXT,
        "engine": {"enum": list(ENGINES)},
        "backend": {"enum": list(BACKENDS)},
        "device": {"enum": list(DEVICES)},
        "item_id": _TEXT,
        "split": {"enum": ["calib", "test"]},
        "variant": {"enum": ["base", "no_accents", "en_labels", "injection"]},
        "decision_type": _TEXT,
        "mode": {"enum": list(MODES)},
        "status": {"enum": list(STATUSES)},
        "answers": {
            "type": "object",
            "additionalProperties": {
                "type": "object",
                "additionalProperties": False,
                "required": ["probabilities", "label_mass"],
                "properties": {
                    "probabilities": {
                        "type": "object",
                        "minProperties": 2,
                        "additionalProperties": _PROBABILITY,
                    },
                    "label_mass": {"type": ["number", "null"], "minimum": 0},
                },
            },
        },
        "wall_s": {"type": "number", "minimum": 0},
        "tokens": {
            "type": "object",
            "additionalProperties": False,
            "required": ["input"],
            "properties": {"input": {"type": ["integer", "null"], "minimum": 0}},
        },
        "model_reported": _MAYBE_TEXT,
        "error": _MAYBE_TEXT,
        "created_at": _TEXT,
        "cost_usd": {"type": "number", "minimum": 0},
    },
}

MANIFEST_V1: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["schema", "campaign", "blocking", "informative"],
    "properties": {
        "schema": {"const": MANIFEST_SCHEMA_ID},
        "campaign": _TEXT,
        "blocking": {
            "type": "object",
            "required": ["set", "seed", "models", "harness_hash", "cloud_filter"],
        },
        "informative": {"type": "object"},
    },
}


class DecisionSchemaError(ValueError):
    """Ligne ou manifeste de décision hors schéma."""


def _check(schema: Mapping[str, Any], record: Mapping[str, Any], what: str) -> None:
    error = jsonschema.exceptions.best_match(
        jsonschema.Draft202012Validator(schema).iter_errors(record)
    )
    if error is not None:
        where = "/".join(str(part) for part in error.absolute_path) or "(racine)"
        raise DecisionSchemaError(f"{what} hors schéma : {where} : {error.message}")


def validate_decision(record: Mapping[str, Any]) -> None:
    _check(DECISION_V1, record, DECISION_SCHEMA_ID)
    if record["status"] == "ok" and not record["answers"]:
        raise DecisionSchemaError(f"{DECISION_SCHEMA_ID} : ligne ok sans réponse")


def validate_manifest(manifest: Mapping[str, Any]) -> None:
    _check(MANIFEST_V1, manifest, MANIFEST_SCHEMA_ID)
