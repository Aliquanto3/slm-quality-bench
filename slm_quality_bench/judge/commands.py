"""Sous-commande ``judge --campaign <c> --judge <id> [--max-cost-usd X]`` (CAP-5, AD-2, AD-8,
AD-12, AD-13, AD-15, AD-16) : seule à écrire ``campaigns/<c>/judgment-<id>/``.

Étapes : juge lu dans ``judges.yaml`` ; entrées (manifeste de génération, ``generation.jsonl``,
jeu), refusées tant que ``generation.lock`` de la campagne est tenu (génération en cours ; sonde
prise puis relâchée aussitôt) ; unités = critères des réponses de rédaction au statut ``ok`` ;
juge cloud : refus de toute question privée avant tout envoi ; juge local seulement :
``machine.lock`` (AD-12 : le juge cloud ne le prend pas, il peut juger une campagne finie pendant
la génération d'une autre), puis ``/api/ps`` d'Ollama (un modèle chargé autre que le juge refuse
le lancement, Ollama injoignable n'est qu'un avertissement) ; ``judgment.lock`` ; manifeste
``phase = judgment`` écrit ou comparé (seul ``informative.refusals``, compteur des refus du
modèle, y est mis à jour en fin de lancement s'il change) ;
``keep_awake()`` ; ``StopFlag(judgment-<id>/STOP)`` lu entre deux unités ; boucle du juge ;
à toute sortie d'un juge local, ``keep_alive: 0`` sur Ollama (``unload_after``, au mieux).

Juge local ``server: llamacpp`` (piste décision, story F) : après ``machine.lock``, contrôles
Ollama (au mieux) et GPU avant le lancement, sha256 du GGUF contre ``weights_sha256``, puis
``llama-server`` lancé par le banc (``llamacpp/judge_server.py``) et arrêté à toute sortie ;
sonde ``/v1/systemone`` (requête fixe, statut 501 : code 2) avant d'écrire le manifeste ;
``blocking.judge.endpoint`` vaut ``LLAMACPP_ENDPOINT`` (sans port : il change à chaque lancement).

Codes de sortie :
- 0 : jugement complet, ou arrêt propre (Ctrl+C, ``STOP``) ;
- 1 : entrées incohérentes, génération de la campagne en cours, verrou occupé, modèle de
  génération chargé, manifeste différent à la reprise, question privée pour un juge cloud,
  service en panne après ``max_attempts`` essais, lot refusé par l'API (dont l'erreur 400 de
  conservation des données d'Opus 5.6, sans réessai) ;
- 2 : configuration invalide (``judges.yaml``, juge inconnu, ``endpoint`` nul, URL locale non
  locale, point d'accès local pour un juge non local, clé d'API absente de l'environnement,
  ``--max-cost-usd`` manquant pour un juge cloud, sha256 du GGUF d'un juge ``llamacpp`` différent
  de ``weights_sha256``, statut 501 d'un ``llama-server`` : GGUF sans ``decision.type``) : aucun
  verdict n'est écrit ;
- 3 : plafond ``--max-cost-usd`` atteint avant un envoi (reprenable).

Journal ``campaigns/<c>/log-judge.log`` (après la prise des verrous ; console seule avant) :
identifiants, statuts, comptes et coûts, jamais de texte de question ni de réponse.
"""

from __future__ import annotations

import argparse
import contextlib
import ipaddress
import logging
import math
import os
import time
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from ..common import config, gpu, paths
from ..common.backend import BackendError
from ..common.jsonl import JsonlReadError, open_for_append, read_jsonl
from ..common.keepawake import keep_awake
from ..common.locks import FileLock, LockBusyError
from ..common.logs import setup_logging
from ..common.manifest import (
    ManifestMismatchError,
    blocking_hash,
    build_manifest,
    collect_informative,
    ensure_manifest,
    update_informative,
)
from ..common.schemas import LegacyCampaignError
from ..common.stop import StopFlag
from ..llamacpp import client as llamacpp_client
from ..llamacpp.judge_server import JudgeLlamaServer
from ..ollama.client import OllamaClient, OllamaError, check_local_base_url
from .base import (
    CostCapError,
    Judge,
    JudgeError,
    JudgeInputError,
    JudgeLaunchError,
    PrivateQuestionError,
    Session,
)
from .pricing import Budget
from .prompt import prompt_template_hash
from .systemone import DecisionMetadataError
from .units import Unit, load_inputs

