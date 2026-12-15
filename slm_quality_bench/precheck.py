"""Sous-commande ``precheck --campaign <c> [--replay <c>-replay] [--ollama-url <url>]`` :
contrôles d'avant campagne en lecture seule, pour ne pas découvrir après des heures de
génération qu'une étape suivante (correction, rapport du pilote) sera refusée.

Sous Ollama, elle n'écrit rien (ni verrou, ni journal, ni manifeste), n'enchaîne aucune phase
et ne lance aucun modèle : elle interroge Ollama (``/api/version``, ``/api/tags``,
``/api/show``, ``/api/ps``) et ``nvidia-smi``. Sous llama.cpp (AD-19), le préflight lance
brièvement chaque modèle (``/props``) : ``machine.lock`` est alors détenu le temps des contrôles
(refus si une génération tourne), un ``llama-server`` resté vivant de la campagne
(``llamacpp.pid``) est arrêté et journalisé avant tout lancement, et les journaux
``llamacpp-<n>.log`` des serveurs restent sous ``campaigns/<c>/``. Contrôles, tous exécutés (les refus sont listés ensemble) :

1. racine des données (``QUALITY_BENCH_DATA`` si défini, sinon ``data/quality_bench`` du
   dépôt) existante ;
2. YAML de la campagne (et du rejeu, de même jeu) valides ;
3. jeu de questions construit (``build-set``) ;
4. données NLTK de la correction (``fetch-nltk``) ;
5. fichiers de Frugal AI Workbench lus par ``pilot`` (ancien banc, catalogue) lisibles ;
6. Ollama joignable, en version attendue (``ollama_version`` du YAML de campagne, ou
   ``--ollama-version``), ou binaire de ``llama-server`` présent (version contrôlée à chaque
   lancement) ; préflight des modèles de la campagne ;
7. GPU libre (``nvidia-smi``, AD-13) ;
8. libellé public de la machine (``$QUALITY_BENCH_MACHINE``) cohérent avec le GPU lu par
   ``nvidia-smi --query-gpu=name`` (libellé hors de ``PUBLIC_MACHINES`` : contrôle sauté) ;
9. RAM disponible (mesure instantanée et minimum déjà consigné dans ``memory.jsonl``) : sous
   2 048 Mio, avertissement « RAM disponible < 2 Gio à la pointe » (jamais un refus) ;
10. liste de contrôle d'AD-13 rappelée (mises à jour, veille, ``OLLAMA_NUM_PARALLEL``).

Sous llama.cpp (story 3.4), après le préflight : par modèle, capacités et ``context_length``
(``/props``, ``/v1/models``), couches sur le GPU (journal ``llamacpp-<n>.log`` du serveur de
préflight, lisibles avec ``-lv 4`` seulement), débit de décodage mesuré par un appel court
(64 tokens, contexte de préflight, sans préremplissage) et durée projetée au plafond ``num_predict``
des questions du plan : estimation indicative, qui peut sous-estimer la durée réelle (contexte
plus long, préremplissage, chargement non comptés). « STOP » au-delà de 20 h n'est qu'un
avertissement : la règle des 20 h s'applique par ``STOP`` au vu de ``status`` sur les premières
lignes réelles, comme sous Ollama.

Codes de sortie : 0 (tout est prêt) ; 2 (au moins un refus, listé).
"""

from __future__ import annotations

import argparse
import logging
import os
from collections.abc import Callable, Mapping, Sequence
from contextlib import ExitStack
from typing import Any

from .common import config, gpu, manifest, memory, paths
from .common.backend import Backend, BackendError
from .common.jsonl import JsonlReadError, iter_jsonl
from .common.locks import FileLock, LockBusyError
from .common.logs import setup_logging
from .generation import commands as generation
from .generation.backend import backend_name
from .generation.backend import expected_version as required_version
from .generation.preflight import LaunchError, check_launch
from .generation.runner import SetError, build_plan, num_predict_for
from .llamacpp import serverlog
from .llamacpp.client import PREFLIGHT_NUM_CTX
from .ollama.client import DEFAULT_BASE_URL, check_local_base_url
from .report.release import PUBLIC_MACHINES

