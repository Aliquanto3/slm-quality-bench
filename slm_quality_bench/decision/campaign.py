"""Campagne de décision (contrat § 4, AD-20) : YAML ``kind: decision``, chemins, plan des clés et
manifeste ``qb.decision_manifest/1``. Aucune requête ici.

YAML ``slm_quality_bench/campaigns/<c>.yaml`` ::

    kind: decision
    set: decision-fr-v1
    seed: 20261216
    gpu_check: {enabled: true}             # facultatif, comme pour generate
    ollama: {url: http://127.0.0.1:11434, binary: ollama, wait_s: 120}   # facultatif
    replay: {count: 50}                    # facultatif (rejeu Gemini)
    not_measured:                          # facultatif : modèles écartés avant mesure
      - {id: lfm25-26b, reason: "texte non vide"}   # listés au rapport, hors de ``models``
    models:
      - {id: kev-ollama, engine: systemone, backend: ollama, tag: "kev:4b", devices: [gpu, cpu]}
      - {id: kev-4b-q4, engine: systemone, backend: llamacpp, gguf: "C:\\…\\kev.gguf",
         weights_sha256: …, binary: "C:\\…\\llama-server.exe", build: b13097, ngl: 99,
         ctx: 8192, devices: [gpu, cpu]}
      - {id: kev-probs, engine: slm_probs, backend: ollama, tag: "granite4:350m"}   # story 3b
      - {id: kev-probs-ll, engine: slm_probs, backend: llamacpp, tag: "llamacpp/<nom>:<quant>",
         gguf: …, weights_sha256: …, binary: …, build: b13097}
      - {id: gemini-dec, engine: systemone, backend: gemini, model: gemini-decision-2,
         api_key_env: GEMINI_API_KEY, prices: {input_per_mtok: 0.1, output_per_mtok: 0.4},
         max_cost_usd: 5}

Dossier ``$QUALITY_BENCH_DATA/decision-campaigns/<c>/`` : ``manifest.json``,
``decisions.jsonl``, ``memory.jsonl``, ``decide.lock``, ``STOP``, ``log-decide.log`` et les
journaux des serveurs lancés.

Un modèle ``slm_probs`` (probabilités d'options, ``decision/slm_probs.py``) n'est jamais
``gemini`` ; son ``tag`` est une clé du registre ``models.yaml`` (tag Ollama, ou
``llamacpp/<nom>:<quantification>``, obligatoire pour llama.cpp), sinon refus (code 2). Le
``blocking`` du manifeste garde ``id``, ``engine``, ``backend`` et ``tag`` de chaque modèle, et
``slm_prompt_hash`` dès qu'un modèle est ``slm_probs``.

Plan : par modèle et par appareil, une ligne ``all`` par item ; une ligne ``single:<q>`` par
question des items ``base`` du ``test``. Un modèle ``gemini`` ne reçoit que les items
``cloud_ok`` (filtre compté dans le manifeste) et a deux passes de rejeu (``<id>-replay-start``,
``<id>-replay-end``) de ``replay.count`` items ``base`` ``cloud_ok`` tirés avec la graine,
en mode ``all``.
"""

from __future__ import annotations

import math
import random
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..common import paths
from ..common.canonical import sha256_bytes, sha256_hex
from ..common.config import ConfigError, _resolve_gpu_check, read_yaml
from ..common.gpu import GpuCheckSettings
from ..common.jsonl import iter_jsonl
from ..common.registry import load_models
from .items import DecisionItemError, validate_item
from .schema import BACKENDS, MANIFEST_SCHEMA_ID
from .slm_probs import prompt_hash