logger = logging.getLogger(__name__)

COMMAND = "judge"

# Points d'injection des tests (faux serveurs, faux clients, attente sans horloge réelle).
SLEEP: Callable[[float], None] = time.sleep


def make_transport() -> Any:
    """Transport ``httpx2`` du juge ``/v1/systemone`` et d'Ollama (``None`` : réseau réel)."""
    return None


def make_ollama_client(base_url: str) -> OllamaClient:
    return OllamaClient(base_url, transport=make_transport(), connect_timeout_s=5.0)


# ``blocking.judge.endpoint`` d'un juge ``server: llamacpp`` : fixe et sans port (le port change à
# chaque lancement et ne doit pas bloquer la reprise ; ``qb.manifest/1`` exige une chaîne).
LLAMACPP_ENDPOINT = "llama-server://127.0.0.1"


def make_server_process_factory() -> llamacpp_client.ProcessFactory:
    """Fabrique de processus de ``llama-server`` du juge ``llamacpp`` (point d'injection)."""
    return llamacpp_client.popen_process_factory


def make_server_port() -> int:
    """Port local libre de ``llama-server`` (point d'injection)."""
    return llamacpp_client.free_port()


def make_anthropic_client(judge: config.JudgeConfig, api_key: str) -> Any:
    from .haiku import make_client

    return make_client(judge, api_key)


def make_openai_client(judge: config.JudgeConfig, api_key: str) -> Any:
    from .mimo import make_client

    return make_client(judge, api_key)


class JudgeConfigError(JudgeError):
    """Lancement refusé par la configuration ou l'environnement : code 2, rien n'est écrit."""


def resolve_judge(judge_id: str) -> config.JudgeConfig:
    judges = config.load_judges(paths.judges_config_path())
    if judge_id not in judges:
        raise JudgeConfigError(f"juge inconnu {judge_id!r} (connus : {sorted(judges)})")
    judge = judges[judge_id]
    if judge.server == "llamacpp":
        # Le banc lance llama-server sur un port libre : ni endpoint ni URL d'Ollama à contrôler.
        return judge
    if judge.endpoint is None:
        raise JudgeConfigError(
            f"juge {judge_id} : endpoint nul dans judges.yaml (point d'accès à renseigner)"
        )
    if judge.local:
        try:
            check_local_base_url(judge.endpoint)
            check_local_base_url(judge.options["ollama_url"])
        except ValueError as exc:
            raise JudgeConfigError(f"juge {judge_id} : {exc}") from None
    elif not judge.endpoint.startswith("https://"):
        raise JudgeConfigError(f"juge {judge_id} : point d'accès hébergé en https attendu")
    elif _loopback(judge.endpoint):
        # AD-12 : un juge non local ne prend pas machine.lock ; servi par la machine, il
        # occuperait le GPU pendant une génération.
        raise JudgeConfigError(
            f"juge {judge_id} : point d'accès local pour un juge non local (local: true attendu)"
        )
    return judge


def _loopback(url: str) -> bool:
    host = urlsplit(url).hostname or ""
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def check_generation_finished(campaign: str) -> None:
    """``JudgeLaunchError`` si ``generate`` tient ``generation.lock`` de la campagne : son
    ``generation.jsonl`` est en cours d'écriture. Sonde non bloquante, relâchée aussitôt (le juge
    ne retient pas ce verrou)."""
    lock_path = paths.generation_lock_path(campaign)
    if not lock_path.exists():
        return
    try:
        with FileLock(lock_path):
            pass
    except LockBusyError as exc:
        raise JudgeLaunchError(
            f"génération en cours sur la campagne {campaign} ({exc}) : juger une fois finie"
        ) from None