logger = logging.getLogger(__name__)

COMMAND = "precheck"
MAX_PROJECTED_HOURS = 20.0  # plafond de durée projetée par modèle (règle bureautique)
PROBE_PROMPT = "Compte de un à vingt, en chiffres, séparés par des virgules."
PROBE_TOKENS = 64
# Version d'Ollama attendue : ``ollama_version`` du YAML de campagne (campagne-et-reprise.md),
# sauf si ``--ollama-version`` la remplace (chaîne vide : aucun contrôle de version).


def ram_available_notes(
    campaign: str,
    read_available: Callable[[], tuple[int | None, int | None]] | None = None,
) -> list[str]:
    """Informations sur la RAM disponible (règle bureautique de 2 Gio à la pointe, story 2.1,
    indépendante du moteur) : mesure instantanée de la machine, puis minimum déjà consigné dans
    ``memory.jsonl`` de la campagne. Un seuil franchi est un avertissement, pas un refus : la
    mesure instantanée dépend des programmes ouverts et la règle porte sur la pointe de la
    génération. ``read_available`` est injectable (tests) ; ``None`` :
    ``memory.read_ram_available``, résolu à l'appel (remplaçable par ``monkeypatch``)."""
    notes = []
    _, now = (read_available or memory.read_ram_available)()
    if now is None:
        notes.append("RAM disponible : mesure indisponible sur ce système")
    else:
        text = f"RAM disponible maintenant : {now} Mio"
        notes.append(
            f"{text} ({memory.RAM_AVAILABLE_WARNING})" if memory.ram_available_low(now) else text
        )
    try:
        recorded = memory.ram_available_min_of(iter_jsonl(paths.memory_path(campaign)))
    except JsonlReadError, OSError:
        recorded = None
    if recorded is not None:
        text = f"RAM disponible minimale déjà mesurée (memory.jsonl) : {recorded} Mio"
        notes.append(
            f"{text} ({memory.RAM_AVAILABLE_WARNING})"
            if memory.ram_available_low(recorded)
            else text
        )
    return notes


def _data_root_check() -> str | None:
    # Même résolution que le reste du paquet (paths.data_root) : la variable si elle est définie,
    # sinon ``data/quality_bench`` du dépôt (défaut, ignoré par git).
    try:
        paths.require_data_root()
    except ValueError as exc:
        return str(exc)
    root = paths.data_root()
    # même test que paths.data_root : une variable définie (même blanche) l'emporte
    origin = paths.DATA_ENV if os.environ.get(paths.DATA_ENV) else "défaut du dépôt"
    if not root.is_dir():
        return f"racine des données absente ({origin}) : {root}"
    logger.info("Racine des données : %s (%s)", root, origin)
    return None


def _nltk_check() -> str | None:
    from .grading import nlp  # import tardif : nltk ne se charge pas au démarrage de la CLI

    missing = nlp.missing_resources()
    if missing:
        return (
            f"données NLTK absentes de {paths.nltk_data_dir()} : {', '.join(missing)} "
            f"(lancer {nlp.FETCH_COMMAND})"
        )
    return None


def _machine_label_check() -> str | None:
    # Deux machines publiques : un libellé resté à celui de l'autre poste publierait son GPU.
    label = manifest.machine_label()
    declared = PUBLIC_MACHINES.get(label, {}).get("gpu")
    if not declared:
        return None  # libellé hors table : export-release le refusera (AD-6)
    try:
        names = gpu._nvidia_smi(["nvidia-smi", "--query-gpu=name"])
    except gpu.GpuCheckError as exc:
        return f"GPU de {label} invérifiable : {exc}"
    if declared not in names:
        return (
            f"${manifest.MACHINE_ENV} = {label} déclare {declared}, nvidia-smi lit "
            f"{', '.join(names) or 'aucun GPU'} : corriger le libellé avant generate"
        )
    return None


