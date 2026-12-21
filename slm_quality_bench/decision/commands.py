"""Sous-commande ``decide --campaign <c> [--model <id>]`` (contrat § 3 et § 4, AD-12, AD-13,
AD-20) : seule à écrire ``decision-campaigns/<c>/``.

Étapes : YAML ``kind: decision`` et items du jeu ; clé d'API de chaque modèle Gemini choisi ;
``machine.lock`` si un modèle local est choisi (un modèle Gemini seul ne le prend pas) ;
``decide.lock`` ; résolution des modèles Ollama de la campagne (``/api/version``, ``digest`` de
``/api/tags``) ; contrôle GPU (AD-13) ; manifeste ``qb.decision_manifest/1`` écrit ou comparé
avant toute ligne ; ``keep_awake()`` ; ``StopFlag(STOP)`` lu entre deux lignes ; passes du plan
(``campaign.plan``).

Passe locale : ``MemorySampler`` (référence avant le lancement, une ligne
``qb.decision_memory/1`` dans ``memory.jsonl`` à la fin de la passe) ; serveur :
- ``ollama`` ``gpu`` : l'Ollama de la machine (``ollama.url``), modèle déchargé en fin de passe ;
- ``ollama`` ``cpu`` : un ``ollama serve`` lancé par le banc sur un port libre, masqué de la carte
  (``CUDA_VISIBLE_DEVICES=-1``, ``OLLAMA_VULKAN=false``, ``GGML_VK_VISIBLE_DEVICES=-1``), même
  version exigée ;
- ``llamacpp`` : ``llama-server`` lancé par ``llamacpp/judge_server.py`` après contrôle du sha256
  du GGUF (``-ngl 0 --device none`` pour ``cpu``) ;
tout serveur lancé est arrêté dans un ``finally``. Une requête de chauffe, non comptée, ouvre la
passe (statut 501 : arrêt en code 2, aucune ligne).

Moteur ``slm_probs`` (story 3b, ``decision/slm_probs.py``) : mêmes serveurs, même passe processeur ;
un appel d'un jeton par question (``option_logprobs`` des deux clients), ``wall_s`` = somme des
appels. Une réponse sans ``logprobs`` (``BackendCapabilityError``) arrête la commande en code 2,
à la chauffe ou en cours de passe, sans ligne ``ok``. ``decide --probe --model <id>`` sonde un
modèle ``slm_probs`` sans rien écrire dans la campagne (``probe``).

Passe Gemini (``decision/hosted.py``) : items ``cloud_ok`` seulement, plafond ``max_cost_usd``
cumulé sur les lignes du modèle et de ses rejeux (``cost_usd``), ni chauffe ni mesure mémoire.

Statuts de ligne : ``ok`` ; ``context_exceeded`` (refus de contexte du serveur) ; ``blocked``
(filtre de sécurité de Google) ; ``error`` (requête refusée par un 4xx, réponse illisible :
erreur du banc). Plus de 1 % de lignes ``error`` sur une passe arrête le modèle. Un serveur
injoignable, un refus 401/402/403/404, un plafond atteint ou des envois épuisés arrêtent le
modèle sans ligne pour l'item en cours ; la campagne passe au modèle suivant.

Codes de sortie : 0 (complet, ou arrêt propre) ; 1 (un modèle arrêté, verrou occupé, manifeste
différent, Ollama introuvable) ; 2 (configuration invalide, clé d'API absente, sha256 du GGUF
différent, statut 501 : modèle sans ``decision.type``, ``logprobs`` non rendus par un modèle
``slm_probs``, sonde sur un modèle ``systemone``).

Journal ``decision-campaigns/<c>/log-decide.log`` : identifiants, statuts, comptes et coûts,
jamais de texte d'item ni de réponse.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import logging
import os
import subprocess
import time
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any, Protocol

from ..common import gpu, memory, paths
from ..common.backend import (
    BackendCapabilityError,
    BackendContextExceededError,
    BackendError,
    BackendRequestError,
    BackendUnavailableError,
)
from ..common.canonical import pretty_bytes, sha256_hex, utc_now
from ..common.config import ConfigError
from ..common.jsonl import JsonlAppender, JsonlReadError, iter_jsonl, open_for_append
from ..common.keepawake import keep_awake
from ..common.locks import FileLock, LockBusyError
from ..common.logs import setup_logging
from ..common.manifest import ManifestMismatchError, _value_at, first_difference
from ..common.preflight import find_tag
from ..common.stop import StopFlag
from ..llamacpp import client as llamacpp_client
from ..llamacpp.judge_server import JudgeLlamaServer
from ..ollama.client import OllamaClient, OllamaError
from . import campaign as dc
from . import slm_probs
from .hosted import CostCapReachedError, GeminiDecider, HostedError
from .schema import validate_decision, validate_manifest
from .systemone import (
    DIALECT_GEMINI,
    DIALECT_TYPESAFE,
    DecisionResponseError,
    build_body,
    model_reported,
    read_answers,
    usage_tokens,
)

logger = logging.getLogger(__name__)

COMMAND = "decide"
MEMORY_SCHEMA_ID = "qb.decision_memory/1"
ERROR_RATE_MAX = 0.01  # plus de 1 % de lignes error : arrêt du modèle (contrat § 3)
LAUNCH_STATUSES = (401, 402, 403, 404)
OLLAMA_POLL_S = 1.0
# Passe processeur d'Ollama : la carte est masquée au serveur lancé par le banc (essai du 15/12).
OLLAMA_CPU_ENV = {
    "CUDA_VISIBLE_DEVICES": "-1",
    "OLLAMA_VULKAN": "false",
    "GGML_VK_VISIBLE_DEVICES": "-1",
}
SECRET_SUFFIXES = ("_API_KEY", "_TOKEN", "_SECRET")  # retirés de l'environnement des serveurs
METADATA_HINT = (
    "statut 501 : le modèle n'a pas la métadonnée decision.type (GGUF sans "
    "{arch}.decision.type) ; choisir un modèle de décision"
)

# Points d'injection des tests (faux serveurs, faux processus, attente sans horloge réelle).
SLEEP: Callable[[float], None] = time.sleep
CLOCK: Callable[[], float] = time.monotonic


def make_transport() -> Any:
    """Transport ``httpx2`` des serveurs locaux (``None`` : réseau local réel)."""
    return None


def make_hosted_transport() -> Any:
    """Transport ``httpx2`` de Gemini (``None`` : réseau réel)."""
    return None


def make_process_factory() -> llamacpp_client.ProcessFactory:
    """Fabrique de processus de ``llama-server``."""
    return llamacpp_client.popen_process_factory


def make_ollama_process_factory() -> Callable[..., llamacpp_client.ServerProcess]:
    """Fabrique de processus de ``ollama serve`` : ``(argv, log_path, env)``."""
    return llamacpp_client.popen_process_factory


def _launch_guard(factory: Callable[..., llamacpp_client.ServerProcess]) -> Callable[..., Any]:
    """Binaire absent ou non exécutable : erreur de configuration du banc (code 2), jamais un
    échec du modèle ; ``JudgeLlamaServer`` et ``ollama_cpu_server`` gardent leur ``finally``."""

    def launch(argv: Sequence[str], *args: Any) -> llamacpp_client.ServerProcess:
        try:
            return factory(argv, *args)
        except OSError as exc:
            raise DecideConfigError(
                f"{argv[0]} introuvable ou non exécutable ({exc.strerror or exc}) : vérifier "
                "le chemin du binaire dans le YAML de la campagne"
            ) from None

    return launch


def child_env(campaign: dc.DecisionCampaign) -> dict[str, str]:
    """Environnement d'un serveur local lancé par le banc, sans clé d'API ni jeton."""
    names = {str(m.options["api_key_env"]).upper() for m in campaign.models if m.hosted}
    return {
        name: value
        for name, value in os.environ.items()
        if name.upper() not in names and not name.upper().endswith(SECRET_SUFFIXES)
    }


def make_port() -> int:
    return llamacpp_client.free_port()


def make_memory_probe() -> Callable[[], memory.Reading]:
    return memory.system_probe


class DecideError(RuntimeError):
    """Arrêt de la commande."""


class DecideConfigError(DecideError):
    """Code 2 : configuration ou modèle inutilisable, rien n'est écrit pour la passe."""