def api_key(judge: config.JudgeConfig) -> str | None:
    """Clé d'API lue dans ``os.environ`` (nom donné par ``api_key_env``), jamais écrite."""
    name = judge.options.get("api_key_env")
    if judge.local or name is None:
        return None
    value = os.environ.get(name, "").strip()
    if not value:
        raise JudgeConfigError(f"juge {judge.id} : variable d'environnement {name} absente ou vide")
    return value


def build_judge(judge: config.JudgeConfig, key: str | None, base_url: str | None = None) -> Judge:
    if judge.kind == "systemone":
        if judge.api == "gemini":
            from .systemone import SystemOneJudge

            return SystemOneJudge(judge, SLEEP, api_key=key, transport=make_transport())
        if judge.local:
            from .systemone import SystemOneJudge

            return SystemOneJudge(judge, SLEEP, transport=make_transport(), base_url=base_url)
        from .decider import DeciderJudge

        return DeciderJudge(judge, SLEEP, api_key=key, transport=make_transport())
    if judge.kind == "anthropic_batch":
        from .haiku import HaikuJudge

        return HaikuJudge(judge, SLEEP, make_anthropic_client(judge, key or ""))
    from .mimo import MimoJudge

    return MimoJudge(judge, SLEEP, make_openai_client(judge, key or ""))


def check_private(judge: config.JudgeConfig, units: list[Unit]) -> None:
    """Juge cloud : ``PrivateQuestionError`` avant tout envoi si une unité est privée."""
    if not judge.cloud:
        return
    private = sorted({unit.question_id for unit in units if unit.private})
    if private:
        raise PrivateQuestionError(
            f"juge cloud {judge.id} : {len(private)} question(s) privée(s) parmi les unités "
            f"(première : {private[0]}) ; rien n'est envoyé (AD-15)"
        )


def _same_model(loaded: str, model: str) -> bool:
    def normalized(name: str) -> str:
        return name if ":" in name else f"{name}:latest"

    return normalized(loaded) == normalized(model)


def check_loaded_models(judge: config.JudgeConfig, client: OllamaClient) -> None:
    """Juge local : refuse le lancement si ``/api/ps`` liste un modèle autre que le juge ;
    avec ``server: llamacpp``, tout modèle chargé dans Ollama refuse (VRAM pour le banc)."""
    try:
        loaded = client.ps()
    except OllamaError as exc:
        logger.warning(
            "Ollama injoignable sur %s (%s) : contrôle des modèles chargés impossible, "
            "lancement permis",
            judge.options["ollama_url"],
            exc,
        )
        return
    names = [str(entry.get("name") or entry.get("model") or "") for entry in loaded]
    names = [name for name in names if name]
    others = sorted(
        name for name in names if judge.server == "llamacpp" or not _same_model(name, judge.model)
    )
    if others:
        raise JudgeLaunchError(
            f"modèle(s) chargé(s) dans Ollama autre(s) que le juge {judge.model} : "
            f"{', '.join(others)} (VRAM de 8 Go) ; les décharger avant le jugement"
        )


def check_judge_gpu(campaign: str, client: OllamaClient) -> dict[str, Any]:
    """Juge local : contrôle du GPU (``nvidia-smi``, AD-13), réglé par ``gpu_check`` de la
    configuration de la campagne (valeurs par défaut si le fichier est absent) ; refuse avec
    ``JudgeLaunchError`` si un processus autre qu'Ollama occupe le GPU (``/api/ps`` illisible :
    seule la règle des processus s'applique, comme pour ``generate``)."""
    config_path = paths.campaign_config_path(campaign)
    settings = (
        config.load_campaign(config_path).gpu_check
        if config_path.exists()
        else gpu.GpuCheckSettings()
    )
    if not settings.enabled:
        return gpu.check_gpu(settings, None)
    loaded: list[str] | None
    try:
        names = [str(entry.get("name") or entry.get("model") or "") for entry in client.ps()]
    except OllamaError as exc:
        logger.warning("/api/ps illisible (%s) : seule la règle des processus GPU s'applique", exc)
        loaded = None
    else:
        loaded = [name for name in names if name]
    try:
        return gpu.check_gpu(settings, loaded)
    except gpu.GpuCheckError as exc:
        raise JudgeLaunchError(str(exc)) from None