def _origin_check() -> str | None:
    try:
        settings = config.load_pilot_settings(paths.pilot_settings_path())
    except config.ConfigError as exc:
        return f"réglage du pilote invalide : {exc}"
    missing = [
        f"{label} ({path}; variable {env})"
        for label, path, env in (
            ("ancien banc", settings.old_bench_path, paths.OLD_BENCH_ENV),
            ("catalogue", settings.catalog_path, paths.CATALOG_ENV),
        )
        if not path.is_file()
    ]
    if missing:
        return "fichier(s) de Frugal AI Workbench lus par pilot absents : " + " ; ".join(missing)
    return None


def run_checks(
    campaign: str,
    replay: str | None,
    base_url: str,
    expected_version: str | None = None,
) -> list[str]:
    """Liste des refus (vide si tout est prêt) ; chaque contrôle réussi est journalisé.

    ``expected_version`` : ``None`` lit ``ollama_version`` du YAML de campagne ; une chaîne
    vide n'exige aucune version."""
    failures: list[str] = []

    def record(label: str, problem: str | None) -> bool:
        if problem:
            failures.append(f"{label} : {problem}")
            logger.error("REFUS  %s : %s", label, problem)
            return False
        logger.info("OK     %s", label)
        return True

    def guarded(label: str, check: Callable[[], str | None]) -> bool:
        try:
            return record(label, check())
        except (
            config.ConfigError,
            LaunchError,
            SetError,
            generation.GenerateError,
            BackendError,
            OSError,
        ) as exc:
            return record(label, str(exc))

    guarded("racine des données", _data_root_check)
    guarded("données NLTK", _nltk_check)
    guarded("fichiers de Frugal AI Workbench (pilot)", _origin_check)
    guarded("libellé de la machine cohérent avec le GPU", _machine_label_check)
    for note in ram_available_notes(campaign):
        if memory.RAM_AVAILABLE_WARNING in note:
            logger.warning("%s", note)
        else:
            logger.info("       %s", note)

    loaded = {}
    for name in (campaign, replay):
        if name is None:
            continue
        label = f"campagne {name}"

        def load(name: str = name) -> str | None:
            config_path = paths.campaign_config_path(name)
            if not config_path.exists():
                return f"configuration absente : {config_path}"
            loaded[name] = config.load_campaign(config_path)
            return None

        guarded(label, load)
    if replay is not None and campaign in loaded and replay in loaded:
        same = loaded[campaign].set_id == loaded[replay].set_id
        record("rejeu sur le même jeu", None if same else "jeux différents")
        engines = (backend_name(loaded[campaign]), backend_name(loaded[replay]))
        if engines[0] != engines[1]:
            record("rejeu sur le même moteur", f"moteurs {engines[0]} et {engines[1]}")
        elif engines[0] == config.BACKEND_OLLAMA:
            versions = (loaded[campaign].ollama_version, loaded[replay].ollama_version)
            record(
                "rejeu à la même version d'Ollama",
                (
                    None
                    if versions[0] == versions[1]
                    else f"ollama_version {versions[0]} et {versions[1]}"
                ),
            )
        else:
            versions = (required_version(loaded[campaign]), required_version(loaded[replay]))
            record(
                "rejeu à la même version de llama.cpp",
                (
                    None
                    if versions[0] == versions[1]
                    else f"backend_version {versions[0]} et {versions[1]}"
                ),
            )

    if campaign not in loaded:
        return failures
    campaign_config = loaded[campaign]
    llamacpp = campaign_config.generation.get("backend") == config.BACKEND_LLAMACPP
    if llamacpp:
        expected_version = ""  # ollama_version et --ollama-version : sans objet sous llama.cpp
    elif expected_version is None:
        expected_version = campaign_config.ollama_version
        if expected_version is None:
            logger.warning(
                "Campagne %s sans ollama_version : version d'Ollama non contrôlée", campaign
            )
    plan: dict = {}

    def set_check() -> str | None:
        nonlocal plan
        questions, tracks, _ = generation.load_set(campaign_config.set_id)
        plan = build_plan(campaign_config.generation, questions, tracks)
        return None

    if guarded(f"jeu {campaign_config.set_id} construit", set_check):
        logger.info(
            "       %d question(s) think_off, %d think_on dans la campagne",
            len(plan["think_off"]),
            len(plan["think_on"]),
        )

    with ExitStack() as stack:
        if llamacpp:
            # Le préflight lance des serveurs : une seule génération à la fois sur la machine.
            try:
                stack.enter_context(FileLock(paths.machine_lock_path()))
            except (LockBusyError, OSError) as exc:
                record("machine libre (machine.lock)", f"{exc} : génération en cours ?")
                return failures

            def leftover_check() -> str | None:
                generation.stop_leftover_server(campaign_config)  # journalisé s'il y en avait un
                return None

            if not guarded("aucun llama-server resté vivant (llamacpp.pid)", leftover_check):
                return failures
        client = generation.open_backend(campaign_config, base_url)

        def close_client() -> None:
            try:
                client.close()
            except BackendError as exc:  # llama-server sourd à l'arrêt : refus, pas de trace
                record("llama-server arrêté après les contrôles", str(exc))

        stack.callback(close_client)
        _engine_checks(client, campaign_config, plan, expected_version, guarded)
    return failures