class ModelStoppedError(DecideError):
    """Arrêt d'un modèle : la campagne passe au suivant, code 1 en fin de commande."""


class Engine(Protocol):
    def systemone(self, body: Mapping[str, Any]) -> dict[str, Any]: ...

    def option_logprobs(
        self, model: str, messages: Sequence[Mapping[str, Any]], top_logprobs: int = ...
    ) -> list[tuple[str, float]]: ...


# --- Lancement ------------------------------------------------------------------------------


def api_keys(selected: Sequence[dc.DecisionModel]) -> dict[str, str]:
    keys = {}
    for model in selected:
        if model.hosted:
            name = model.options["api_key_env"]
            value = os.environ.get(name)
            if not value:
                raise DecideConfigError(
                    f"modèle {model.id} : variable d'environnement {name} absente ou vide"
                )
            keys[model.id] = value
    return keys


def ollama_client(campaign: dc.DecisionCampaign, url: str | None = None) -> OllamaClient:
    return OllamaClient(
        url or campaign.ollama["url"], transport=make_transport(), connect_timeout_s=5.0
    )


def resolve_models(
    campaign: dc.DecisionCampaign,
    client: OllamaClient | None,
    models: Sequence[dc.DecisionModel] | None = None,
) -> dict[str, dict[str, Any]]:
    """Ce qui entre au manifeste en plus du YAML : version et ``digest`` d'Ollama, version
    attendue de ``llama-server``. ``DecideError`` si Ollama est injoignable ou le modèle absent.
    ``models`` restreint la lecture à ces modèles (sonde ``--probe``)."""
    resolved: dict[str, dict[str, Any]] = {}
    chosen = campaign.models if models is None else tuple(models)
    ollama_models = [m for m in chosen if m.backend == "ollama"]
    if ollama_models and client is not None:
        try:
            version = f"ollama-{client.version()}"
            tags = client.tags()
        except OllamaError as exc:
            raise DecideError(
                f"Ollama injoignable ({exc}) : les modèles Ollama exigent Ollama"
            ) from None
        for model in ollama_models:
            entry = find_tag(tags, model.options["tag"])
            digest = entry.get("digest") if entry else None
            if not isinstance(digest, str) or not digest:
                raise DecideError(f"modèle {model.id} : {model.options['tag']} absent d'Ollama")
            resolved[model.id] = {"digest": digest, "server_version": version}
    for model in chosen:
        if model.backend == "llamacpp":
            resolved[model.id] = {"server_version": f"llamacpp-{model.options['build']}"}
    return resolved