def unload_local_judge(judge: config.JudgeConfig, client: OllamaClient) -> None:
    """``keep_alive: 0`` sur le modèle du juge local, au mieux (jamais une erreur)."""
    try:
        client.unload(judge.model)
    except OllamaError as exc:
        logger.warning("Déchargement de %s impossible (%s)", judge.model, exc)
    else:
        logger.info("Modèle du juge %s déchargé (keep_alive: 0)", judge.model)


def local_server_version(judge: config.JudgeConfig, client: OllamaClient) -> str:
    """Juge local : version servie, lue au lancement (``ollama-<version>`` par ``/api/version``)
    et figée dans ``blocking.judge.server_version`` du manifeste (une autre version refuse la
    reprise). ``server_version`` de ``judges.yaml``, s'il est renseigné, doit lui être égal.
    ``JudgeLaunchError`` si la version est illisible : le juge local ne tourne pas sans Ollama."""
    try:
        served = f"ollama-{client.version()}"
    except OllamaError as exc:
        raise JudgeLaunchError(
            f"version d'Ollama illisible sur {judge.options['ollama_url']} ({exc}) : "
            "le juge local exige Ollama démarré"
        ) from None
    if judge.server_version is not None and judge.server_version != served:
        raise JudgeLaunchError(
            f"juge {judge.id} : server_version {judge.server_version} dans judges.yaml, "
            f"le serveur répond {served}"
        )
    logger.info("Juge local %s servi par %s", judge.id, served)
    return served


def check_llamacpp_weights(judge: config.JudgeConfig) -> None:
    """Juge ``llamacpp`` : ``binary`` et ``gguf`` présents, sha256 du GGUF comparé à
    ``weights_sha256`` ; écart ou fichier absent ou illisible : ``JudgeConfigError`` (code 2),
    aucun serveur lancé."""
    for key in ("binary", "gguf"):
        if not Path(judge.options[key]).is_file():
            raise JudgeConfigError(
                f"juge {judge.id} : {key} introuvable {str(judge.options[key])!r} (judges.yaml)"
            )
    gguf = Path(judge.options["gguf"])
    try:
        found = llamacpp_client.file_sha256(gguf)
    except OSError as exc:
        raise JudgeConfigError(f"juge {judge.id} : GGUF illisible {str(gguf)!r} ({exc})") from None
    if found != judge.weights_sha256:
        raise JudgeConfigError(
            f"juge {judge.id} : sha256 du GGUF {found} différent de weights_sha256 "
            f"{judge.weights_sha256} de judges.yaml"
        )


def start_llamacpp_server(
    judge: config.JudgeConfig, campaign: str, stack: contextlib.ExitStack
) -> JudgeLlamaServer:
    """Juge ``llamacpp`` : arrête un ``llama-server`` resté d'un banc tué, lance le serveur du
    juge et l'inscrit dans ``stack`` (arrêté à toute sortie : fin, arrêt propre, erreur,
    Ctrl+C). ``JudgeLaunchError`` si le serveur ne démarre pas ou n'est pas celui attendu."""
    options = judge.options
    campaign_dir = paths.campaign_dir(campaign)
    try:
        stale = llamacpp_client.stop_stale_server(campaign_dir, str(options["binary"]), SLEEP)
        if stale:
            logger.warning("%s", stale)
        server = JudgeLlamaServer(
            campaign_dir=campaign_dir,
            binary=str(options["binary"]),
            gguf=str(options["gguf"]),
            build=str(options["build"]),
            ngl=int(options["ngl"]),
            ctx=int(options["ctx"]),
            wait_s=float(options["wait_s"]),
            process_factory=make_server_process_factory(),
            transport=make_transport(),
            port_factory=make_server_port,
            sleep=SLEEP,
        )

        def stop_error(_type: object, exc: BaseException | None, _tb: object) -> bool:
            # Serveur qui ne s'arrête pas à une sortie normale : erreur du banc (code 1).
            if isinstance(exc, BackendError):
                raise JudgeLaunchError(f"juge {judge.id} : {exc}") from None
            return False

        stack.push(stop_error)
        stack.enter_context(server)
    except (BackendError, OSError) as exc:
        raise JudgeLaunchError(f"juge {judge.id} : llama-server inutilisable ({exc})") from None
    if judge.server_version is not None and judge.server_version != server.version:
        raise JudgeLaunchError(
            f"juge {judge.id} : server_version {judge.server_version} dans judges.yaml, "
            f"le serveur répond {server.version}"
        )
    logger.info("Juge local %s servi par %s (%s)", judge.id, server.version, server.base_url)
    return server