def _engine_checks(
    client: Backend,
    campaign_config: config.CampaignConfig,
    plan: dict,
    expected_version: str | None,
    guarded: Callable[[str, Callable[[], str | None]], bool],
) -> None:
    """Moteur joignable (ou binaire présent), préflight des modèles et GPU libre."""
    if client.name == config.BACKEND_OLLAMA:

        def ollama_check() -> str | None:
            version = client.version()
            if expected_version and version != expected_version:
                return (
                    f"version {version} au lieu de {expected_version} (une seule version "
                    "pour toute la campagne ; --ollama-version pour en choisir une autre)"
                )
            return None

        label, engine_check = "Ollama joignable, version attendue", ollama_check
    else:

        def llamacpp_check() -> str | None:
            generation.engine_version(client, campaign_config)
            return None

        label, engine_check = "llama-server présent (version contrôlée au lancement)", (
            llamacpp_check
        )

    resolved: list[dict] = []

    def models_check() -> str | None:
        resolved[:] = generation.preflight(client, campaign_config.generation["models"])
        if plan:
            check_launch(resolved, plan)
        return None

    def gpu_check() -> str | None:
        generation.check_gpu_free(client, campaign_config.gpu_check)
        return None

    if guarded(label, engine_check):
        if guarded("modèles installés et pistes (préflight)", models_check) and (
            client.name == config.BACKEND_LLAMACPP
        ):
            guarded(
                "capacités, couches GPU, débit et durée projetée (llama.cpp)",
                lambda: llamacpp_report(client, campaign_config.generation, plan, resolved),
            )
        guarded("GPU libre (nvidia-smi)", gpu_check)


def projected_hours(
    generation: Mapping[str, Any], plan: Mapping[str, Any], tracks: Sequence[str], rate: float
) -> float:
    """Heures de décodage d'un modèle : plafond ``num_predict`` de chaque question de ses pistes
    divisé par le débit ``rate`` (tokens/s). Estimation indicative, pas une borne : une réponse
    plus courte que son plafond coûte moins, mais le préremplissage, le chargement et la baisse de
    débit à grand contexte ne sont pas comptés."""
    tokens = sum(
        num_predict_for(generation, track, question["usage"])
        for track in tracks
        for question in plan.get(track, ())
    )
    return tokens / rate / 3600.0