def resolved_from_manifest(campaign: dc.DecisionCampaign, path: Path) -> dict[str, dict[str, Any]]:
    """Valeurs lues au lancement d'origine (``digest``, ``server_version``) des modèles Ollama,
    reprises du manifeste quand aucun modèle local n'est choisi ; le reste comme
    ``resolve_models``."""
    with open(path, encoding="utf-8") as handle:
        existing = json.load(handle)
    validate_manifest(existing)
    recorded = {entry.get("id"): entry for entry in existing["blocking"]["models"]}
    resolved = resolve_models(campaign, None)
    for model in campaign.models:
        if model.backend == "ollama":
            entry = recorded.get(model.id, {})
            resolved[model.id] = {
                name: entry[name] for name in ("digest", "server_version") if name in entry
            }
    return resolved


def check_gpu(campaign: dc.DecisionCampaign, client: OllamaClient | None) -> dict[str, Any]:
    """Contrôle du GPU avant tout chargement (AD-13) ; ``/api/ps`` lu au mieux."""
    settings = campaign.gpu_check
    if not settings.enabled:
        return gpu.check_gpu(settings, None)
    loaded: list[str] | None = None
    if client is not None:
        try:
            loaded = [str(e.get("name") or e.get("model") or "") for e in client.ps()]
        except OllamaError as exc:
            logger.warning("/api/ps illisible (%s) : seule la règle des processus s'applique", exc)
    try:
        return gpu.check_gpu(settings, loaded)
    except gpu.GpuCheckError as exc:
        raise DecideError(str(exc)) from None


def ensure_manifest(path: Path, manifest: Mapping[str, Any]) -> dict[str, Any]:
    """Écrit le manifeste au premier lancement ; sinon compare son ``blocking`` (AD-12)."""
    validate_manifest(manifest)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        with open(tmp, "wb") as handle:
            handle.write(pretty_bytes(manifest))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
        return dict(manifest)
    with open(path, encoding="utf-8") as handle:
        existing = json.load(handle)
    validate_manifest(existing)
    if existing["campaign"] != manifest["campaign"]:
        raise ManifestMismatchError("campaign", existing["campaign"], manifest["campaign"])
    where = first_difference(existing["blocking"], manifest["blocking"])
    if where is not None:
        raise ManifestMismatchError(
            where, _value_at(existing["blocking"], where), _value_at(manifest["blocking"], where)
        )
    return existing


# --- Serveurs locaux ------------------------------------------------------------------------


def _reserve_log(folder: Path, prefix: str) -> Path:
    """Journal ``<prefix>-<n>.log`` au premier numéro libre (création exclusive)."""
    folder.mkdir(parents=True, exist_ok=True)
    number = 1
    while True:
        path = folder / f"{prefix}-{number}.log"
        try:
            path.open("xb").close()
            return path
        except FileExistsError:
            number += 1