KIND = "decision"
ENGINES = ("systemone", "slm_probs")
LOCAL_DEVICES = ("gpu", "cpu")
CLOUD_DEVICE = "cloud"
DECISION_DIRS = ("common", "ollama", "llamacpp", "stats", "decision")
DEFAULT_REPLAY_COUNT = 50
REPLAY_SUFFIXES = ("-replay-start", "-replay-end")
DEFAULT_OLLAMA = {"url": "http://127.0.0.1:11434", "binary": "ollama", "wait_s": 120}
_TOP_KEYS = {"kind", "set", "seed", "models", "gpu_check", "ollama", "replay", "not_measured"}
_COMMON_KEYS = {"id", "engine", "backend", "devices"}
_BACKEND_KEYS = {
    "ollama": ({"tag"}, set()),
    "llamacpp": (
        {"gguf", "weights_sha256", "binary", "build"},
        {"ngl", "ctx", "wait_s", "tag"},
    ),
    "gemini": (
        {"model", "api_key_env", "prices", "max_cost_usd"},
        {"chars_per_token", "max_attempts", "retry_wait_s", "timeout_s", "endpoint"},
    ),
}
# Réglages d'exploitation, hors du ``blocking`` : les relever ne bloque pas la reprise.
_OPERATIONAL = {
    "api_key_env",
    "prices",
    "max_cost_usd",
    "max_attempts",
    "retry_wait_s",
    "timeout_s",
    "wait_s",
    "binary",
    "chars_per_token",
}


@dataclass(frozen=True)
class DecisionModel:
    id: str
    engine: str
    backend: str
    devices: tuple[str, ...]
    options: dict[str, Any] = field(default_factory=dict)

    @property
    def hosted(self) -> bool:
        return self.backend == "gemini"

    def replay_ids(self) -> tuple[str, str]:
        return (f"{self.id}{REPLAY_SUFFIXES[0]}", f"{self.id}{REPLAY_SUFFIXES[1]}")

    def blocking(self) -> dict[str, Any]:
        """Partie du modèle qui bloque la reprise (sans réglage d'exploitation)."""
        kept = {k: v for k, v in self.options.items() if k not in _OPERATIONAL}
        return {
            "id": self.id,
            "engine": self.engine,
            "backend": self.backend,
            "devices": list(self.devices),
            **kept,
        }


@dataclass(frozen=True)
class DecisionCampaign:
    id: str
    set_id: str
    seed: int
    models: tuple[DecisionModel, ...]
    gpu_check: GpuCheckSettings
    ollama: dict[str, Any]
    replay_count: int
    not_measured: tuple[tuple[str, str], ...] = ()  # (id, raison) écartés avant mesure

    def model(self, model_id: str) -> DecisionModel:
        for model in self.models:
            if model.id == model_id:
                return model
        raise ConfigError(f"campagne {self.id} : modèle {model_id!r} inconnu")


@dataclass(frozen=True)
class PlannedLine:
    key: str
    model: str  # identifiant écrit dans la ligne (``<id>`` ou ``<id>-replay-…``)
    device: str
    item: Mapping[str, Any]
    mode: str
    question_ids: tuple[str, ...]


# --- Chemins --------------------------------------------------------------------------------


def decision_dir(campaign: str) -> Path:
    return paths.data_root() / "decision-campaigns" / paths.check_id(campaign, "campagne")


def probe_dir(campaign: str) -> Path:
    """Journaux et fichier pid des serveurs de la sonde ``decide --probe`` : hors du dossier de
    la campagne, que la sonde n'écrit jamais."""
    return paths.data_root() / "decision-probes" / paths.check_id(campaign, "campagne")


def manifest_path(campaign: str) -> Path:
    return decision_dir(campaign) / "manifest.json"


def decisions_path(campaign: str) -> Path:
    return decision_dir(campaign) / "decisions.jsonl"


def memory_path(campaign: str) -> Path:
    return decision_dir(campaign) / "memory.jsonl"


def lock_path(campaign: str) -> Path:
    return decision_dir(campaign) / "decide.lock"


def stop_path(campaign: str) -> Path:
    return decision_dir(campaign) / "STOP"


def log_path(campaign: str) -> Path:
    return decision_dir(campaign) / "log-decide.log"


# --- YAML -----------------------------------------------------------------------------------


def is_decision_campaign(campaign: str) -> bool:
    """Vrai si le YAML de la campagne existe et porte ``kind: decision`` (lecture seule)."""
    path = paths.campaign_config_path(campaign)
    if not path.exists():
        return False
    try:
        data = read_yaml(path)
    except ConfigError:
        return False
    return isinstance(data, Mapping) and data.get("kind") == KIND