def manifest_judge(judge: config.JudgeConfig, server_version: str | None = None) -> dict[str, Any]:
    """``blocking.judge`` du manifeste (AD-8) ; ``server_version`` lu au lancement (juge local)
    l'emporte sur celui de ``judges.yaml``."""
    return {
        "id": judge.id,
        "config_hash": judge.config_hash,
        "endpoint": LLAMACPP_ENDPOINT if judge.server == "llamacpp" else judge.endpoint,
        "model": judge.model,
        "settings": dict(judge.settings),
        "prompt_template_hash": prompt_template_hash(judge.kind, judge.api, judge.rationale),
        "weights_sha256": judge.weights_sha256,
        "server_version": server_version or judge.server_version,
    }


def judge_campaign(campaign: str, judge_id: str, max_cost_usd: float | None = None) -> bool:
    """Lance ou reprend le jugement ; ``False`` après un arrêt propre (code 0 aussi)."""
    judge = resolve_judge(judge_id)
    if judge.cloud and max_cost_usd is None:
        raise JudgeConfigError(f"juge cloud {judge_id} : --max-cost-usd obligatoire")
    key = api_key(judge)
    if judge.local and judge.weights_sha256 is None:
        logger.warning(
            "Juge local %s sans weights_sha256 dans judges.yaml : le manifeste du jugement ne "
            "portera pas l'empreinte des poids (à relever à l'import, comparée à SHA256SUMS)",
            judge_id,
        )
    check_generation_finished(campaign)
    inputs = load_inputs(campaign)
    check_private(judge, inputs.units)
    logger.info(
        "Campagne %s, juge %s : %d réponse(s) de rédaction au statut ok, %d critère(s) à juger",
        campaign,
        judge_id,
        inputs.writing_lines,
        len(inputs.units),
    )

    # AD-12 : seul un juge local occupe le GPU et Ollama ; le juge cloud (peu d'appels réseau) peut
    # tourner pendant une génération, il ne prend donc pas machine.lock.
    with contextlib.ExitStack() as machine:
        if judge.local:
            machine.enter_context(FileLock(paths.machine_lock_path()))
        llamacpp = judge.local and judge.server == "llamacpp"
        ollama_url = config.OLLAMA_DEFAULT_URL if llamacpp else judge.options.get("ollama_url", "")
        ollama = make_ollama_client(ollama_url) if judge.local else None
        server: JudgeLlamaServer | None = None
        engine: Judge | None = None
        gpu_result: dict[str, Any] | None = None
        checked = False
        served: str | None = None
        try:
            if ollama is not None and llamacpp:
                # Contrôles avant tout lancement : Ollama lu au mieux (injoignable : avertissement),
                # GPU libre (AD-13), poids conformes ; le serveur est arrêté à la sortie de `machine`.
                check_loaded_models(judge, ollama)
                gpu_result = check_judge_gpu(campaign, ollama)
                check_llamacpp_weights(judge)
                server = start_llamacpp_server(judge, campaign, machine)
                served = server.version
                # Sonde avant le manifeste : un GGUF sans decision.type (501) n'écrit rien, et
                # le GGUF peut être remplacé sans bloquer la reprise.
                engine = build_judge(judge, key, server.base_url)
                try:
                    engine.probe()
                except DecisionMetadataError as exc:
                    raise JudgeConfigError(
                        f"{exc} : choisir un GGUF qui porte la métadonnée decision.type"
                    ) from None
            elif ollama is not None:
                served = local_server_version(judge, ollama)
                check_loaded_models(judge, ollama)
                gpu_result = check_judge_gpu(campaign, ollama)
                checked = True
            with FileLock(paths.judgment_lock_path(campaign, judge_id)) as judgment_lock:
                setup_logging(COMMAND, paths.log_path(campaign, COMMAND))
                logger.info(
                    "Lancement de judge : campagne %s, juge %s (%s, %s), plafond %s",
                    campaign,
                    judge_id,
                    judge.kind,
                    judge.model,
                    "aucun (local)" if max_cost_usd is None else f"{max_cost_usd:g} $",
                )
                generation = inputs.manifest["blocking"]
                judgment_path = paths.judgment_path(campaign, judge_id)
                informative = collect_informative(
                    checklist=None if gpu_result is None else {"gpu_check": gpu_result},
                    prices=(None if judge.prices is None else {"judge": judge_id, **judge.prices}),
                )
                prior_refusals = count_refusals(judgment_path)
                if prior_refusals:
                    informative["refusals"] = prior_refusals  # reprise : déjà consigné
                manifest = build_manifest(
                    phase="judgment",
                    campaign=campaign,
                    set_info=generation["set"],
                    generation=generation["generation"],
                    models_resolved=generation["models_resolved"],
                    ollama_version=generation["ollama_version"],
                    judge=manifest_judge(judge, served),
                    generation_manifest=inputs.manifest_hash,
                    # Moteur de génération (AD-19) : recopié s'il est consigné (llama.cpp).
                    backend=generation.get("backend"),
                    backend_version=generation.get("backend_version"),
                    informative=informative,
                )
                manifest_path = paths.judgment_manifest_path(campaign, judge_id)
                existing = ensure_manifest(manifest_path, manifest)
                manifest_hash = blocking_hash(existing)
                if engine is None:
                    engine = build_judge(judge, key)
                budget = Budget(max_cost_usd if judge.cloud else None)
                with (
                    keep_awake(),
                    StopFlag(paths.judgment_stop_path(campaign, judge_id)) as stop,
                    open_for_append(judgment_path, judgment_lock) as lines,
                ):
                    batches = (
                        open_for_append(paths.batches_path(campaign, judge_id), judgment_lock)
                        if judge.kind == "anthropic_batch"
                        else None
                    )
                    try:
                        schema_version = 2 if judge.rationale else 1
                        wanted = f"qb.judgment/{schema_version}"
                        if any(
                            existing_line.get("schema") != wanted
                            for existing_line in read_jsonl(lines.path)
                        ):
                            raise JudgeInputError(
                                f"judgment-{judge_id}/judgment.jsonl : lignes d'une autre version "
                                f"que {wanted} ; reprise refusée (dossier d'un autre mode du juge)"
                            )
                        session = Session(
                            judge_id=judge_id,
                            manifest_hash=manifest_hash,
                            writer=lines,
                            stop=stop,
                            budget=budget,
                            sleep=SLEEP,
                            batches=batches,
                            schema_version=schema_version,
                        )
                        pending = [unit for unit in inputs.units if unit.key not in lines]
                        logger.info(
                            "%d critère(s) déjà jugé(s), %d à juger",
                            len(inputs.units) - len(pending),
                            len(pending),
                        )
                        failed = True  # une exception en cours n'est jamais masquée
                        try:
                            completed = engine.run(pending, session)
                            failed = False
                        except DecisionMetadataError as exc:
                            if server is None:
                                raise
                            raise JudgeConfigError(
                                f"{exc} : choisir un GGUF qui porte la métadonnée decision.type"
                            ) from None
                        finally:
                            _log_summary(session, lines.path, budget)
                            try:
                                record_refusals(manifest_path, existing, lines.path)
                            except Exception as exc:
                                if not failed:
                                    raise
                                logger.warning(
                                    "Compteur de refus du manifeste non mis à jour (%s) ; "
                                    "relevé au prochain lancement",
                                    type(exc).__name__,
                                )
                    finally:
                        if batches is not None:
                            batches.close()
        finally:
            if engine is not None:
                engine.close()
            if ollama is not None:
                if checked and judge.options.get("unload_after"):
                    unload_local_judge(judge, ollama)
                ollama.close()
    if completed:
        logger.info("Campagne %s, juge %s : jugement complet", campaign, judge_id)
    else:
        logger.info(
            "Campagne %s, juge %s : arrêt propre, reprise par la même commande", campaign, judge_id
        )
    return completed