@contextlib.contextmanager
def ollama_cpu_server(
    campaign: dc.DecisionCampaign, expected_version: str | None, folder: Path | None = None
) -> Iterator[OllamaClient]:
    """``ollama serve`` du banc, masqué de la carte, sur un port libre ; arrêté à la sortie.
    Journal dans ``folder`` (défaut : dossier de la campagne)."""
    port = make_port()
    env = {**child_env(campaign), **OLLAMA_CPU_ENV, "OLLAMA_HOST": f"127.0.0.1:{port}"}
    folder = folder or dc.decision_dir(campaign.id)
    log = _reserve_log(folder, "ollama-cpu")
    launch = _launch_guard(make_ollama_process_factory())
    proc = launch([campaign.ollama["binary"], "serve"], log, env)
    client = ollama_client(campaign, f"http://127.0.0.1:{port}")
    try:
        started = CLOCK()
        while True:
            if proc.poll() is not None:
                raise BackendUnavailableError(f"ollama serve arrêté au lancement ({proc.poll()})")
            try:
                version = f"ollama-{client.version()}"
                break
            except OllamaError:
                if CLOCK() - started >= campaign.ollama["wait_s"]:
                    raise BackendUnavailableError(
                        f"ollama serve pas prêt après {campaign.ollama['wait_s']} s"
                    ) from None
                SLEEP(OLLAMA_POLL_S)
        if expected_version is not None and version != expected_version:
            raise BackendUnavailableError(
                f"ollama serve en version {version}, {expected_version} attendue"
            )
        logger.info("ollama serve du banc (processeur seul) prêt sur le port %d", port)
        yield client
    finally:
        client.close()
        try:
            llamacpp_client.terminate_process(proc)
        except subprocess.TimeoutExpired:
            logger.error("ollama serve (pid %s) ne s'arrête pas", proc.pid)


def check_weights(model: dc.DecisionModel) -> None:
    gguf = Path(model.options["gguf"])
    try:
        found = llamacpp_client.file_sha256(gguf)
    except OSError as exc:
        raise DecideConfigError(f"modèle {model.id} : GGUF illisible ({exc})") from None
    if found != model.options["weights_sha256"]:
        raise DecideConfigError(
            f"modèle {model.id} : sha256 du GGUF {found} différent de weights_sha256"
        )


@contextlib.contextmanager
def local_engine(
    campaign: dc.DecisionCampaign, model: dc.DecisionModel, device: str, ctx: dict[str, Any]
) -> Iterator[tuple[Engine, str]]:
    """Serveur de la passe et sa version ; tout serveur lancé est arrêté à la sortie. Journaux
    et pid dans ``ctx["server_dir"]`` s'il est donné (sonde), sinon dans le dossier de la
    campagne."""
    folder = ctx.get("server_dir") or dc.decision_dir(campaign.id)
    if model.backend == "ollama" and device == "gpu":
        client = ctx["ollama"]
        try:
            yield client, ctx["resolved"][model.id]["server_version"]
        finally:
            try:
                client.unload(model.options["tag"])
            except OllamaError as exc:
                logger.warning("Déchargement de %s impossible (%s)", model.id, exc)
        return
    if model.backend == "ollama":
        expected = ctx["resolved"][model.id]["server_version"]
        with ollama_cpu_server(campaign, expected, folder) as client:
            yield client, expected
        return
    options = model.options
    stale = llamacpp_client.stop_stale_server(folder, str(options["binary"]), SLEEP)
    if stale:
        logger.warning("%s", stale)
    server = JudgeLlamaServer(
        campaign_dir=folder,
        binary=str(options["binary"]),
        gguf=str(options["gguf"]),
        build=str(options["build"]),
        ngl=0 if device == "cpu" else int(options["ngl"]),
        ctx=int(options["ctx"]),
        wait_s=float(options["wait_s"]),
        process_factory=_launch_guard(make_process_factory()),
        transport=make_transport(),
        port_factory=make_port,
        sleep=SLEEP,
    )
    with server:
        client = llamacpp_client.SystemOneClient(server.base_url, transport=make_transport())
        try:
            logger.info("llama-server %s (%s) prêt : %s", model.id, device, " ".join(server.argv))
            yield client, server.version
        finally:
            client.close()


# --- Lignes ---------------------------------------------------------------------------------


def _request_name(model: dc.DecisionModel) -> str:
    if model.backend == "ollama":
        return model.options["tag"]
    if model.backend == "gemini":
        return model.options["model"]
    return model.id


def _record(
    line: dc.PlannedLine, model: dc.DecisionModel, manifest_hash: str, campaign: str
) -> dict[str, Any]:
    item = line.item
    return {
        "schema": "qb.decision/1",
        "key": line.key,
        "manifest": manifest_hash,
        "campaign": campaign,
        "model": line.model,
        "engine": model.engine,
        "backend": model.backend,
        "device": line.device,
        "item_id": item["id"],
        "split": item["split"],
        "variant": item["variant"],
        "decision_type": item["decision_type"],
        "mode": line.mode,
        "status": "ok",
        "answers": {},
        "wall_s": 0.0,
        "tokens": {"input": None},
        "model_reported": None,
        "error": None,
        "created_at": "",
    }