def llamacpp_report(
    client: Backend,
    generation_config: Mapping[str, Any],
    plan: Mapping[str, Any],
    resolved: Sequence[Mapping[str, Any]],
) -> str | None:
    """Capacités, contexte, couches GPU, débit et durée projetée de chaque modèle, journalisés ;
    « STOP » au-delà de ``MAX_PROJECTED_HOURS``. ``BackendError`` (appel de mesure en échec) :
    refus par ``guarded``. « STOP » n'est qu'un avertissement (estimation à 64 tokens). Jamais
    de contenu de réponse."""
    launched = getattr(client, "launch_logs", [])
    for entry in resolved:
        tag = entry["tag"]
        logger.info(
            "       %s : capacités %s, context_length %s",
            tag,
            ",".join(entry["capabilities"]),
            entry["context_length"] if entry["context_length"] is not None else "inconnu",
        )
        log = next((path for model, _, path in launched if model == tag), None)
        layers = serverlog.gpu_layers(log) if log is not None else None
        if layers is None:
            logger.warning(
                "       %s : couches sur le GPU non lisibles (journal %s ; lancer "
                "llama-server avec -lv 4, dans generation.llamacpp.extra_args)",
                tag,
                log.name if log is not None else "absent",
            )
        elif layers[0] < layers[1]:
            logger.warning(
                "       %s : %d/%d couches sur le GPU, le reste sur le CPU (débit dégradé)",
                tag,
                layers[0],
                layers[1],
            )
        else:
            logger.info("       %s : %d/%d couches sur le GPU", tag, layers[0], layers[1])
        result = client.chat(
            tag,
            [{"role": "user", "content": PROBE_PROMPT}],
            seed=0,
            num_ctx=PREFLIGHT_NUM_CTX,
            num_predict=PROBE_TOKENS,
            capabilities=entry["capabilities"],
        )
        client.unload(tag)
        eval_s = result.durations_ns.get("eval", 0) / 1e9
        if result.eval_count <= 0 or eval_s <= 0:
            logger.warning("       %s : débit non mesuré (aucun token décodé)", tag)
            continue
        rate = result.eval_count / eval_s
        if not any(plan.get(track) for track in entry["tracks"]):
            logger.info("       %s : débit %.1f tok/s, durée non projetée (plan vide)", tag, rate)
            continue
        hours = projected_hours(generation_config, plan, entry["tracks"], rate)
        text = (
            f"{tag} : débit {rate:.1f} tok/s, durée projetée {hours:.1f} h (estimation "
            "indicative, à confirmer par status sur les premières lignes)"
        )
        if hours > MAX_PROJECTED_HOURS:
            logger.warning(
                "       STOP %s : au-delà de %g h ; avertissement, arrêt décidé au vu de status",
                text,
                MAX_PROJECTED_HOURS,
            )
        else:
            logger.info("       %s", text)
    return None


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--campaign", required=True, help="identifiant de la campagne")
    parser.add_argument(
        "--replay", default=None, help="campagne de rejeu à contrôler aussi (défaut : aucune)"
    )
    parser.add_argument(
        "--ollama-url",
        default=DEFAULT_BASE_URL,
        help=f"URL locale d'Ollama (défaut : {DEFAULT_BASE_URL})",
    )
    parser.add_argument(
        "--ollama-version",
        default=None,
        help=(
            "version d'Ollama attendue (défaut : ollama_version du YAML de campagne ; "
            "chaîne vide : aucun contrôle)"
        ),
    )


def _run(args: argparse.Namespace) -> int:
    setup_logging(COMMAND, None)  # console seule : rien n'est écrit
    try:
        paths.check_id(args.campaign, "campagne")
        if args.replay is not None:
            paths.check_id(args.replay, "campagne de rejeu")
        base_url = check_local_base_url(args.ollama_url)
    except ValueError as exc:
        logger.error("Contrôle refusé : %s", exc)
        return 2
    failures = run_checks(args.campaign, args.replay, base_url, args.ollama_version)
    for reminder in generation.CHECKLIST_REMINDERS:
        logger.info("À vérifier à la main (AD-13) : %s", reminder)
    value = os.environ.get(generation.NUM_PARALLEL_ENV)
    if value not in (None, "", "1"):
        logger.warning(
            "%s=%s dans cet environnement : exiger 1 côté service",
            generation.NUM_PARALLEL_ENV,
            value,
        )
    if failures:
        logger.error("%d contrôle(s) refusé(s) : rien n'est lancé", len(failures))
        return 2
    logger.info("Tous les contrôles automatiques sont passés")
    return 0


PRECHECK = (
    COMMAND,
    "Contrôles d'avant campagne (données, NLTK, jeu, moteur, GPU) ; sous Ollama, n'écrit rien",
    _configure,
    _run,
)