def count_refusals(path: Path) -> int | None:
    """Lignes refusées par le modèle (champ ``refusal``, story I) de ``judgment.jsonl`` ; 0 si
    le fichier est absent, ``None`` s'il est illisible (sa lecture à l'ouverture lèvera l'erreur ;
    le compteur du manifeste n'est alors pas touché)."""
    if not path.exists():
        return 0
    try:
        return sum(1 for line in read_jsonl(path) if line.get("refusal") is not None)
    except JsonlReadError:
        return None


def record_refusals(manifest_path: Path, manifest: dict[str, Any], lines_path: Path) -> None:
    """Compteur de refus du manifeste de jugement (``informative.refusals``) : réécrit seulement
    s'il change ; un dossier sans refus n'est jamais réécrit (``blocking`` inchangé)."""
    count = count_refusals(lines_path)
    if count is None or count == manifest["informative"].get("refusals", 0):
        return
    manifest.update(update_informative(manifest_path, manifest, {"refusals": count}))
    logger.info("Manifeste du jugement : %d unité(s) refusée(s) par le modèle consignée(s)", count)


def _log_summary(session: Session, path: Any, budget: Budget) -> None:
    counts: Counter[str] = Counter()
    try:
        for line in read_jsonl(path):
            if line.get("refusal") is not None:
                counts["refusal"] += 1
            counts[
                "error" if line.get("error") is not None else str(line.get("verdict")).lower()
            ] += 1
    except JsonlReadError:
        return
    logger.info(
        "Ce lancement : %d ligne(s) écrite(s) dont %d en erreur (%d refus du modèle), %.4f $ "
        "dépensés ; fichier : %d vrai(s), %d faux, %d erreur(s) dont %d refus",
        session.written,
        session.errors,
        session.refusals,
        budget.spent,
        counts["true"],
        counts["false"],
        counts["error"],
        counts["refusal"],
    )