def local_line(engine: Engine, line: dc.PlannedLine, model: dc.DecisionModel) -> dict[str, Any]:
    """Champs variables d'une ligne locale ; ``ModelStoppedError`` ou ``DecideConfigError`` si le
    service ne permet pas d'écrire de ligne."""
    body = build_body(
        line.item, line.question_ids, model=_request_name(model), dialect=DIALECT_TYPESAFE
    )
    started = CLOCK()
    try:
        payload = engine.systemone(body)
    except BackendContextExceededError as exc:
        return {"status": "context_exceeded", "wall_s": CLOCK() - started, "error": str(exc)}
    except BackendRequestError as exc:
        _raise_for_launch(exc, model)
        return {"status": "error", "wall_s": CLOCK() - started, "error": str(exc)}
    except BackendError as exc:
        raise ModelStoppedError(f"modèle {model.id} : serveur injoignable ({exc})") from None
    wall = CLOCK() - started
    fields: dict[str, Any] = {
        "wall_s": wall,
        "tokens": {"input": usage_tokens(payload, DIALECT_TYPESAFE)[0]},
        "model_reported": model_reported(payload),
    }
    try:
        fields["answers"] = read_answers(payload, line.item, line.question_ids)
    except DecisionResponseError as exc:
        fields.update(status="error", error=f"réponse illisible ({exc})")
    return fields


def _raise_for_launch(exc: BackendRequestError, model: dc.DecisionModel) -> None:
    if exc.status_code == 501 and model.engine == "systemone":
        raise DecideConfigError(f"modèle {model.id} : {METADATA_HINT}") from None
    if exc.status_code in LAUNCH_STATUSES:
        raise ModelStoppedError(
            f"modèle {model.id} : requête refusée (statut {exc.status_code}) ; vérifier le "
            "modèle et le point d'accès"
        ) from None


def slm_line(engine: Engine, line: dc.PlannedLine, model: dc.DecisionModel) -> dict[str, Any]:
    """Champs variables d'une ligne ``slm_probs`` : un appel d'un jeton par question ; ``wall_s``
    est la somme des appels. Sans ``logprobs`` dans la réponse (``BackendCapabilityError``) : code
    2, aucune ligne (erreur du banc ou du service, jamais un échec du modèle)."""
    elapsed = 0.0

    def call(messages: list[dict[str, str]]) -> list[tuple[str, float]]:
        nonlocal elapsed
        started = CLOCK()
        try:
            return engine.option_logprobs(_request_name(model), messages)
        finally:
            elapsed += CLOCK() - started

    answers: dict[str, Any] = {}
    try:
        for qid in line.question_ids:
            answers[qid] = slm_probs.answer_question(call, line.item, qid)
    except BackendCapabilityError as exc:
        raise DecideConfigError(f"modèle {model.id} : {exc}") from None
    except BackendContextExceededError as exc:
        return {"status": "context_exceeded", "wall_s": elapsed, "error": str(exc)}
    except BackendRequestError as exc:
        _raise_for_launch(exc, model)
        return {"status": "error", "wall_s": elapsed, "error": str(exc)}
    except BackendError as exc:
        raise ModelStoppedError(f"modèle {model.id} : serveur injoignable ({exc})") from None
    return {"answers": answers, "wall_s": elapsed, "tokens": {"input": None}}


def warm_up(engine: Engine, line: dc.PlannedLine, model: dc.DecisionModel) -> None:
    """Requête de chauffe non comptée (réponse jetée) : 501 → code 2, panne → arrêt du modèle.
    Un modèle ``slm_probs`` sans ``logprobs``, ou dont la requête d'un jeton est refusée (4xx ou
    501 : service qui n'accepte pas ``logprobs``), s'arrête ici en code 2 (aucune ligne) : toutes
    ses lignes seraient sinon des ``error``."""
    try:
        if model.engine == "slm_probs":
            qid = line.question_ids[0]
            engine.option_logprobs(_request_name(model), slm_probs.build_messages(line.item, qid))
        else:
            question_ids = tuple(sorted(line.item["questions"], key=lambda q: int(q[1:])))
            body = build_body(
                line.item, question_ids, model=_request_name(model), dialect=DIALECT_TYPESAFE
            )
            engine.systemone(body)
    except BackendCapabilityError as exc:
        raise DecideConfigError(f"modèle {model.id} : {exc}") from None
    except BackendRequestError as exc:
        _raise_for_launch(exc, model)
        code = exc.status_code
        refused = code is not None and (400 <= code < 500 or code == 501)
        if (
            model.engine == "slm_probs"
            and refused
            and not isinstance(exc, BackendContextExceededError)  # item trop long, pas le service
        ):
            raise DecideConfigError(
                f"modèle {model.id} : requête logprobs refusée à la chauffe ({exc})"
            ) from None
        logger.warning("Chauffe de %s refusée (%s) : sans effet sur les lignes", model.id, exc)
    except BackendError as exc:
        raise ModelStoppedError(
            f"modèle {model.id} : serveur injoignable à la chauffe ({exc})"
        ) from None


