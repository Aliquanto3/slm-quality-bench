"""Configurations de campagne et de jeu (AD-8) : seul module qui lit les YAML.

``load_set(path, sources, refused)`` lit ``slm_quality_bench/sets/<set>.yaml`` (sources,
effectifs, graines). Le catalogue des sources (``questions/schema.py``) lui est passé par
l'appelant : ``common/`` n'importe jamais ``questions/`` (sens des dépendances du spine).

``load_judges(path)`` lit ``slm_quality_bench/judges.yaml`` (AD-16) : un ``JudgeConfig`` par
juge, clés fermées par ``kind``, empreinte ``config_hash`` de sa partie bloquante.

``load_pilot_settings(path)`` lit ``slm_quality_bench/pilot.yaml`` (commande ``pilot``,
CAP-8) : références hors ligne, budget, seuils et plafonds candidats.

``load_campaign(path)`` lit ``slm_quality_bench/campaigns/<c>.yaml``, applique les valeurs
par défaut d'AD-8, refuse toute clé inconnue (et toute clé en double) et calcule
``generation_hash`` sur la section ``generation`` résolue : un commentaire ou un ordre de clés
différent ne change pas l'empreinte, une valeur par défaut rendue explicite non plus.
"""

from __future__ import annotations

import copy
import math
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, Protocol

import yaml

from .canonical import sha256_hex
from .gpu import DEFAULT_MAX_IDLE_USED_MIB, DEFAULT_RELEASE_WAIT_S, GpuCheckSettings
from .paths import CATALOG_ENV, OLD_BENCH_ENV, check_id, origin_dir
from .schemas import TRACKS, USAGES

# Marge d'AD-5 sur le prompt estimé : palier num_ctx ≥ est × 1,25 + plafond de réponse (lue
# par build-set, questions/build.py, et par le plan de génération, generation/runner.py).
CONTEXT_MARGIN = 1.25
DEFAULT_GENERATION: dict[str, Any] = {
    "request": {"temperature": 0, "seed_base": 0, "k": 1},
    "caps": {"think_on": {"reasoning": 4096, "default": 2048}, "think_off": {"default": 2048}},
    "num_ctx_tiers": [4096, 8192, 16384, 32768],
    "max_attempts": 3,
    "max_consecutive_errors": 5,
    "ollama_wait_s": 600,
    "max_tool_calls_per_turn": 8,
    "min_prefill_tok_s": 50,
    "selection": None,
}
_GENERATION_KEYS = {*DEFAULT_GENERATION, "models", "backend", "llamacpp"}
_MODEL_KEYS = {"tag", "family", "tracks", "think_off", "think_on", "num_ctx_max"}
_MODEL_REQUIRED = ("tag", "family", "tracks", "num_ctx_max")
# Moteurs (AD-19) : ``generation.backend`` absent = Ollama. Les clés propres à llama.cpp
# (``generation.backend``, ``generation.llamacpp``, ``gguf`` et ``gguf_sha256`` des modèles) ne
# sont émises que sous llama.cpp : l'empreinte d'une campagne Ollama ne change pas.
BACKEND_OLLAMA = "ollama"
BACKEND_LLAMACPP = "llamacpp"
BACKENDS = (BACKEND_OLLAMA, BACKEND_LLAMACPP)
LLAMACPP_TAG_PREFIX = "llamacpp/"
_LLAMACPP_MODEL_KEYS = ("gguf", "gguf_sha256")
# Clé facultative sous llama.cpp (AD-19, story 5.4) : niveau de ``reasoning_effort`` pour un gabarit
# qui ne lit pas ``enable_thinking``. Émise seulement si présente : l'empreinte des autres ne change pas.
_REASONING_EFFORT_KEY = "reasoning_effort"
# Valeurs qui coupent le raisonnement (gabarit d'Olala) : refusées, la clé ne vaut qu'en think_on.
_REASONING_EFFORT_OFF = ("none", "disabled")
_LLAMACPP_KEYS = {"binary", "fork", "build", "ngl", "extra_args", "wait_s", "sampling"}
_LLAMACPP_REQUIRED = ("binary", "fork", "build", "ngl", "sampling")
DEFAULT_LLAMACPP_WAIT_S = 600
# Options de llama-server posées par le client (AD-19) ou qui téléchargent : refusées dans
# ``extra_args`` (forme ``--opt valeur`` ou ``--opt=valeur``).
_LLAMACPP_RESERVED_ARGS = frozenset(
    {
        "--host",
        "--port",
        "-m",
        "--model",
        "-mu",
        "--model-url",
        "-hf",
        "-hfr",
        "--hf-repo",
        "-hff",
        "--hf-file",
        "-dr",
        "--docker-repo",
        "-c",
        "--ctx-size",
        "-ngl",
        "--gpu-layers",
        "--n-gpu-layers",
        "-np",
        "--parallel",
        "--jinja",
        "--no-jinja",
        "--reasoning-format",
        "-cram",
        "--cache-ram",
    }
)
_SAMPLING_KEYS = ("top_k", "top_p", "min_p", "repeat_penalty", "repeat_last_n")
_CAP_KEYS = {"default", *USAGES}


class ConfigError(ValueError):
    """Configuration de campagne invalide (message qui nomme le champ fautif)."""


@dataclass(frozen=True)
class CampaignConfig:
    """Configuration résolue d'une campagne."""

    path: Path
    campaign: str
    set_id: str
    generation: dict[str, Any]
    generation_hash: str
    grading: dict[str, Any]
    gpu_check: GpuCheckSettings = GpuCheckSettings()
    # Version d'Ollama attendue (``ollama_version`` du YAML, facultative) : contrôlée par
    # ``precheck`` et ``generate`` au lancement, hors ``generation_hash`` (la version servie est
    # de toute façon figée dans le manifeste, qui bloque la reprise si elle change).
    ollama_version: str | None = None


class _UniqueKeyLoader(yaml.SafeLoader):
    """Chargeur YAML sûr qui refuse une clé en double au lieu de garder la dernière."""


def _construct_mapping(loader: _UniqueKeyLoader, node: yaml.MappingNode) -> dict[Any, Any]:
    loader.flatten_mapping(node)
    mapping: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=True)
        if key in mapping:
            raise ConfigError(
                f"Clé en double dans le YAML : {key!r} (ligne {key_node.start_mark.line + 1})"
            )
        mapping[key] = loader.construct_object(value_node, deep=True)
    return mapping


_UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_mapping)


def read_yaml(path: str | os.PathLike[str]) -> Any:
    """Lit un YAML (chargeur sûr, clés en double refusées) ; un YAML illisible lève
    ``ConfigError`` avec sa position seulement, jamais l'extrait du texte (fichiers privés)."""
    with open(path, encoding="utf-8") as handle:
        try:
            return yaml.load(handle, Loader=_UniqueKeyLoader)  # noqa: S506 (SafeLoader dérivé)
        except yaml.YAMLError as error:
            mark = getattr(error, "problem_mark", None)
            where = f" (ligne {mark.line + 1}, colonne {mark.column + 1})" if mark else ""
            raise ConfigError(f"YAML illisible : {path}{where}") from None


def _config_id(value: str, what: str) -> str:
    """``paths.check_id`` dont le refus devient une ``ConfigError``."""
    try:
        return check_id(value, what)
    except ValueError as exc:
        raise ConfigError(str(exc)) from None