def _number(value: Any, where: str, *, minimum: float = 0.0, integer: bool = False) -> Any:
    ok_type = isinstance(value, int) if integer else isinstance(value, (int, float))
    if not ok_type or isinstance(value, bool) or not math.isfinite(value) or value < minimum:
        kind = "entier" if integer else "nombre"
        raise ConfigError(f"{where} : {kind} ≥ {minimum:g} attendu")
    return value


def _text(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{where} : texte non vide attendu")
    return value


def _model(raw: Any, index: int) -> DecisionModel:
    where = f"models[{index}]"
    if not isinstance(raw, Mapping):
        raise ConfigError(f"{where} : objet attendu")
    model_id = _text(raw.get("id"), f"{where}.id")
    try:
        paths.check_id(model_id, "modèle")
    except ValueError as exc:
        raise ConfigError(f"{where}.id : {exc}") from None
    if model_id.endswith(REPLAY_SUFFIXES):
        raise ConfigError(f"{where}.id : suffixe réservé au rejeu")
    engine = raw.get("engine")
    if engine not in ENGINES:
        raise ConfigError(f"{where}.engine : {' ou '.join(ENGINES)} attendu")
    backend = raw.get("backend")
    if backend not in BACKENDS:
        raise ConfigError(f"{where}.backend : {', '.join(BACKENDS)} attendu")
    if engine == "slm_probs" and backend == "gemini":
        raise ConfigError(f"{where}.engine : slm_probs ne sert que des modèles locaux")
    required, optional = _BACKEND_KEYS[backend]
    if engine == "slm_probs":
        required = required | {"tag"}
    unknown = set(raw) - _COMMON_KEYS - required - optional
    if unknown:
        raise ConfigError(f"{where} : clés inconnues {sorted(unknown)}")
    missing = sorted(required - set(raw))
    if missing:
        raise ConfigError(f"{where} : clés obligatoires absentes {missing}")
    options: dict[str, Any] = {key: raw[key] for key in sorted(required | optional) if key in raw}
    if backend == "gemini":
        if "devices" in raw:
            raise ConfigError(f"{where}.devices : sans objet pour un modèle gemini")
        devices: tuple[str, ...] = (CLOUD_DEVICE,)
        _text(options["model"], f"{where}.model")
        _text(options["api_key_env"], f"{where}.api_key_env")
        prices = options["prices"]
        if not isinstance(prices, Mapping) or set(prices) != {"input_per_mtok", "output_per_mtok"}:
            raise ConfigError(f"{where}.prices : {{input_per_mtok, output_per_mtok}} attendu")
        for name in prices:
            _number(prices[name], f"{where}.prices.{name}")
        options["prices"] = dict(prices)
        _number(options["max_cost_usd"], f"{where}.max_cost_usd")
        options.setdefault("chars_per_token", 3.0)
        _number(options["chars_per_token"], f"{where}.chars_per_token", minimum=0.5)
        options.setdefault("max_attempts", 3)
        _number(options["max_attempts"], f"{where}.max_attempts", minimum=1, integer=True)
        options.setdefault("retry_wait_s", 10)
        _number(options["retry_wait_s"], f"{where}.retry_wait_s")
        options.setdefault("timeout_s", 120)
        _number(options["timeout_s"], f"{where}.timeout_s", minimum=1)
        endpoint = options.setdefault("endpoint", "https://generativelanguage.googleapis.com")
        if not isinstance(endpoint, str) or not endpoint.startswith("https://"):
            raise ConfigError(f"{where}.endpoint : https attendu")
    else:
        raw_devices = raw.get("devices", ["gpu"])
        if (
            not isinstance(raw_devices, list)
            or not raw_devices
            or any(device not in LOCAL_DEVICES for device in raw_devices)
            or len(set(raw_devices)) != len(raw_devices)
        ):
            raise ConfigError(f"{where}.devices : liste non vide de gpu et cpu attendue")
        devices = tuple(raw_devices)
        if backend == "ollama":
            _text(options["tag"], f"{where}.tag")
        else:
            for key in ("gguf", "binary", "build"):
                _text(options[key], f"{where}.{key}")
            sha = options["weights_sha256"]
            if not isinstance(sha, str) or len(sha) != 64 or set(sha) - set("0123456789abcdef"):
                raise ConfigError(f"{where}.weights_sha256 : sha256 hexadécimal attendu")
            options.setdefault("ngl", 99)
            _number(options["ngl"], f"{where}.ngl", minimum=1, integer=True)
            options.setdefault("ctx", 8192)
            _number(options["ctx"], f"{where}.ctx", minimum=256, integer=True)
            options.setdefault("wait_s", 600)
            _number(options["wait_s"], f"{where}.wait_s", minimum=1)
            if "tag" in options:
                _text(options["tag"], f"{where}.tag")
    return DecisionModel(model_id, engine, backend, devices, options)


def _check_registry(models: Sequence[DecisionModel]) -> None:
    """Un modèle ``slm_probs`` est au registre ``models.yaml`` (AD-18) : son ``tag`` (tag Ollama,
    ou ``llamacpp/<nom>:<quantification>``) en est une clé, sinon refus (code 2). Le registre ne
    porte pas de ``digest`` : celui d'Ollama est lu au lancement et comparé à la reprise
    (manifeste)."""
    wanted = [model for model in models if model.engine == "slm_probs"]
    if not wanted:
        return
    registry = load_models()
    for model in wanted:
        tag = model.options["tag"]
        if tag not in registry:
            raise ConfigError(
                f"modèle {model.id} : {tag!r} absent du registre models.yaml (AD-18) ; "
                "l'ajouter par l'admission avant la campagne"
            )


def load_decision_campaign(campaign: str) -> DecisionCampaign:
    """YAML de la campagne ; ``ConfigError`` (code 2) au premier écart."""
    path = paths.campaign_config_path(campaign)
    if not path.exists():
        raise ConfigError(f"configuration de campagne absente : {path}")
    data = read_yaml(path)
    if not isinstance(data, Mapping) or data.get("kind") != KIND:
        raise ConfigError(f"{path} : « kind: {KIND} » attendu")
    unknown = set(data) - _TOP_KEYS
    if unknown:
        raise ConfigError(f"{path} : clés inconnues {sorted(unknown)}")
    set_id = _text(data.get("set"), "set")
    seed = _number(data.get("seed"), "seed", integer=True)
    raw_models = data.get("models")
    if not isinstance(raw_models, list) or not raw_models:
        raise ConfigError("models : liste non vide attendue")
    models = tuple(_model(raw, index) for index, raw in enumerate(raw_models))
    _check_registry(models)
    ids = [model.id for model in models]
    if len(set(ids)) != len(ids):
        raise ConfigError(f"models : identifiants en double {ids}")
    ollama = dict(DEFAULT_OLLAMA)
    raw_ollama = data.get("ollama") or {}
    if not isinstance(raw_ollama, Mapping) or set(raw_ollama) - set(DEFAULT_OLLAMA):
        raise ConfigError("ollama : {url, binary, wait_s} attendu")
    ollama.update(raw_ollama)
    raw_replay = data.get("replay") or {}
    if not isinstance(raw_replay, Mapping) or set(raw_replay) - {"count"}:
        raise ConfigError("replay : {count} attendu")
    replay = _number(raw_replay.get("count", DEFAULT_REPLAY_COUNT), "replay.count", integer=True)
    not_measured = _not_measured(data.get("not_measured"))
    clash = sorted({nid for nid, _ in not_measured} & set(ids))
    if clash:
        raise ConfigError(f"not_measured : modèle déjà dans models {clash}")
    return DecisionCampaign(
        id=campaign,
        set_id=set_id,
        seed=seed,
        models=models,
        gpu_check=_resolve_gpu_check(data.get("gpu_check")),
        ollama=ollama,
        replay_count=replay,
        not_measured=not_measured,
    )


def _not_measured(raw: Any) -> tuple[tuple[str, str], ...]:
    """``not_measured`` : liste de ``{id, reason}`` (modèles écartés avant mesure)."""
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise ConfigError("not_measured : liste de {id, reason} attendue")
    found: list[tuple[str, str]] = []
    for index, entry in enumerate(raw):
        where = f"not_measured[{index}]"
        if not isinstance(entry, Mapping):
            raise ConfigError(f"{where} : objet {{id, reason}} attendu")
        unknown = set(entry) - {"id", "reason"}
        if unknown:
            raise ConfigError(f"{where} : clés inconnues {sorted(unknown)}")
        reason = _text(entry.get("reason"), f"{where}.reason")
        if "\n" in reason.strip() or "\r" in reason:
            raise ConfigError(f"{where}.reason : une seule ligne attendue (liste du rapport)")
        found.append((_text(entry.get("id"), f"{where}.id"), reason.strip()))
    ids = [model_id for model_id, _ in found]
    if len(set(ids)) != len(ids):
        raise ConfigError(f"not_measured : identifiants en double {ids}")
    return tuple(found)


def read_not_measured(campaign: str, measured: Collection[str] = ()) -> tuple[tuple[str, str], ...]:
    """``not_measured`` du YAML seul ; vide sans YAML. Lu par ``score-decisions``, dont le
    manifeste, écrit au premier lancement, ne suit pas le YAML. Un id aussi dans ``measured``
    (modèles du manifeste) : ``ConfigError``, comme au chargement de la campagne."""
    path = paths.campaign_config_path(campaign)
    if not path.exists():
        return ()
    data = read_yaml(path)
    if not isinstance(data, Mapping):
        return ()
    found = _not_measured(data.get("not_measured"))
    both = sorted({model_id for model_id, _ in found} & set(measured))
    if both:
        raise ConfigError(f"not_measured : {both} déjà mesurés (manifeste de la campagne)")
    return found


# --- Jeu et plan ----------------------------------------------------------------------------


def items_path(set_id: str) -> Path:
    return paths.data_root() / "decision-sets" / paths.check_id(set_id, "jeu") / "items.jsonl"


def load_items(set_id: str) -> list[dict[str, Any]]:
    """Items du jeu (``build-decision-set``), validés, empreintes comprises."""
    path = items_path(set_id)
    if not path.exists():
        raise ConfigError(f"jeu de décision absent : {path} (build-decision-set --set {set_id})")
    items = list(iter_jsonl(path))
    for item in items:
        try:
            validate_item(item)
        except DecisionItemError as exc:
            raise ConfigError(f"jeu {set_id} : {exc}") from None
    return items


def set_info(set_id: str, items: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Empreinte du jeu (AD-4, même calcul que ``build-decision-set``)."""
    pairs = sorted([item["id"], item["item_hash"]] for item in items)
    return {"id": set_id, "set_hash": sha256_hex({"items": pairs}), "items": len(items)}


def key_of(campaign: str, model: str, device: str, item_id: str, mode: str) -> str:
    parts = (campaign, model, device, item_id, mode)
    if any("|" in part for part in parts):
        raise ValueError("« | » interdit dans un composant de clé")
    return "|".join(parts)


def _questions(item: Mapping[str, Any]) -> list[str]:
    return sorted(item["questions"], key=lambda qid: int(qid[1:]))


def lines_for(
    campaign: str,
    model: str,
    device: str,
    items: Sequence[Mapping[str, Any]],
    *,
    single: bool = True,
) -> list[PlannedLine]:
    """Lignes d'une passe : ``all`` par item, puis ``single`` par question des items ``base``
    du ``test`` (si ``single``)."""
    lines = []
    for item in items:
        qids = tuple(_questions(item))
        lines.append(
            PlannedLine(
                key_of(campaign, model, device, item["id"], "all"), model, device, item, "all", qids
            )
        )
        if single and item["split"] == "test" and item["variant"] == "base":
            for qid in qids:
                key = key_of(campaign, model, device, item["id"], f"single:{qid}")
                lines.append(PlannedLine(key, model, device, item, "single", (qid,)))
    return lines


def cloud_items(items: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """Items envoyables à un service hébergé : ``cloud_ok: true`` seulement (décision 15)."""
    return [item for item in items if item["cloud_ok"] is True]


def replay_items(
    items: Sequence[Mapping[str, Any]], seed: int, count: int
) -> list[Mapping[str, Any]]:
    """Items du rejeu Gemini : ``count`` items ``base`` ``cloud_ok`` tirés avec la graine."""
    pool = sorted(
        (item for item in cloud_items(items) if item["variant"] == "base"),
        key=lambda item: item["id"],
    )
    rng = random.Random(sha256_hex([seed, "replay"]))
    chosen = rng.sample(pool, min(count, len(pool)))
    return sorted(chosen, key=lambda item: item["id"])


@dataclass
class Pass:
    model: DecisionModel
    line_model: str
    device: str
    lines: list[PlannedLine]
    replay: bool = False


def plan(
    campaign: DecisionCampaign,
    items: Sequence[Mapping[str, Any]],
    selected: Sequence[DecisionModel] | None = None,
) -> list[Pass]:
    """Passes dans l'ordre d'exécution : rejeux de début des modèles Gemini choisis, puis
    modèle après modèle et appareil après appareil, puis rejeux de fin."""
    models = list(selected or campaign.models)
    hosted = [model for model in models if model.hosted]
    replay = replay_items(items, campaign.seed, campaign.replay_count)
    passes: list[Pass] = []
    for model in hosted:
        start = model.replay_ids()[0]
        lines = lines_for(campaign.id, start, CLOUD_DEVICE, replay, single=False)
        passes.append(Pass(model, start, CLOUD_DEVICE, lines, replay=True))
    for model in models:
        kept = cloud_items(items) if model.hosted else list(items)
        for device in model.devices:
            lines = lines_for(campaign.id, model.id, device, kept)
            passes.append(Pass(model, model.id, device, lines))
    for model in hosted:
        end = model.replay_ids()[1]
        lines = lines_for(campaign.id, end, CLOUD_DEVICE, replay, single=False)
        passes.append(Pass(model, end, CLOUD_DEVICE, lines, replay=True))
    return passes


def cloud_filter(campaign: DecisionCampaign, items: Sequence[Mapping[str, Any]]) -> dict:
    """Compte du filtre ``cloud_ok`` par modèle hébergé (manifeste)."""
    kept = len(cloud_items(items))
    return {
        model.id: {"items": kept, "excluded": len(items) - kept}
        for model in campaign.models
        if model.hosted
    }


# --- Manifeste ------------------------------------------------------------------------------


def decision_harness_hash(package_dir: Path = paths.PACKAGE_DIR) -> str:
    """Empreinte du code qui produit les lignes : ``common``, ``ollama``, ``llamacpp``,
    ``stats`` et ``decision`` (AD-20), même calcul que ``harness_hash``."""
    files: list[list[str]] = []
    for name in DECISION_DIRS:
        directory = package_dir / name
        if not directory.is_dir():
            continue
        for path in directory.rglob("*"):
            if not path.is_file() or "__pycache__" in path.parts or path.suffix == ".pyc":
                continue
            content = path.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
            files.append([path.relative_to(package_dir).as_posix(), sha256_bytes(content)])
    files.sort()
    return sha256_hex(files)


def build_manifest(
    campaign: DecisionCampaign,
    items: Sequence[Mapping[str, Any]],
    resolved: Mapping[str, Mapping[str, Any]],
    informative: Mapping[str, Any],
) -> dict[str, Any]:
    """``qb.decision_manifest/1`` : ``resolved`` = par modèle, ce qui a été lu au lancement
    (``digest`` d'Ollama, version du serveur…)."""
    models = []
    for model in campaign.models:
        entry = model.blocking()
        entry.update(resolved.get(model.id, {}))
        models.append(entry)
    blocking: dict[str, Any] = {
        "set": set_info(campaign.set_id, items),
        "seed": campaign.seed,
        "replay_count": campaign.replay_count,
        "models": models,
        "harness_hash": decision_harness_hash(),
        "cloud_filter": cloud_filter(campaign, items),
    }
    if any(model.engine == "slm_probs" for model in campaign.models):
        blocking["slm_prompt_hash"] = prompt_hash()  # absent des campagnes sans slm_probs
    return {
        "schema": MANIFEST_SCHEMA_ID,
        "campaign": campaign.id,
        "blocking": blocking,
        "informative": dict(informative),
    }