def hosted_line(
    decider: GeminiDecider, line: dc.PlannedLine, model: dc.DecisionModel
) -> dict[str, Any]:
    body = build_body(
        line.item, line.question_ids, model=_request_name(model), dialect=DIALECT_GEMINI
    )
    started = CLOCK()
    result = decider.decide(body)  # CostCapReachedError, HostedError : arrêt du modèle
    fields: dict[str, Any] = {
        "status": result.status,
        "wall_s": CLOCK() - started,
        "tokens": {"input": result.input_tokens},
        "cost_usd": result.cost_usd,
        "error": result.error,
    }
    if result.payload is not None:
        fields["model_reported"] = model_reported(result.payload)
        try:
            fields["answers"] = read_answers(result.payload, line.item, line.question_ids)
        except DecisionResponseError as exc:
            fields.update(status="error", error=f"réponse illisible ({exc})")
    return fields


# --- Passes ---------------------------------------------------------------------------------


class Runner:
    """État d'un lancement : écrivains, drapeau d'arrêt, lignes existantes."""

    def __init__(
        self,
        campaign: dc.DecisionCampaign,
        manifest_hash: str,
        writer: JsonlAppender,
        memories: JsonlAppender,
        stop: StopFlag,
        existing: Sequence[Mapping[str, Any]],
    ) -> None:
        self.campaign = campaign
        self.manifest_hash = manifest_hash
        self.writer = writer
        self.memories = memories
        self.stop = stop
        self.statuses: dict[str, str] = {r["key"]: r.get("status", "") for r in existing}
        self.costs: Counter[str] = Counter()
        for record in existing:
            if isinstance(record.get("cost_usd"), (int, float)):
                self.costs[record["model"]] += record["cost_usd"]

    def write(self, line: dc.PlannedLine, model: dc.DecisionModel, fields: Mapping) -> None:
        record = _record(line, model, self.manifest_hash, self.campaign.id)
        record.update(fields)
        record["wall_s"] = round(max(float(record["wall_s"]), 0.0), 6)
        record["created_at"] = utc_now()
        if record["status"] != "ok":
            record["answers"] = {}
        validate_decision(record)
        self.writer.append(record)
        self.statuses[line.key] = record["status"]
        if "cost_usd" in record:
            self.costs[line.model] += record["cost_usd"]

    def check_errors(self, p: dc.Pass, errors: int) -> None:
        if errors > ERROR_RATE_MAX * len(p.lines):
            raise ModelStoppedError(
                f"modèle {p.model.id} ({p.device}) : {errors} ligne(s) error sur "
                f"{len(p.lines)} prévues, au-delà de 1 % : arrêt du modèle"
            )

    def run_lines(
        self,
        p: dc.Pass,
        pending: Sequence[dc.PlannedLine],
        produce: Callable[[dc.PlannedLine], Mapping[str, Any]],
    ) -> bool:
        """Écrit les lignes ; ``False`` sur arrêt demandé (lu entre deux lignes). Les lignes
        ``error`` de la passe sont comptées une fois puis tenues à jour (pas de parcours de la
        passe à chaque ligne)."""
        errors = sum(1 for line in p.lines if self.statuses.get(line.key) == "error")
        for line in pending:
            if self.stop.should_stop():
                return False
            self.write(line, p.model, produce(line))
            errors += self.statuses[line.key] == "error"
            self.check_errors(p, errors)
        return True

    def run_local(self, p: dc.Pass, pending: Sequence[dc.PlannedLine], ctx: dict) -> bool:
        if p.model.backend == "llamacpp" and p.model.id not in ctx["weights_checked"]:
            check_weights(p.model)
            ctx["weights_checked"].add(p.model.id)
        sampler = memory.MemorySampler(make_memory_probe())
        sampler.baseline()
        version = None
        try:
            with local_engine(self.campaign, p.model, p.device, ctx) as (engine, version):
                sampler.start()
                warm_up(engine, pending[0], p.model)
                produce = slm_line if p.model.engine == "slm_probs" else local_line
                return self.run_lines(p, pending, lambda line: produce(engine, line, p.model))
        except BackendError as exc:
            raise ModelStoppedError(f"modèle {p.model.id} ({p.device}) : {exc}") from None
        finally:
            sampler.stop()
            self.write_memory(p, sampler.summary(), version)

    def write_memory(self, p: dc.Pass, summary: Mapping[str, Any], version: str | None) -> None:
        number = 0
        while f"{self.campaign.id}|{p.line_model}|{p.device}|{number}" in self.memories:
            number += 1
        self.memories.append(
            {
                "schema": MEMORY_SCHEMA_ID,
                "key": f"{self.campaign.id}|{p.line_model}|{p.device}|{number}",
                "manifest": self.manifest_hash,
                "campaign": self.campaign.id,
                "model": p.line_model,
                "device": p.device,
                "server_version": version,
                **summary,
                "created_at": utc_now(),
            }
        )

    def run_hosted(self, p: dc.Pass, pending: Sequence[dc.PlannedLine], key: str) -> bool:
        options = p.model.options
        spent = sum(self.costs[name] for name in (p.model.id, *p.model.replay_ids()))
        decider = GeminiDecider(
            model=p.model.id,
            api_key=key,
            prices=options["prices"],
            max_cost_usd=float(options["max_cost_usd"]),
            spent_usd=spent,
            chars_per_token=float(options["chars_per_token"]),
            max_attempts=int(options["max_attempts"]),
            retry_wait_s=float(options["retry_wait_s"]),
            timeout_s=float(options["timeout_s"]),
            endpoint=options["endpoint"],
            transport=make_hosted_transport(),
            sleep=SLEEP,
        )
        try:
            return self.run_lines(p, pending, lambda line: hosted_line(decider, line, p.model))
        except CostCapReachedError as exc:
            raise ModelStoppedError(str(exc)) from None
        except HostedError as exc:
            raise ModelStoppedError(str(exc)) from None
        finally:
            decider.close()
            logger.info(
                "Gemini %s : coût cumulé %.6f $ (plafond %.4f $)",
                p.model.id,
                decider.spent_usd,
                decider.max_cost_usd,
            )