def _require_mapping(value: Any, where: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ConfigError(f"{where} : un objet (mapping) est attendu")
    return value


def _reject_unknown(value: dict[str, Any], allowed: set[str], where: str) -> None:
    unknown = sorted(str(key) for key in value if key not in allowed)
    if unknown:
        raise ConfigError(f"{where} : clés inconnues {unknown} (permises : {sorted(allowed)})")


def _int(value: Any, where: str, minimum: int) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        raise ConfigError(f"{where} : entier ≥ {minimum} attendu, reçu {value!r}")
    return value


def _string(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value or "|" in value:
        raise ConfigError(f"{where} : chaîne non vide sans « | » attendue, reçu {value!r}")
    return value


def _resolve_request(raw: Any) -> dict[str, Any]:
    value = _require_mapping(raw, "generation.request")
    _reject_unknown(value, set(DEFAULT_GENERATION["request"]), "generation.request")
    request = {**DEFAULT_GENERATION["request"], **value}
    if request["temperature"] != 0 or isinstance(request["temperature"], bool):
        raise ConfigError("generation.request.temperature : seule la valeur 0 est permise (AD-9)")
    request["temperature"] = 0
    _int(request["seed_base"], "generation.request.seed_base", 0)
    _int(request["k"], "generation.request.k", 1)
    return request


def _resolve_caps(raw: Any, where: str = "generation.caps") -> dict[str, Any]:
    value = _require_mapping(raw, where)
    _reject_unknown(value, set(TRACKS), where)
    caps = copy.deepcopy(DEFAULT_GENERATION["caps"])
    for track, track_caps in value.items():
        track_where = f"{where}.{track}"
        track_caps = _require_mapping(track_caps, track_where)
        _reject_unknown(track_caps, _CAP_KEYS, track_where)
        caps[track] = {**caps[track], **track_caps}
    for track, track_caps in caps.items():
        for usage, cap in track_caps.items():
            _int(cap, f"{where}.{track}.{usage}", 1)
    return caps


def _partial_caps(raw: Any, where: str) -> dict[str, dict[str, int]]:
    """Plafonds candidats **partiels** (clés de ``generation.caps``, entiers ≥ 1), sans valeur
    par défaut : ils se fusionnent sur les plafonds résolus de la campagne au moment de la
    projection, si bien qu'un plafond non cité reste celui de la campagne."""
    value = _require_mapping(raw, where)
    if not value:
        raise ConfigError(f"{where} : au moins une piste attendue")
    _reject_unknown(value, set(TRACKS), where)
    caps: dict[str, dict[str, int]] = {}
    for track, track_caps in value.items():
        track_where = f"{where}.{track}"
        track_caps = _require_mapping(track_caps, track_where)
        if not track_caps:
            raise ConfigError(f"{track_where} : au moins un plafond attendu")
        _reject_unknown(track_caps, _CAP_KEYS, track_where)
        caps[track] = {
            usage: _int(cap, f"{track_where}.{usage}", 1) for usage, cap in track_caps.items()
        }
    return caps


def _resolve_tiers(raw: Any) -> list[int]:
    if not isinstance(raw, list) or not raw:
        raise ConfigError("generation.num_ctx_tiers : liste non vide attendue")
    tiers = [_int(tier, "generation.num_ctx_tiers[]", 1) for tier in raw]
    if any(a >= b for a, b in zip(tiers, tiers[1:], strict=False)):
        raise ConfigError("generation.num_ctx_tiers : valeurs strictement croissantes attendues")
    return tiers


def _resolve_selection(raw: Any) -> dict[str, Any] | None:
    if raw is None:
        return None
    value = _require_mapping(raw, "generation.selection")
    if len(value) != 1 or next(iter(value)) not in ("ids", "sample", "groups"):
        raise ConfigError(
            "generation.selection : null, {ids: [...]}, {sample: {...}} ou {groups: {...}} attendu"
        )
    if "groups" in value:
        return {"groups": _resolve_groups(value["groups"])}
    if "ids" in value:
        ids = value["ids"]
        if not isinstance(ids, list) or not ids or len(set(ids)) != len(ids):
            raise ConfigError("generation.selection.ids : liste non vide sans doublon attendue")
        return {"ids": [_string(item, "generation.selection.ids[]") for item in ids]}
    sample = _require_mapping(value["sample"], "generation.selection.sample")
    _reject_unknown(sample, {"per_usage", "seed"}, "generation.selection.sample")
    for key in ("per_usage", "seed"):
        if key not in sample:
            raise ConfigError(f"generation.selection.sample.{key} : obligatoire")
    return {
        "sample": {
            "per_usage": _int(sample["per_usage"], "generation.selection.sample.per_usage", 1),
            "seed": _int(sample["seed"], "generation.selection.sample.seed", 0),
        }
    }


def _resolve_groups(raw: Any) -> dict[str, Any]:
    """Mode ``groups`` : ``{seed, per_usage: {<usage>: {think_off, think_on}}}``, effectifs en
    groupes entiers, ``think_on ≤ think_off`` (``common/selection.group_ids``)."""
    where = "generation.selection.groups"
    groups = _require_mapping(raw, where)
    _reject_unknown(groups, {"per_usage", "seed"}, where)
    for key in ("per_usage", "seed"):
        if key not in groups:
            raise ConfigError(f"{where}.{key} : obligatoire")
    per_usage = _require_mapping(groups["per_usage"], f"{where}.per_usage")
    if not per_usage:
        raise ConfigError(f"{where}.per_usage : au moins un usage attendu")
    _reject_unknown(per_usage, set(USAGES), f"{where}.per_usage")
    resolved: dict[str, dict[str, int]] = {}
    for usage, counts in per_usage.items():
        usage_where = f"{where}.per_usage.{usage}"
        counts = _require_mapping(counts, usage_where)
        _reject_unknown(counts, set(TRACKS), usage_where)
        for track in TRACKS:
            if track not in counts:
                raise ConfigError(f"{usage_where}.{track} : obligatoire")
        think_off = _int(counts["think_off"], f"{usage_where}.think_off", 0)
        think_on = _int(counts["think_on"], f"{usage_where}.think_on", 0)
        if think_on > think_off:
            raise ConfigError(
                f"{usage_where} : think_on ({think_on}) au-delà de think_off ({think_off})"
            )
        resolved[usage] = {"think_off": think_off, "think_on": think_on}
    return {"seed": _int(groups["seed"], f"{where}.seed", 0), "per_usage": resolved}


def _resolve_model(raw: Any, index: int, backend: str = BACKEND_OLLAMA) -> dict[str, Any]:
    where = f"generation.models[{index}]"
    value = _require_mapping(raw, where)
    llamacpp = backend == BACKEND_LLAMACPP
    if not llamacpp:
        for key in _LLAMACPP_MODEL_KEYS:
            if key in value:
                raise ConfigError(
                    f"{where}.{key} : permis seulement avec generation.backend: llamacpp"
                )
    if not llamacpp and _REASONING_EFFORT_KEY in value:
        raise ConfigError(
            f"{where}.{_REASONING_EFFORT_KEY} : permis seulement avec generation.backend: llamacpp"
        )
    allowed = _MODEL_KEYS | set(_LLAMACPP_MODEL_KEYS) if llamacpp else _MODEL_KEYS
    if llamacpp:
        allowed |= {_REASONING_EFFORT_KEY}
    _reject_unknown(value, allowed, where)
    required = (*_MODEL_REQUIRED, *_LLAMACPP_MODEL_KEYS) if llamacpp else _MODEL_REQUIRED
    for key in required:
        if key not in value:
            raise ConfigError(f"{where}.{key} : obligatoire")
    tracks = value["tracks"]
    if (
        not isinstance(tracks, list)
        or not tracks
        or len(set(tracks)) != len(tracks)
        or any(track not in TRACKS for track in tracks)
    ):
        raise ConfigError(f"{where}.tracks : liste non vide de {list(TRACKS)} attendue")
    model: dict[str, Any] = {
        "tag": _string(value["tag"], f"{where}.tag"),
        "family": _string(value["family"], f"{where}.family"),
        "tracks": [track for track in TRACKS if track in tracks],
        "num_ctx_max": _int(value["num_ctx_max"], f"{where}.num_ctx_max", 1),
    }
    for track in TRACKS:
        # La valeur de think d'une piste lancée est explicite (null : pas de capacité thinking).
        if track in tracks and track not in value:
            raise ConfigError(f"{where}.{track} : obligatoire pour une piste lancée (null permis)")
        think = value.get(track)
        if llamacpp and think is not None and not isinstance(think, bool):
            # Sous llama.cpp, think devient chat_template_kwargs.enable_thinking (AD-19).
            raise ConfigError(f"{where}.{track} : booléen ou null attendu sous llama.cpp")
        if think is not None and not isinstance(think, (bool, str)):
            raise ConfigError(f"{where}.{track} : booléen, chaîne ou null attendu")
        model[track] = think
    if llamacpp:
        if not model["tag"].startswith(LLAMACPP_TAG_PREFIX):
            raise ConfigError(
                f"{where}.tag : « {LLAMACPP_TAG_PREFIX}<nom>:<quantification> » attendu sous "
                f"llama.cpp, reçu {model['tag']!r}"
            )
        model["gguf"] = _absolute_path(value["gguf"], f"{where}.gguf")
        model["gguf_sha256"] = _sha256(value["gguf_sha256"], f"{where}.gguf_sha256")
        if _REASONING_EFFORT_KEY in value:
            effort = _string(value[_REASONING_EFFORT_KEY], f"{where}.{_REASONING_EFFORT_KEY}")
            if model["tracks"] != ["think_on"] or model["think_on"] is not True:
                raise ConfigError(
                    f"{where}.{_REASONING_EFFORT_KEY} ({model['tag']}) : exige tracks: [think_on] "
                    "et think_on: true"
                )
            if effort.strip().lower() in _REASONING_EFFORT_OFF:
                raise ConfigError(
                    f"{where}.{_REASONING_EFFORT_KEY} ({model['tag']}) : {effort!r} coupe le "
                    "raisonnement, contraire à la piste think_on"
                )
            model[_REASONING_EFFORT_KEY] = effort
    return model


def _absolute_path(value: Any, where: str) -> str:
    """Chemin absolu (Windows ou POSIX, lu tel quel : la machine de la campagne le résout)."""
    if (
        not isinstance(value, str)
        or not value.strip()
        or not (PureWindowsPath(value).is_absolute() or PurePosixPath(value).is_absolute())
    ):
        raise ConfigError(f"{where} : chemin absolu attendu, reçu {value!r}")
    return value


def _sha256(value: Any, where: str) -> str:
    if not isinstance(value, str) or len(value) != 64 or not set(value) <= _HEX:
        raise ConfigError(f"{where} : 64 chiffres hexadécimaux en minuscules attendus")
    return value


def _number(value: Any, where: str, minimum: float, maximum: float | None = None) -> float:
    """Nombre fini dans ``[minimum, maximum]``, rendu en flottant (``1`` et ``1.0`` donnent la
    même empreinte)."""
    if (
        not isinstance(value, (int, float))
        or isinstance(value, bool)
        or not math.isfinite(value)
        or value < minimum
        or (maximum is not None and value > maximum)
    ):
        bound = f"dans [{minimum:g}, {maximum:g}]" if maximum is not None else f"≥ {minimum:g}"
        raise ConfigError(f"{where} : nombre {bound} attendu, reçu {value!r}")
    return float(value)


def _resolve_sampling(raw: Any) -> dict[str, Any]:
    """Échantillonnage explicite de llama-server (AD-19) : toutes les clés sont obligatoires,
    llama-server et Ollama n'ont pas les mêmes défauts."""
    where = "generation.llamacpp.sampling"
    value = _require_mapping(raw, where)
    _reject_unknown(value, set(_SAMPLING_KEYS), where)
    for key in _SAMPLING_KEYS:
        if key not in value:
            raise ConfigError(f"{where}.{key} : obligatoire")
    return {
        "top_k": _int(value["top_k"], f"{where}.top_k", 0),
        "top_p": _number(value["top_p"], f"{where}.top_p", 0.0, 1.0),
        "min_p": _number(value["min_p"], f"{where}.min_p", 0.0, 1.0),
        "repeat_penalty": _number(value["repeat_penalty"], f"{where}.repeat_penalty", 0.0),
        "repeat_last_n": _int(value["repeat_last_n"], f"{where}.repeat_last_n", -1),
    }


def _resolve_llamacpp(raw: Any) -> dict[str, Any]:
    """``generation.llamacpp`` (AD-19) : binaire, fork et build attendus (version
    ``<fork>-<build>``), couches sur le GPU, arguments en plus, attente et échantillonnage."""
    where = "generation.llamacpp"
    value = _require_mapping(raw, where)
    _reject_unknown(value, _LLAMACPP_KEYS, where)
    for key in _LLAMACPP_REQUIRED:
        if key not in value:
            raise ConfigError(f"{where}.{key} : obligatoire")
    extra_args = value.get("extra_args", [])
    if not isinstance(extra_args, list) or not all(
        isinstance(arg, str) and arg for arg in extra_args
    ):
        raise ConfigError(f"{where}.extra_args : liste de chaînes non vides attendue")
    for arg in extra_args:
        option = arg.split("=", 1)[0]
        if option in _LLAMACPP_RESERVED_ARGS:
            # Hôte local, port, modèle et contexte sont fixés par le client (AD-19, REVIEW.md) ;
            # les options de téléchargement feraient sortir le banc de la machine.
            raise ConfigError(
                f"{where}.extra_args : option {option} réservée au banc (hôte local, port, "
                "modèle, contexte, couches GPU et téléchargements sont fixés par le client)"
            )
    return {
        "binary": _absolute_path(value["binary"], f"{where}.binary"),
        "fork": _config_id(_string(value["fork"], f"{where}.fork"), f"{where}.fork"),
        "build": _config_id(_string(value["build"], f"{where}.build"), f"{where}.build"),
        "ngl": _int(value["ngl"], f"{where}.ngl", 0),
        "extra_args": list(extra_args),
        "wait_s": _int(value.get("wait_s", DEFAULT_LLAMACPP_WAIT_S), f"{where}.wait_s", 1),
        "sampling": _resolve_sampling(value["sampling"]),
    }


def llamacpp_version(generation: Mapping[str, Any]) -> str | None:
    """Version attendue de llama-server (``<fork>-<build>``), ``None`` sous Ollama."""
    llamacpp = generation.get("llamacpp")
    if generation.get("backend") != BACKEND_LLAMACPP or not isinstance(llamacpp, Mapping):
        return None
    return f"{llamacpp['fork']}-{llamacpp['build']}"


def _positive_number(value: Any, where: str) -> float:
    """Nombre fini strictement positif (entier ou flottant, jamais booléen), rendu en flottant :
    ``50`` et ``50.0`` donnent la même empreinte."""
    if (
        not isinstance(value, (int, float))
        or isinstance(value, bool)
        or not math.isfinite(value)
        or value <= 0
    ):
        raise ConfigError(f"{where} : nombre > 0 attendu, reçu {value!r}")
    return float(value)


def _bounded(value: dict[str, Any], key: str, minimum: int) -> int:
    """Entier de la section ``generation``, valeur par défaut lue dans ``DEFAULT_GENERATION``."""
    return _int(value.get(key, DEFAULT_GENERATION[key]), f"generation.{key}", minimum)


def resolve_generation(raw: Any) -> dict[str, Any]:
    """Section ``generation`` avec les valeurs par défaut d'AD-8 appliquées et vérifiées."""
    value = _require_mapping(raw, "generation")
    _reject_unknown(value, _GENERATION_KEYS, "generation")
    backend = value.get("backend", BACKEND_OLLAMA)
    if backend not in BACKENDS:
        raise ConfigError(f"generation.backend : une valeur de {list(BACKENDS)} attendue")
    if backend == BACKEND_LLAMACPP and "llamacpp" not in value:
        raise ConfigError("generation.llamacpp : obligatoire avec generation.backend: llamacpp")
    if backend != BACKEND_LLAMACPP and "llamacpp" in value:
        raise ConfigError(
            "generation.llamacpp : permis seulement avec generation.backend: llamacpp"
        )
    if "models" not in value:
        raise ConfigError("generation.models : obligatoire")
    models = value["models"]
    if not isinstance(models, list) or not models:
        raise ConfigError("generation.models : liste non vide attendue")
    resolved_models = [_resolve_model(model, index, backend) for index, model in enumerate(models)]
    tags = [model["tag"] for model in resolved_models]
    if len(set(tags)) != len(tags):
        raise ConfigError("generation.models : étiquette de modèle en double")
    resolved: dict[str, Any] = {
        "request": _resolve_request(value.get("request", {})),
        "caps": _resolve_caps(value.get("caps", {})),
        "num_ctx_tiers": _resolve_tiers(
            value.get("num_ctx_tiers", DEFAULT_GENERATION["num_ctx_tiers"])
        ),
        "max_attempts": _bounded(value, "max_attempts", 1),
        "max_consecutive_errors": _bounded(value, "max_consecutive_errors", 1),
        "ollama_wait_s": _bounded(value, "ollama_wait_s", 0),
        "max_tool_calls_per_turn": _bounded(value, "max_tool_calls_per_turn", 1),
        "min_prefill_tok_s": _positive_number(
            value.get("min_prefill_tok_s", DEFAULT_GENERATION["min_prefill_tok_s"]),
            "generation.min_prefill_tok_s",
        ),
        "selection": _resolve_selection(value.get("selection")),
        "models": resolved_models,
    }
    if backend == BACKEND_LLAMACPP:
        # Émises seulement sous llama.cpp, jamais à leur valeur par défaut (AD-19).
        resolved["backend"] = backend
        resolved["llamacpp"] = _resolve_llamacpp(value["llamacpp"])
    return resolved


def _resolve_grading(raw: Any) -> dict[str, Any]:
    if raw is None:
        return {"judge": None}
    value = _require_mapping(raw, "grading")
    _reject_unknown(value, {"judge"}, "grading")
    judge = value.get("judge")
    if judge is not None:
        _config_id(_string(judge, "grading.judge"), "grading.judge")
    return {"judge": judge}


def _allowed_processes(raw: Any) -> tuple[str, ...]:
    if not isinstance(raw, list) or not all(isinstance(item, str) and item.strip() for item in raw):
        raise ConfigError(
            "gpu_check.allowed_processes : liste de noms d'exécutables non vides attendue"
        )
    return tuple(item.strip() for item in raw)


def _resolve_gpu_check(raw: Any) -> GpuCheckSettings:
    """``gpu_check: {enabled: true, max_idle_used_mib: 1024, release_wait_s: 30,
    allowed_processes: [Overwolf.exe]}`` (noms de fichier d'exécutables tolérés, vide par défaut) : hors
    ``generation`` donc hors ``generation_hash`` (c'est un contrôle d'exploitation, pas un
    réglage de mesure)."""
    if raw is None:
        return GpuCheckSettings()
    value = _require_mapping(raw, "gpu_check")
    _reject_unknown(
        value,
        {"enabled", "max_idle_used_mib", "release_wait_s", "allowed_processes"},
        "gpu_check",
    )
    enabled = value.get("enabled", True)
    if not isinstance(enabled, bool):
        raise ConfigError("gpu_check.enabled : booléen attendu")
    return GpuCheckSettings(
        enabled=enabled,
        max_idle_used_mib=_int(
            value.get("max_idle_used_mib", DEFAULT_MAX_IDLE_USED_MIB),
            "gpu_check.max_idle_used_mib",
            0,
        ),
        release_wait_s=_int(
            value.get("release_wait_s", DEFAULT_RELEASE_WAIT_S), "gpu_check.release_wait_s", 0
        ),
        allowed_processes=_allowed_processes(value.get("allowed_processes", [])),
    )


def load_campaign(path: str | os.PathLike[str]) -> CampaignConfig:
    """Lit et résout le YAML de campagne ``path`` (identifiant = nom du fichier sans suffixe)."""
    path = Path(path)
    raw = _require_mapping(read_yaml(path), str(path))
    _reject_unknown(raw, {"set", "generation", "grading", "gpu_check", "ollama_version"}, str(path))
    if "set" not in raw:
        raise ConfigError(f"{path} : clé « set » obligatoire")
    if "generation" not in raw:
        raise ConfigError(f"{path} : section « generation » obligatoire")
    campaign = _config_id(path.stem, "campagne")  # ni « | » ni séparateur (clés AD-4)
    generation = resolve_generation(raw["generation"])
    return CampaignConfig(
        path=path,
        campaign=campaign,
        set_id=_config_id(_string(raw["set"], "set"), "set"),
        generation=generation,
        generation_hash=sha256_hex(generation),
        grading=_resolve_grading(raw.get("grading")),
        gpu_check=_resolve_gpu_check(raw.get("gpu_check")),
        ollama_version=_optional_string(raw.get("ollama_version"), f"{path} : ollama_version"),
    )


# --- Pilote : slm_quality_bench/pilot.yaml (CAP-8) -------------------------------------

_PILOT_KEYS = {
    "old_bench",
    "catalog",
    "budget_hours",
    "ceiling",
    "floor",
    "reduction",
    "full_models",
}
_REDUCTION_KEYS = {"caps", "think_on_n"}


@dataclass(frozen=True)
class PilotSettings:
    """Réglage versionné de la commande ``pilot`` : références hors ligne (noms tels
    qu'écrits, chemins résolus par ``_origin_path``), budget, seuils de plafond et de plancher,
    plafonds candidats **partiels** (fusionnés sur ceux de la campagne à la projection) et
    modèles de la campagne complète."""

    path: Path
    old_bench: str
    old_bench_path: Path
    catalog: str
    catalog_path: Path
    budget_hours: float
    ceiling: float
    floor: float
    reduction_caps: tuple[dict[str, Any], ...]
    think_on_n: int
    full_models: tuple[str, ...]


def _origin_path(value: Any, where: str, env: str) -> tuple[str, Path]:
    """Fichier de Frugal AI Workbench : ``$<env>`` s'il est défini (chemin explicite), sinon le chemin
    écrit s'il est absolu, sinon ``$QUALITY_BENCH_DATA/frugal-ai-workbench/<chemin>``."""
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{where} : chemin non vide attendu, reçu {value!r}")
    explicit = os.environ.get(env, "").strip()
    if explicit:
        return value, Path(explicit)
    path = Path(value)
    return value, path if path.is_absolute() else origin_dir() / path


def _fraction(value: Any, where: str) -> float:
    if (
        not isinstance(value, (int, float))
        or isinstance(value, bool)
        or not math.isfinite(value)
        or not 0 <= value <= 1
    ):
        raise ConfigError(f"{where} : nombre entre 0 et 1 attendu, reçu {value!r}")
    return float(value)


def load_pilot_settings(path: str | os.PathLike[str]) -> PilotSettings:
    """Lit ``slm_quality_bench/pilot.yaml`` : clés fermées, valeurs vérifiées ;
    ``ConfigError`` qui nomme le champ fautif (fichier absent compris)."""
    path = Path(path)
    if not path.exists():
        raise ConfigError(f"réglage du pilote absent : {path}")
    raw = _require_mapping(read_yaml(path), str(path))
    _reject_unknown(raw, _PILOT_KEYS, str(path))
    for key in sorted(_PILOT_KEYS):
        if key not in raw:
            raise ConfigError(f"{path} : clé « {key} » obligatoire")
    old_bench, old_bench_path = _origin_path(raw["old_bench"], "old_bench", OLD_BENCH_ENV)
    catalog, catalog_path = _origin_path(raw["catalog"], "catalog", CATALOG_ENV)
    ceiling = _fraction(raw["ceiling"], "ceiling")
    floor = _fraction(raw["floor"], "floor")
    if floor >= ceiling:
        raise ConfigError(f"floor ({floor}) : inférieur à ceiling ({ceiling}) attendu")
    reduction = _require_mapping(raw["reduction"], "reduction")
    _reject_unknown(reduction, _REDUCTION_KEYS, "reduction")
    for key in sorted(_REDUCTION_KEYS):
        if key not in reduction:
            raise ConfigError(f"reduction.{key} : obligatoire")
    candidates = reduction["caps"]
    if not isinstance(candidates, list) or not candidates:
        raise ConfigError("reduction.caps : liste non vide de plafonds candidats attendue")
    caps = tuple(
        _partial_caps(candidate, f"reduction.caps[{index}]")
        for index, candidate in enumerate(candidates)
    )
    models = raw["full_models"]
    if not isinstance(models, list) or not models:
        raise ConfigError("full_models : liste non vide de tags attendue")
    tags = tuple(_string(tag, "full_models[]") for tag in models)
    if len(set(tags)) != len(tags):
        raise ConfigError("full_models : tag en double")
    return PilotSettings(
        path=path,
        old_bench=old_bench,
        old_bench_path=old_bench_path,
        catalog=catalog,
        catalog_path=catalog_path,
        budget_hours=_positive_number(raw["budget_hours"], "budget_hours"),
        ceiling=ceiling,
        floor=floor,
        reduction_caps=caps,
        think_on_n=_int(reduction["think_on_n"], "reduction.think_on_n", 1),
        full_models=tags,
    )


# --- Jeu de questions : slm_quality_bench/sets/<set>.yaml ------------------------------

_SET_KEYS = {"set", "seed", "sources", "think_on"}
# Clés facultatives du YAML de jeu. ``multi_turn_history`` (AD-5, 2026-10-17) : le palier
# ``num_ctx`` des conversations multi-tours compte l'historique des tours ; absent ou faux, il
# ne compte que le prompt (règle de set-v1, qui reste ainsi reconstructible à l'identique).
# ``caps`` (2026-10-18) : plafonds de réponse pour lesquels les paliers ``num_ctx`` du jeu sont
# dimensionnés (même forme que ``generation.caps``, fusionnés sur les valeurs par défaut) ; ils
# doivent couvrir les plafonds des campagnes qui utilisent le jeu (``build_plan`` le vérifie).
# Absent, ce sont les plafonds par défaut (set-v1 et set-v2 restent reconstructibles).
_SET_OPTIONAL_KEYS = {"multi_turn_history", "caps"}
_SET_SOURCE_KEYS = {
    "source",
    "count",
    "per_group",
    "generator_seed",
    "generator_params",
    "exclude",
    "file",
}
# Nom d'un fichier de questions maison versionné (``questions/writing/``) : pas de chemin.
_HOUSE_FILE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\.yaml")


class SourceInfo(Protocol):
    """Ce que ``load_set`` lit d'une source du catalogue (``questions/schema.SourceSpec``)."""

    @property
    def usage(self) -> str: ...

    @property
    def generated(self) -> bool: ...


@dataclass(frozen=True)
class SetSource:
    """Une source du jeu : effectif exact, plafond par groupe, graine, réglages et
    identifiants de questions exclues du tirage (``exclude``). ``file`` : fichier de questions
    maison versionné à lire à la place de ``<source>.yaml`` (un jeu garde ainsi les questions
    qu'il a figées quand une version suivante les modifie)."""

    source: str
    usage: str
    count: int
    per_group: int | None
    generator_seed: int | None
    generator_params: dict[str, Any]
    exclude: tuple[str, ...] = ()
    file: str | None = None


@dataclass(frozen=True)
class SetConfig:
    """Configuration résolue d'un jeu : sources dans l'ordre du YAML, effectifs par usage."""

    path: Path
    set_id: str
    seed: int
    sources: tuple[SetSource, ...]
    think_off: dict[str, int]
    think_on: dict[str, int]
    multi_turn_history: bool = False
    caps: dict[str, dict[str, int]] | None = None  # None : plafonds par défaut


def _set_source(
    raw: Any,
    index: int,
    sources: Mapping[str, SourceInfo],
    refused: Mapping[str, str],
) -> SetSource:
    where = f"sources[{index}]"
    value = _require_mapping(raw, where)
    _reject_unknown(value, _SET_SOURCE_KEYS, where)
    for key in ("source", "count"):
        if key not in value:
            raise ConfigError(f"{where}.{key} : obligatoire")
    slug = value["source"]
    if not isinstance(slug, str):
        raise ConfigError(f"{where}.source : chaîne attendue, reçu {slug!r}")
    if slug in refused:
        raise ConfigError(f"{where}.source : source refusée « {slug} » ({refused[slug]})")
    if slug not in sources:
        raise ConfigError(f"{where}.source : source inconnue {slug!r}")
    info = sources[slug]
    per_group = value.get("per_group")
    if per_group is not None:
        per_group = _int(per_group, f"{where}.per_group", 1)
    if info.generated:
        if "generator_seed" not in value:
            raise ConfigError(f"{where}.generator_seed : obligatoire pour la source générée {slug}")
        generator_seed = _int(value["generator_seed"], f"{where}.generator_seed", 0)
        params = value.get("generator_params")
        params = {} if params is None else params
        generator_params = dict(_require_mapping(params, f"{where}.generator_params"))
    else:
        for key in ("generator_seed", "generator_params"):
            if key in value:
                raise ConfigError(f"{where}.{key} : interdit pour la source non générée {slug}")
        generator_seed, generator_params = None, {}
    house_file = value.get("file")
    if house_file is not None and (
        not isinstance(house_file, str) or not _HOUSE_FILE_RE.fullmatch(house_file)
    ):
        raise ConfigError(f"{where}.file : nom de fichier .yaml sans chemin attendu")
    return SetSource(
        source=slug,
        usage=info.usage,
        count=_int(value["count"], f"{where}.count", 1),
        per_group=per_group,
        generator_seed=generator_seed,
        generator_params=generator_params,
        exclude=_exclude(value.get("exclude", []), f"{where}.exclude"),
        file=house_file,
    )


def _exclude(value: Any, where: str) -> tuple[str, ...]:
    """Identifiants de questions exclues : liste de chaînes non vides, sans doublon."""
    if not isinstance(value, list):
        raise ConfigError(f"{where} : liste d'identifiants de questions attendue, reçu {value!r}")
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise ConfigError(f"{where} : identifiant non vide attendu, reçu {item!r}")
    duplicates = sorted({item for item in value if value.count(item) > 1})
    if duplicates:
        raise ConfigError(f"{where} : identifiants en double {duplicates}")
    return tuple(value)


def load_set(
    path: str | os.PathLike[str],
    sources: Mapping[str, SourceInfo],
    refused: Mapping[str, str],
) -> SetConfig:
    """Lit et vérifie le YAML de jeu ``path`` ; ``ConfigError`` qui nomme le champ fautif.

    ``sources`` : catalogue fermé des sources (``questions/schema.SOURCES``) ; ``refused`` :
    sources refusées (``REFUSED_SOURCES``).
    """
    path = Path(path)
    raw = _require_mapping(read_yaml(path), str(path))
    _reject_unknown(raw, _SET_KEYS | _SET_OPTIONAL_KEYS, str(path))
    for key in sorted(_SET_KEYS):
        if key not in raw:
            raise ConfigError(f"{path} : clé « {key} » obligatoire")
    set_id = _config_id(_string(raw["set"], "set"), "set")
    if set_id != path.stem:
        raise ConfigError(f"set : {set_id!r} différent du nom du fichier {path.stem!r}")
    seed = _int(raw["seed"], "seed", 0)
    if not isinstance(raw["sources"], list) or not raw["sources"]:
        raise ConfigError("sources : liste non vide attendue")
    resolved = tuple(
        _set_source(item, index, sources, refused) for index, item in enumerate(raw["sources"])
    )
    slugs = [item.source for item in resolved]
    if len(set(slugs)) != len(slugs):
        raise ConfigError("sources : source en double")
    think_off = {
        usage: sum(item.count for item in resolved if item.usage == usage)
        for usage in USAGES
        if any(item.usage == usage for item in resolved)
    }
    raw_think_on = _require_mapping(raw["think_on"], "think_on")
    _reject_unknown(raw_think_on, set(USAGES), "think_on")
    think_on = {}
    for usage in think_off:
        count = _int(raw_think_on.get(usage, 0), f"think_on.{usage}", 0)
        if count > think_off[usage]:
            raise ConfigError(
                f"think_on.{usage} : {count} au-delà de l'effectif think_off {think_off[usage]}"
            )
        think_on[usage] = count
    for usage in raw_think_on:
        if usage not in think_off and _int(raw_think_on[usage], f"think_on.{usage}", 0) != 0:
            raise ConfigError(f"think_on.{usage} : aucun effectif think_off pour cet usage")
    multi_turn_history = raw.get("multi_turn_history", False)
    if not isinstance(multi_turn_history, bool):
        raise ConfigError("multi_turn_history : booléen attendu")
    caps = _resolve_caps(raw["caps"], "caps") if "caps" in raw else None
    return SetConfig(path, set_id, seed, resolved, think_off, think_on, multi_turn_history, caps)


# --- Juges : slm_quality_bench/judges.yaml (AD-8, AD-16) -------------------------------

JUDGE_KINDS = ("systemone", "anthropic_batch", "openai_chat")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
# Réglage de réflexion envoyé tel quel : Haiku 5.5 n'admet que adaptive ou disabled (pas de
# budget de tokens) ; MiMo (extra_body.thinking) admet enabled ou disabled.
THINKING_TYPES = {
    "anthropic_batch": ("adaptive", "disabled"),
    "openai_chat": ("enabled", "disabled"),
}
# Clés d'exploitation : elles ne changent aucun verdict et n'entrent ni dans ``settings`` ni
# dans ``config_hash`` (les modifier ne bloque pas une reprise). ``prices`` est informatif.
JUDGE_OPERATIONAL_KEYS = (
    "api_key_env",
    "batch_size",
    "chars_per_token",
    "ollama_url",
    "poll_s",
    "retry_wait_s",
    "timeout_s",
    "unload_after",
    "binary",
    "gguf",
    "wait_s",
)
JUDGE_SERVERS = ("ollama", "llamacpp")
JUDGE_APIS = ("typesafe", "gemini")  # dialecte d'un juge systemone (AD-16)
JUDGE_LLAMACPP_KEYS = ("binary", "build", "gguf", "ngl", "ctx", "wait_s")
JUDGE_LLAMACPP_DEFAULT_CTX = 8192
OLLAMA_DEFAULT_URL = "http://127.0.0.1:11434"
_JUDGE_COMMON_DEFAULTS: dict[str, Any] = {
    "max_attempts": 3,
    "retry_wait_s": 10,
    "timeout_s": 300,
    "server_version": None,
    "weights_sha256": None,
}
_JUDGE_KIND_DEFAULTS: dict[str, dict[str, Any]] = {
    "systemone": {
        "ollama_url": OLLAMA_DEFAULT_URL,
        "unload_after": True,
        "api_key_env": None,
        "prices": None,
        "chars_per_token": 3.0,
        "server": "ollama",
        "api": "typesafe",
        # Clés propres à ``server: llamacpp`` (refusées avec ollama) ; ``ctx`` vaut 8192 si absent.
        "binary": None,
        "build": None,
        "gguf": None,
        "ngl": None,
        "ctx": None,
        "wait_s": None,
    },
    "anthropic_batch": {
        "api_key_env": "ANTHROPIC_API_KEY",
        "thinking": None,
        "batch_size": 1000,
        "poll_s": 60,
        "chars_per_token": 2.5,
        "rationale": False,  # story H : sortie {verdict, rationale}, lignes qb.judgment/2
    },
    "openai_chat": {"thinking": None, "chars_per_token": 3.0},
}
_JUDGE_KIND_REQUIRED: dict[str, tuple[str, ...]] = {
    "systemone": ("local",),
    "anthropic_batch": ("max_tokens", "effort", "prices"),
    "openai_chat": ("api_key_env", "max_tokens", "prices"),
}
_PRICE_KEYS = {
    "input_per_mtok",
    "output_per_mtok",
    "batch_discount",
    "long_context",
    "source",
    "checked",
}
_LONG_CONTEXT_KEYS = {"threshold_tokens", "input_per_mtok", "output_per_mtok"}
_HEX = set("0123456789abcdef")


@dataclass(frozen=True)
class JudgeConfig:
    """Juge résolu : valeurs par défaut appliquées, empreinte de sa partie bloquante.

    ``settings`` = réglages qui peuvent changer un verdict (consignés dans ``blocking.judge``) ;
    ``options`` = entrée résolue complète (exploitation et prix compris) ; ``prices`` est
    informatif (``informative.prices``) et n'entre pas dans ``config_hash``.
    """

    id: str
    kind: str
    endpoint: str | None
    model: str
    settings: dict[str, Any]
    options: dict[str, Any]
    prices: dict[str, Any] | None
    weights_sha256: str | None
    server_version: str | None
    config_hash: str

    @property
    def local(self) -> bool:
        return bool(self.options.get("local"))

    @property
    def server(self) -> str:
        """Serveur du juge local : ``ollama`` (défaut) ou ``llamacpp`` (lancé par le banc)."""
        return str(self.options.get("server", "ollama"))

    @property
    def api(self) -> str:
        """Dialecte d'un juge ``systemone`` : ``typesafe`` (défaut) ou ``gemini``."""
        return str(self.options.get("api", "typesafe"))

    @property
    def rationale(self) -> bool:
        """Juge à justification (``anthropic_batch`` avec ``rationale: true``) : lignes ``/2``."""
        return bool(self.settings.get("rationale", False))

    @property
    def cloud(self) -> bool:
        """Les requêtes quittent la machine (juge non local) : questions privées refusées."""
        return not self.local


def _non_negative_number(value: Any, where: str) -> float:
    if (
        not isinstance(value, (int, float))
        or isinstance(value, bool)
        or not math.isfinite(value)
        or value < 0
    ):
        raise ConfigError(f"{where} : nombre ≥ 0 attendu, reçu {value!r}")
    return float(value)


def _date(value: Any, where: str) -> str:
    # PyYAML lit une date nue (2026-10-12) en datetime.date : on rend la chaîne ISO.
    text = value.isoformat() if hasattr(value, "isoformat") else value
    try:
        valid = isinstance(text, str) and len(text) == 10 and bool(date.fromisoformat(text))
    except ValueError:
        valid = False
    if not valid:
        raise ConfigError(f"{where} : date AAAA-MM-JJ attendue, reçu {value!r}")
    return text


def _resolve_prices(raw: Any, where: str) -> dict[str, Any]:
    value = _require_mapping(raw, where)
    _reject_unknown(value, _PRICE_KEYS, where)
    for key in ("input_per_mtok", "output_per_mtok", "source", "checked"):
        if key not in value:
            raise ConfigError(f"{where}.{key} : obligatoire")
    prices: dict[str, Any] = {
        "input_per_mtok": _non_negative_number(value["input_per_mtok"], f"{where}.input_per_mtok"),
        "output_per_mtok": _non_negative_number(
            value["output_per_mtok"], f"{where}.output_per_mtok"
        ),
        "batch_discount": _non_negative_number(
            value.get("batch_discount", 0), f"{where}.batch_discount"
        ),
        "long_context": None,
        "source": _string(value["source"], f"{where}.source"),
        "checked": _date(value["checked"], f"{where}.checked"),
    }
    if prices["batch_discount"] >= 1:
        raise ConfigError(f"{where}.batch_discount : fraction < 1 attendue (0,5 = −50 %)")
    long_context = value.get("long_context")
    if long_context is not None:
        lc_where = f"{where}.long_context"
        lc = _require_mapping(long_context, lc_where)
        _reject_unknown(lc, _LONG_CONTEXT_KEYS, lc_where)
        for key in sorted(_LONG_CONTEXT_KEYS):
            if key not in lc:
                raise ConfigError(f"{lc_where}.{key} : obligatoire")
        prices["long_context"] = {
            "threshold_tokens": _int(lc["threshold_tokens"], f"{lc_where}.threshold_tokens", 1),
            "input_per_mtok": _non_negative_number(
                lc["input_per_mtok"], f"{lc_where}.input_per_mtok"
            ),
            "output_per_mtok": _non_negative_number(
                lc["output_per_mtok"], f"{lc_where}.output_per_mtok"
            ),
        }
    return prices


def _resolve_thinking(raw: Any, where: str, allowed: tuple[str, ...]) -> dict[str, Any] | None:
    if raw is None:
        return None
    value = _require_mapping(raw, where)
    _reject_unknown(value, {"type"}, where)
    if value.get("type") not in allowed:
        raise ConfigError(f"{where}.type : une valeur de {list(allowed)} attendue")
    return {"type": value["type"]}


def _optional_string(value: Any, where: str) -> str | None:
    return None if value is None else _string(value, where)


def _resolve_llamacpp_judge(
    resolved: dict[str, Any], given: Mapping[str, Any], where: str
) -> dict[str, Any]:
    """Clés de ``server`` d'un juge ``systemone`` ; rend les réglages qui entrent dans
    ``config_hash`` (vide pour Ollama : le hachage des juges Ollama ne change pas)."""
    if resolved["server"] == "ollama":
        for key in JUDGE_LLAMACPP_KEYS:
            if key in given:
                raise ConfigError(f"{where}.{key} : réservé à server: llamacpp")
        for key in JUDGE_LLAMACPP_KEYS:
            resolved.pop(key, None)
        return {}
    if not resolved["local"]:
        raise ConfigError(f"{where}.server : llamacpp exige local: true")
    for key in ("ollama_url", "unload_after", "endpoint"):
        if given.get(key) is not None:
            raise ConfigError(f"{where}.{key} : interdit avec server: llamacpp")
    del resolved["ollama_url"], resolved["unload_after"]
    if resolved["weights_sha256"] is None:
        raise ConfigError(f"{where}.weights_sha256 : obligatoire avec server: llamacpp")
    for key in ("binary", "build", "gguf"):
        if given.get(key) is None:
            raise ConfigError(f"{where}.{key} : obligatoire avec server: llamacpp")
        resolved[key] = _string(resolved[key], f"{where}.{key}")
    for key in ("binary", "gguf"):
        if not Path(resolved[key]).is_absolute():
            raise ConfigError(f"{where}.{key} : chemin absolu attendu")
    if given.get("ngl") is None:
        raise ConfigError(f"{where}.ngl : obligatoire avec server: llamacpp")
    resolved["ngl"] = _int(resolved["ngl"], f"{where}.ngl", 0)
    resolved["ctx"] = _int(
        JUDGE_LLAMACPP_DEFAULT_CTX if resolved["ctx"] is None else resolved["ctx"],
        f"{where}.ctx",
        1,
    )
    resolved["wait_s"] = (
        600.0
        if resolved["wait_s"] is None
        else _positive_number(resolved["wait_s"], f"{where}.wait_s")
    )
    return {
        "server": "llamacpp",
        "build": resolved["build"],
        "ngl": resolved["ngl"],
        "ctx": resolved["ctx"],
    }


def _resolve_judge(judge_id: str, raw: Any) -> JudgeConfig:
    where = f"judges.{judge_id}"
    _config_id(judge_id, "juge")
    value = _require_mapping(raw, where)
    kind = value.get("kind")
    if kind not in JUDGE_KINDS:
        raise ConfigError(f"{where}.kind : une valeur de {list(JUDGE_KINDS)} attendue")
    defaults = {**_JUDGE_COMMON_DEFAULTS, **_JUDGE_KIND_DEFAULTS[kind]}
    required = ("kind", "endpoint", "model", *_JUDGE_KIND_REQUIRED[kind])
    _reject_unknown(value, {*required, *defaults}, where)
    if kind == "systemone" and value.get("server", "ollama") not in JUDGE_SERVERS:
        raise ConfigError(f"{where}.server : une valeur de {list(JUDGE_SERVERS)} attendue")
    if kind == "systemone" and value.get("api", "typesafe") not in JUDGE_APIS:
        raise ConfigError(f"{where}.api : une valeur de {list(JUDGE_APIS)} attendue")
    llamacpp = kind == "systemone" and value.get("server") == "llamacpp"
    for key in required:
        if key == "endpoint" and llamacpp:
            continue  # le banc choisit le port : endpoint absent (ou nul) avec llamacpp
        if key not in value:
            raise ConfigError(f"{where}.{key} : obligatoire (null permis pour endpoint)")
    resolved: dict[str, Any] = {**defaults, **value}
    resolved.setdefault("endpoint", None)
    resolved["model"] = _string(resolved["model"], f"{where}.model")
    resolved["endpoint"] = _optional_string(resolved["endpoint"], f"{where}.endpoint")
    resolved["server_version"] = _optional_string(
        resolved["server_version"], f"{where}.server_version"
    )
    weights = resolved["weights_sha256"]
    if weights is not None and (
        not isinstance(weights, str) or len(weights) != 64 or not set(weights) <= _HEX
    ):
        raise ConfigError(f"{where}.weights_sha256 : sha256 hexadécimal minuscule ou null")
    resolved["max_attempts"] = _int(resolved["max_attempts"], f"{where}.max_attempts", 1)
    resolved["retry_wait_s"] = _non_negative_number(
        resolved["retry_wait_s"], f"{where}.retry_wait_s"
    )
    resolved["timeout_s"] = _positive_number(resolved["timeout_s"], f"{where}.timeout_s")
    resolved["chars_per_token"] = _positive_number(
        resolved["chars_per_token"], f"{where}.chars_per_token"
    )
    resolved["api_key_env"] = _optional_string(resolved["api_key_env"], f"{where}.api_key_env")
    if resolved["prices"] is not None:
        resolved["prices"] = _resolve_prices(resolved["prices"], f"{where}.prices")

    if kind == "systemone":
        for key in ("local", "unload_after"):
            if not isinstance(resolved[key], bool):
                raise ConfigError(f"{where}.{key} : booléen attendu")
        if resolved["server"] not in JUDGE_SERVERS:
            raise ConfigError(f"{where}.server : une valeur de {list(JUDGE_SERVERS)} attendue")
        resolved["ollama_url"] = _string(resolved["ollama_url"], f"{where}.ollama_url")
        server_settings = _resolve_llamacpp_judge(resolved, value, where)
        if not resolved["local"]:
            if resolved["api_key_env"] is None:
                raise ConfigError(f"{where}.api_key_env : obligatoire pour un juge hébergé")
            if resolved["prices"] is None:
                raise ConfigError(f"{where}.prices : obligatoire pour un juge hébergé")
        settings: dict[str, Any] = {"local": resolved["local"], "threshold": 0.5}
        settings.update(server_settings)
        if resolved["api"] == "gemini":
            # Dialecte Google : hébergé, https, clé et prix (déjà exigés plus haut pour un juge
            # non local) ; entre dans config_hash. Absent = typesafe : hachages inchangés.
            if resolved["local"]:
                raise ConfigError(f"{where}.api : gemini exige local: false")
            if resolved["server"] != "ollama":
                raise ConfigError(f"{where}.api : gemini est incompatible avec server: llamacpp")
            if resolved["endpoint"] is None or not resolved["endpoint"].startswith("https://"):
                raise ConfigError(f"{where}.endpoint : https attendu avec api: gemini")
            settings["api"] = "gemini"
    else:
        # Juge cloud : clé d'API et prix obligatoires, null compris (sinon coût et plafond nuls).
        if resolved["api_key_env"] is None:
            raise ConfigError(f"{where}.api_key_env : obligatoire pour un juge cloud")
        if resolved["prices"] is None:
            raise ConfigError(f"{where}.prices : obligatoire pour un juge cloud")
        resolved["max_tokens"] = _int(resolved["max_tokens"], f"{where}.max_tokens", 1)
        resolved["thinking"] = _resolve_thinking(
            resolved["thinking"], f"{where}.thinking", THINKING_TYPES[kind]
        )
        settings = {"max_tokens": resolved["max_tokens"], "thinking": resolved["thinking"]}
        if kind == "anthropic_batch":
            if resolved["effort"] not in EFFORTS:
                raise ConfigError(f"{where}.effort : une valeur de {list(EFFORTS)} attendue")
            resolved["batch_size"] = _int(resolved["batch_size"], f"{where}.batch_size", 1)
            if resolved["batch_size"] > 100_000:
                raise ConfigError(f"{where}.batch_size : 100 000 requêtes au plus par lot")
            resolved["poll_s"] = _positive_number(resolved["poll_s"], f"{where}.poll_s")
            settings["effort"] = resolved["effort"]
            if not isinstance(resolved["rationale"], bool):
                raise ConfigError(f"{where}.rationale : booléen attendu")
            if resolved["rationale"]:
                # Clé émise seulement si vraie (AD-19) : config_hash des juges existants inchangé.
                settings["rationale"] = True
    settings["max_attempts"] = resolved["max_attempts"]

    blocking = {
        "id": judge_id,
        "kind": kind,
        "endpoint": resolved["endpoint"],
        "model": resolved["model"],
        "settings": settings,
        "weights_sha256": resolved["weights_sha256"],
        "server_version": resolved["server_version"],
    }
    return JudgeConfig(
        id=judge_id,
        kind=kind,
        endpoint=resolved["endpoint"],
        model=resolved["model"],
        settings=settings,
        options=resolved,
        prices=resolved["prices"],
        weights_sha256=resolved["weights_sha256"],
        server_version=resolved["server_version"],
        config_hash=sha256_hex(blocking),
    )


def load_judges(path: str | os.PathLike[str]) -> dict[str, JudgeConfig]:
    """Lit ``slm_quality_bench/judges.yaml`` (``{judges: {<id>: {...}}}``) : clés fermées
    par ``kind``, valeurs par défaut appliquées ; ``ConfigError`` qui nomme le champ fautif.

    ``config_hash`` porte sur ``{id, kind, endpoint, model, settings, weights_sha256,
    server_version}`` : ni les prix (informatifs) ni les clés d'exploitation
    (``JUDGE_OPERATIONAL_KEYS``) n'y entrent."""
    path = Path(path)
    raw = _require_mapping(read_yaml(path), str(path))
    _reject_unknown(raw, {"judges"}, str(path))
    judges = _require_mapping(raw.get("judges"), "judges")
    if not judges:
        raise ConfigError("judges : au moins un juge attendu")
    return {str(key): _resolve_judge(str(key), entry) for key, entry in judges.items()}