def _positive_float(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"nombre attendu : {text!r}") from None
    if not math.isfinite(value) or value < 0:
        raise argparse.ArgumentTypeError(f"nombre fini ≥ 0 attendu : {text!r}")
    return value


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--campaign", required=True, help="identifiant de la campagne")
    parser.add_argument("--judge", required=True, help="identifiant du juge (judges.yaml)")
    parser.add_argument(
        "--max-cost-usd",
        type=_positive_float,
        default=None,
        help="plafond de dépense de ce lancement en USD (obligatoire pour un juge cloud)",
    )


def _run(args: argparse.Namespace) -> int:
    setup_logging(COMMAND, None)  # console seule jusqu'à la prise des verrous
    try:
        paths.check_id(args.campaign, "campagne")
        paths.check_id(args.judge, "juge")
        paths.require_data_root()
    except ValueError as exc:
        logger.error("Lancement refusé : %s", exc)
        return 2
    try:
        judge_campaign(args.campaign, args.judge, args.max_cost_usd)
    except (config.ConfigError, JudgeConfigError) as exc:
        logger.error("Lancement refusé, rien n'est écrit : %s", exc)
        return 2
    except LegacyCampaignError as exc:
        logger.error("Lancement refusé, rien n'est écrit : %s", exc)
        return 2
    except CostCapError as exc:
        logger.error("Arrêt sur plafond : %s", exc)
        return 3
    except (JudgeInputError, PrivateQuestionError, JudgeLaunchError, LockBusyError) as exc:
        logger.error("Lancement impossible : %s", exc)
        return 1
    except (ManifestMismatchError, JsonlReadError) as exc:
        logger.error("%s", exc)
        return 1
    except JudgeError as exc:
        logger.error("Jugement interrompu : %s", exc)
        return 1
    return 0


JUDGE = (
    COMMAND,
    "Juger la rédaction d'une campagne (un dossier judgment-<juge>/ par juge, reprenable)",
    _configure,
    _run,
)