def _main_lines_done(runner: Runner, items: Sequence[Mapping[str, Any]]) -> bool:
    """Toutes les lignes hors rejeu de la campagne sont écrites (rejeu de fin permis)."""
    return all(
        line.key in runner.writer
        for p in dc.plan(runner.campaign, items)
        if not p.replay
        for line in p.lines
    )


def decide(campaign_id: str, model_id: str | None = None) -> int:
    """Lance ou reprend la campagne ; rend le code de sortie (voir la docstring du module)."""
    campaign = dc.load_decision_campaign(campaign_id)
    selected = [campaign.model(model_id)] if model_id else list(campaign.models)
    items = dc.load_items(campaign.set_id)
    keys = api_keys(selected)
    local = any(not model.hosted for model in selected)
    has_ollama = any(model.backend == "ollama" for model in campaign.models)
    stopped: list[str] = []
    with contextlib.ExitStack() as stack:
        if local:
            stack.enter_context(FileLock(paths.machine_lock_path()))
        folder = dc.decision_dir(campaign_id)
        folder.mkdir(parents=True, exist_ok=True)
        lock = stack.enter_context(FileLock(dc.lock_path(campaign_id)))
        setup_logging(COMMAND, dc.log_path(campaign_id))
        logger.info(
            "Lancement de decide : campagne %s, jeu %s, %d item(s), modèle(s) %s",
            campaign_id,
            campaign.set_id,
            len(items),
            ", ".join(model.id for model in selected),
        )
        manifest_file = dc.manifest_path(campaign_id)
        if has_ollama and not local and manifest_file.exists():
            # Gemini seul : ni serveur local ni machine.lock ; version et digest d'Ollama relus
            # au manifeste (le blocking reste comparé avant toute ligne).
            client = None
            resolved = resolved_from_manifest(campaign, manifest_file)
        else:
            client = ollama_client(campaign) if has_ollama else None
            if client is not None:
                stack.callback(client.close)
            resolved = resolve_models(campaign, client)
        gpu_result = check_gpu(campaign, client) if local else None
        passes = dc.plan(campaign, items, selected)
        manifest = dc.build_manifest(
            campaign,
            items,
            resolved,
            {
                "created_at": utc_now(),
                "lines_expected": {
                    m.id: sum(len(p.lines) for p in dc.plan(campaign, items, [m]))
                    for m in campaign.models
                },
                "gpu_check": gpu_result,
            },
        )
        existing_manifest = ensure_manifest(manifest_file, manifest)
        manifest_hash = sha256_hex(existing_manifest["blocking"])
        stack.enter_context(keep_awake())
        stop = stack.enter_context(StopFlag(dc.stop_path(campaign_id)))
        writer = stack.enter_context(open_for_append(dc.decisions_path(campaign_id), lock))
        memories = stack.enter_context(open_for_append(dc.memory_path(campaign_id), lock))
        runner = Runner(
            campaign,
            manifest_hash,
            writer,
            memories,
            stop,
            list(iter_jsonl(dc.decisions_path(campaign_id))),
        )
        ctx: dict[str, Any] = {"ollama": client, "resolved": resolved, "weights_checked": set()}
        for p in passes:
            if stop.should_stop():
                break
            if p.model.id in stopped:
                continue
            pending = [line for line in p.lines if line.key not in writer]
            logger.info(
                "Passe %s (%s) : %d ligne(s) faite(s), %d à faire",
                p.line_model,
                p.device,
                len(p.lines) - len(pending),
                len(pending),
            )
            if not pending:
                continue
            if p.line_model.endswith(dc.REPLAY_SUFFIXES[1]) and not _main_lines_done(runner, items):
                logger.info("Rejeu de fin de %s reporté : campagne incomplète", p.model.id)
                continue
            try:
                if p.model.hosted:
                    completed = runner.run_hosted(p, pending, keys[p.model.id])
                else:
                    completed = runner.run_local(p, pending, ctx)
            except ModelStoppedError as exc:
                logger.error("Arrêt du modèle %s : %s", p.model.id, exc)
                stopped.append(p.model.id)
                continue
            if not completed:
                break
        counts = Counter(runner.statuses.values())
        logger.info(
            "Lignes de la campagne : %s",
            ", ".join(f"{name} {n}" for name, n in sorted(counts.items())) or "aucune",
        )
    if stopped:
        logger.error("Modèle(s) arrêté(s) : %s", ", ".join(stopped))
        return 1
    return 0


def probe(campaign_id: str, model_id: str | None) -> int:
    """Sonde ``decide --probe --model <id>`` : un modèle ``slm_probs`` rend-il ses ``logprobs`` ?
    Item inventé fixe (``slm_probs.PROBE_ITEM``), premier appareil du modèle, deux appels (le
    premier charge le modèle, le second est chronométré). Rien n'est écrit dans la campagne
    (ni manifeste ni ligne ni journal : ceux des serveurs vont sous ``decision-probes/<c>/``) ;
    ``machine.lock`` est pris. Codes : 0 (rendus), 2 (non rendus ou
    configuration invalide), 1 (serveur injoignable). Le rapport va sur la sortie standard."""
    if not model_id:
        raise DecideConfigError("--probe exige --model <id>")
    campaign = dc.load_decision_campaign(campaign_id)
    model = campaign.model(model_id)
    if model.engine != "slm_probs":
        raise DecideConfigError(f"modèle {model.id} : la sonde ne vaut que pour engine slm_probs")
    device = model.devices[0]
    with contextlib.ExitStack() as stack:
        stack.enter_context(FileLock(paths.machine_lock_path()))
        client = ollama_client(campaign) if model.backend == "ollama" else None
        if client is not None:
            stack.callback(client.close)
        resolved = resolve_models(campaign, client, [model])
        if device == "gpu":
            check_gpu(campaign, client)
        if model.backend == "llamacpp":
            check_weights(model)
        ctx: dict[str, Any] = {
            "ollama": client,
            "resolved": resolved,
            "weights_checked": set(),
            "server_dir": dc.probe_dir(campaign.id),  # jamais le dossier de la campagne
        }
        messages = slm_probs.build_messages(slm_probs.PROBE_ITEM, "q1")
        question = slm_probs.PROBE_ITEM["questions"]["q1"]
        head = f"Sonde slm_probs : modèle {model.id} ({model.backend}, {device})"
        with local_engine(campaign, model, device, ctx) as (engine, version):
            try:
                engine.option_logprobs(_request_name(model), messages)  # charge le modèle
                started = CLOCK()
                top = engine.option_logprobs(_request_name(model), messages)
                wall = CLOCK() - started
            except BackendCapabilityError as exc:
                print(f"{head}, {version}\n  logprobs : NON rendus ({exc})")
                return 2
            except BackendError as exc:
                raise DecideError(f"modèle {model.id} : sonde en échec ({exc})") from None
    probabilities, mass = slm_probs.read_probabilities(question, top)
    print(
        f"{head}, {version}\n"
        f"  logprobs : rendus ({len(top)} jetons candidats)\n"
        f"  label_mass : {mass:.4f}\n"
        "  probabilités : "
        + ", ".join(f"{key} {value:.4f}" for key, value in probabilities.items())
        + f"\n  durée : {wall:.3f} s (second appel, modèle chargé)"
    )
    return 0


# --- CLI ------------------------------------------------------------------------------------


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--campaign", required=True, help="campagne de décision (kind: decision)")
    parser.add_argument("--model", default=None, help="un seul modèle de la campagne")
    parser.add_argument(
        "--probe",
        action="store_true",
        help="sonde d'un modèle slm_probs (--model obligatoire) : logprobs rendus ou non, "
        "label_mass et durée ; n'écrit rien dans la campagne",
    )


def _run(args: argparse.Namespace) -> int:
    setup_logging(COMMAND, None)  # console seule jusqu'à la prise des verrous
    try:
        paths.check_id(args.campaign, "campagne")
        paths.require_data_root()
    except ValueError as exc:
        logger.error("Lancement refusé : %s", exc)
        return 2
    try:
        if args.probe:
            return probe(args.campaign, args.model)
        return decide(args.campaign, args.model)
    except (ConfigError, DecideConfigError) as exc:
        logger.error("Lancement refusé : %s", exc)
        return 2
    except (LockBusyError, ManifestMismatchError, JsonlReadError, DecideError) as exc:
        logger.error("Lancement impossible : %s", exc)
        return 1


DECIDE = (
    COMMAND,
    "Décider (moteurs systemone : Ollama, llama.cpp, Gemini ; slm_probs : probabilités "
    "d'options des SLM) sur un jeu de décision, reprenable (decision-campaigns/<c>/) ; "
    "--probe : sonde d'un modèle slm_probs",
    _configure,
    _run,
)
