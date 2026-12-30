"""Runner du banc harnais × SLM (story 11.7, contrat-agents.md § 4, 5, 6, 7 et 8).

``agents-run --campaign <c>`` joue, modèle après modèle, chaque passage ``(harnais, modèle,
tâche, passage)`` d'une campagne d'agents, reprenable :

- YAML versionné ``slm_quality_bench/campaigns/<c>.yaml``, ``kind: agents`` (forme ci-dessous) ;
- données sous ``$QUALITY_BENCH_DATA/agent-campaigns/<c>/`` : ``manifest.json``, ``runs.jsonl``
  et ``requests.jsonl`` (seul écrivain : ce module, en ajout seul), ``log-agents-run.log``,
  ``agents-run.lock`` (verrou de la campagne) et ``STOP`` (arrêt propre, lu entre deux passages) ;
- dossiers de travail jetables sous ``$QUALITY_BENCH_AGENT_RUNS/<c>/`` (défaut
  ``C:\\tools\\harnais\\runs``), refusés dans un dépôt git : un dossier par passage, ``work/``
  (copie de ``fixture/``, dossier courant du harnais), ``config/`` (``config_dir`` neuf et vide)
  et ``harness.log`` (sorties du harnais), supprimé après l'écriture de sa ligne.

Forme du YAML :

.. code-block:: yaml

    kind: agents
    task_kind: bureau            # bureau | code
    harnesses: [temoin, pi]      # identifiants des adaptateurs
    models: ["qwen3.5:4b"]       # tags Ollama, dans l'ordre de passage
    tasks: [fichiers-01]         # facultatif : défaut, toutes les tâches du type
    passes: 3                    # facultatif (3)
    model_cap_h: 24              # facultatif (24, décision A 6)
    timeout_s: 600               # facultatif : délai des tâches sans délai propre (manifeste)
    bench_error_limit: 5         # facultatif : erreurs du banc d'affilée avant d'écarter le modèle
    watch: []                    # facultatif : dossiers de plus relevés (bloquant si non vide)
    sync: true                   # facultatif : agents-sync en fin de campagne

Ordre : modèle, puis passage (1 à ``passes``), puis tâche, puis harnais ; un modèle arrêté par
son plafond garde ainsi une couverture égale des harnais et des tâches.

Un passage : version du harnais contrôlée au lancement et avant chaque modèle
(``check_harness_versions``, outils auxiliaires épinglés par ``check_tool_versions``), dossier neuf, environnement ``_common.harness_environment`` puis
proxy piège (§ 6), harnais lancé sans shell dans un objet de tâche Windows (groupe de processus
ailleurs), délai ``timeout_s`` (celui de la tâche, sinon celui de la campagne, sinon celui du
type), arrêt de tout l'arbre, puis ``end_run`` du relais, relevés ``egress`` et
``outside_writes``, enfin vérificateur. Une requête sans réponse d'Ollama ou rendue en 5xx par
Ollama fait du passage une erreur du banc. Verdict par priorité (§ 3) : ``bench_error``, ``egress``,
``outside_write``, ``hors_delai``, puis le vérificateur ; une exception du vérificateur ou du
banc est un ``invalide``/``bench_error``, jamais un ``echec``.

``outside_writes`` : fichiers et dossiers créés, modifiés ou supprimés pendant le passage sous
les racines relevées, hors ``work/``, ``config/`` et ``harness.log`` du passage : dossier des
passages de la campagne (une écriture en ``..`` y tombe), dossiers de tâches (dépôt et racine
privée, ``__pycache__`` exclus) et dossiers ``watch`` du YAML. Une écriture par chemin absolu
ailleurs sur le disque n'est pas vue (limite déclarée dans la spec 11.7).

Plafond par modèle (A 6) : durée cumulée des passages du modèle (``wall_s``, reprises
comprises) et projection ``cumul / faits × prévus`` dès ``PROJECTION_MIN_RUNS`` passages ; au-delà
de ``model_cap_h``, le modèle est arrêté (passages restants non joués, journalisé) et la campagne
passe au suivant.
"""

from __future__ import annotations

import argparse
import logging
import os
import re
import shutil
import subprocess
import time
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..common import paths
from ..common.canonical import sha256_hex, utc_now
from ..common.config import ConfigError, read_yaml
from ..common.jsonl import JsonlAppender, open_for_append
from ..common.keepawake import keep_awake
from ..common.locks import FileLock, LockBusyError
from ..common.logs import setup_logging
from ..common.manifest import ManifestMismatchError, blocking_hash, collect_informative
from ..common.stop import StopFlag
from ..ollama.client import DEFAULT_BASE_URL, OllamaClient, OllamaError, check_local_base_url
from . import schema
from .adapters import HarnessAdapter, RunContext, discover_adapters
from .adapters._common import harness_environment
from .code_verifier import CodeEnvironmentError, check_code_environment, code_python
from .egress import EgressGuard, Snapshot, TrapProxy, snapshot_connections
from .relay import Relay, RunTally
from .tasks import TASK_FILE, TASKS_ROOT, Task, discover_tasks, tasks_hash
from .verifiers import _CREATE_SUSPENDED, _kill_tree, _remove_tree, _windows_job

logger = logging.getLogger(__name__)

COMMAND = "agents-run"
KIND = "agents"
CONTEXT_ENV = "OLLAMA_CONTEXT_LENGTH"
PROJECTION_MIN_RUNS = 6
BENCH_ERROR_LIMIT = 5
VERSION_TIMEOUT_S = 60
SERVER_ERROR = 500  # statut HTTP d'Ollama à partir duquel la requête est une erreur du banc
LOCK_NAME = "agents-run.lock"
STOP_NAME = "STOP"
LOG_NAME = "log-agents-run.log"
HARNESS_LOG = "harness.log"
WORK_DIR = "work"
CONFIG_DIR = "config"

_CONFIG_KEYS = frozenset(
    {
        "kind",
        "task_kind",
        "harnesses",
        "models",
        "tasks",
        "passes",
        "model_cap_h",
        "timeout_s",
        "bench_error_limit",
        "watch",
        "sync",
    }
)
_SLUG = re.compile(r"[^A-Za-z0-9._-]+")


class RunnerError(RuntimeError):
    """Lancement refusé ou campagne arrêtée par le banc (code de sortie 1)."""


# --- Configuration ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AgentCampaign:
    id: str
    task_kind: str
    harnesses: tuple[str, ...]
    models: tuple[str, ...]
    tasks: tuple[str, ...] | None
    passes: int = schema.PASSES
    model_cap_h: float = schema.MODEL_CAP_H
    timeout_s: int | None = None
    bench_error_limit: int = BENCH_ERROR_LIMIT
    watch: tuple[Path, ...] = ()
    sync: bool = True


def campaign_config_path(campaign: str) -> Path:
    return paths.campaign_config_path(campaign)


def _ids(raw: Any, what: str) -> tuple[str, ...]:
    if not isinstance(raw, list) or not raw:
        raise ConfigError(f"« {what} » : liste non vide attendue")
    values = tuple(raw)
    for value in values:
        if not isinstance(value, str) or not value or "|" in value:
            raise ConfigError(f"« {what} » : {value!r} invalide (texte non vide, sans « | »)")
    if len(set(values)) != len(values):
        raise ConfigError(f"« {what} » : identifiant en double")
    return values


def load_agent_campaign(campaign: str, path: Path | None = None) -> AgentCampaign:
    """Lit et valide le YAML d'une campagne d'agents ; ``ConfigError`` au premier défaut."""
    paths.check_id(campaign, "identifiant de campagne")
    path = campaign_config_path(campaign) if path is None else Path(path)
    if not path.exists():
        raise ConfigError(f"configuration de campagne absente : {path}")
    raw = read_yaml(path)
    if not isinstance(raw, Mapping) or raw.get("kind") != KIND:
        raise ConfigError(f"{path} : « kind: {KIND} » attendu")
    unknown = sorted(set(raw) - _CONFIG_KEYS)
    if unknown:
        raise ConfigError(f"{path} : clé(s) inconnue(s) {', '.join(unknown)}")
    task_kind = raw.get("task_kind")
    if task_kind not in schema.KINDS:
        raise ConfigError(f"« task_kind » : {', '.join(schema.KINDS)} attendu")
    harnesses = _ids(raw.get("harnesses"), "harnesses")
    stray = [h for h in harnesses if h not in schema.HARNESSES]
    if stray:
        raise ConfigError(f"« harnesses » : inconnu(s) {', '.join(stray)}")
    models = _ids(raw.get("models"), "models")
    tasks = _ids(raw["tasks"], "tasks") if raw.get("tasks") is not None else None
    passes = raw.get("passes", schema.PASSES)
    if not isinstance(passes, int) or isinstance(passes, bool) or not 1 <= passes <= schema.PASSES:
        raise ConfigError(f"« passes » : entier de 1 à {schema.PASSES} attendu")
    cap = raw.get("model_cap_h", schema.MODEL_CAP_H)
    if isinstance(cap, bool) or not isinstance(cap, int | float) or cap <= 0:
        raise ConfigError("« model_cap_h » : nombre d'heures positif attendu")
    timeout_s = raw.get("timeout_s")
    if timeout_s is not None and (
        not isinstance(timeout_s, int) or isinstance(timeout_s, bool) or timeout_s < 1
    ):
        raise ConfigError("« timeout_s » : entier positif attendu")
    limit = raw.get("bench_error_limit", BENCH_ERROR_LIMIT)
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
        raise ConfigError("« bench_error_limit » : entier positif attendu")
    watch = raw.get("watch") or []
    if not isinstance(watch, list) or not all(isinstance(w, str) and w for w in watch):
        raise ConfigError("« watch » : liste de chemins attendue")
    sync = raw.get("sync", True)
    if not isinstance(sync, bool):
        raise ConfigError("« sync » : vrai ou faux attendu")
    return AgentCampaign(
        id=campaign,
        task_kind=task_kind,
        harnesses=harnesses,
        models=models,
        tasks=tasks,
        passes=passes,
        model_cap_h=float(cap),
        timeout_s=timeout_s,
        bench_error_limit=limit,
        watch=tuple(Path(os.path.expandvars(w)) for w in watch),
        sync=sync,
    )


def select_tasks(cfg: AgentCampaign, available: Sequence[Task]) -> list[Task]:
    """Tâches de la campagne, triées par ``id`` ; une tâche nommée absente est refusée."""
    of_kind = {task.id: task for task in available if task.kind == cfg.task_kind}
    if cfg.tasks is None:
        if not of_kind:
            raise ConfigError(f"aucune tâche de type {cfg.task_kind}")
        return sorted(of_kind.values(), key=lambda task: task.id)
    missing = [task_id for task_id in cfg.tasks if task_id not in of_kind]
    if missing:
        raise ConfigError(f"tâche(s) introuvable(s) de type {cfg.task_kind} : {', '.join(missing)}")
    return sorted((of_kind[task_id] for task_id in cfg.tasks), key=lambda task: task.id)


def task_timeouts(cfg: AgentCampaign, tasks: Sequence[Task]) -> dict[str, int]:
    """Délai de chaque tâche : le sien s'il est écrit dans son ``task.yaml`` (il entre dans
    ``task_hash``), sinon ``timeout_s`` de la campagne (délai par défaut du type, bloquant au
    manifeste), sinon le défaut du type."""
    timeouts = {}
    for task in tasks:
        own = read_yaml(task.directory / TASK_FILE).get("timeout_s")
        if own is None and cfg.timeout_s is not None:
            timeouts[task.id] = cfg.timeout_s
        else:
            timeouts[task.id] = task.timeout_s
    return timeouts


# --- Chemins de la campagne -------------------------------------------------------------------


def lock_path(campaign: str) -> Path:
    return schema.agent_campaign_dir(campaign) / LOCK_NAME


def stop_path(campaign: str) -> Path:
    return schema.agent_campaign_dir(campaign) / STOP_NAME


def log_path(campaign: str) -> Path:
    return schema.agent_campaign_dir(campaign) / LOG_NAME


def git_repository_of(path: Path) -> Path | None:
    """Premier dossier de ``path`` ou de ses parents qui contient ``.git``, sinon ``None``."""
    path = Path(path).resolve()
    for candidate in (path, *path.parents):
        if (candidate / ".git").exists():
            return candidate
    return None


def campaign_runs_dir(campaign: str, runs_root: Path | None = None) -> Path:
    """``<racine des passages>/<c>`` ; refusé dans un dépôt git (contrat § 7)."""
    root = schema.agent_runs_root() if runs_root is None else Path(runs_root)
    repo = git_repository_of(root)
    if repo is not None:
        raise RunnerError(
            f"dossiers de travail refusés dans un dépôt git ({repo}) : régler "
            f"{schema.RUNS_ROOT_ENV} sur un dossier hors dépôt (défaut {schema.DEFAULT_RUNS_ROOT})"
        )
    return root / paths.check_id(campaign, "identifiant de campagne")


def passage_dirname(key: str) -> str:
    """Nom court et sûr du dossier d'un passage : clé assainie + 8 caractères d'empreinte."""
    slug = _SLUG.sub("_", key).strip("_")[:60]
    return f"{slug}-{sha256_hex(key)[:8]}"


# --- Relevé des écritures hors du dossier de travail ------------------------------------------


def _norm(path: Path) -> str:
    return os.path.normcase(os.path.abspath(path))


def tree_state(roots: Iterable[Path], exclude: Iterable[Path] = ()) -> dict[str, tuple[int, int]]:
    """État ``chemin → (taille, mtime_ns)`` des fichiers et dossiers sous ``roots`` (dossiers :
    taille ``-1``), hors ``exclude`` et ``__pycache__``. Une racine absente est ignorée."""
    excluded = {_norm(path) for path in exclude}
    state: dict[str, tuple[int, int]] = {}
    for root in roots:
        if not Path(root).is_dir():
            continue
        for current, dirnames, filenames in os.walk(root):
            kept = []
            for name in dirnames:
                full = os.path.join(current, name)
                if name == "__pycache__" or _norm(Path(full)) in excluded:
                    continue
                kept.append(name)
                state[os.path.abspath(full)] = (-1, 0)
            dirnames[:] = kept
            for name in filenames:
                full = os.path.join(current, name)
                if _norm(Path(full)) in excluded:
                    continue
                try:
                    info = os.stat(full)
                except OSError:
                    continue
                state[os.path.abspath(full)] = (info.st_size, info.st_mtime_ns)
    return state


def changed_paths(before: Mapping[str, tuple[int, int]], after: Mapping[str, Any]) -> list[str]:
    """Chemins créés, modifiés ou supprimés entre deux ``tree_state`` (triés)."""
    changed = {path for path, info in after.items() if before.get(path) != info}
    changed |= set(before) - set(after)
    return sorted(changed)


# --- Verdict ---------------------------------------------------------------------------------


@dataclass
class Outcome:
    """Ce que le passage a relevé, avant le verdict."""

    exit_code: int | None = None
    timed_out: bool = False
    bench_error: str | None = None
    egress: list[str] = field(default_factory=list)
    egress_startup: list[str] = field(default_factory=list)  # hôtes de démarrage : relevés seuls
    outside_writes: list[str] = field(default_factory=list)


def decide(
    outcome: Outcome, verify: Callable[[], schema.VerifierResult]
) -> tuple[str, str | None, str | None, str | None, str | None]:
    """``(verdict, near_miss, invalid_reason, detail, bench_error)`` selon la priorité du § 3 :
    ``bench_error``, ``egress``, ``outside_write``, ``hors_delai``, puis le vérificateur (joué
    seulement à ce stade ; une exception y est une erreur du banc)."""
    if outcome.bench_error is not None:
        return "invalide", None, "bench_error", None, outcome.bench_error
    if outcome.egress:
        detail = f"trafic sortant : {len(outcome.egress)} cible(s)"
        return "invalide", None, "egress", detail, None
    if outcome.outside_writes:
        detail = f"écriture hors du dossier de travail : {len(outcome.outside_writes)} chemin(s)"
        return "invalide", None, "outside_write", detail, None
    if outcome.timed_out:
        return "hors_delai", None, None, "délai dépassé : harnais et descendants arrêtés", None
    try:
        result = verify()
    except Exception as exc:  # noqa: BLE001 - erreur du banc, jamais un échec du modèle
        message = f"vérificateur en erreur : {type(exc).__name__} : {exc}"
        return "invalide", None, "bench_error", None, message[: schema.DETAIL_MAX_CHARS]
    return result.verdict, result.near_miss, None, result.detail, None


def mentions_task_paths(output: bytes, task_paths: Iterable[Path]) -> bool:
    """Le journal du harnais cite-t-il un chemin du paquet de tâches (données cachées du
    vérificateur, contrat § 3 « limite connue ») ? Comparaison sans casse, ``\\``, ``/`` et
    ``\\\\`` (JSON) confondus."""
    text = output.decode("utf-8", errors="replace").lower().replace("\\\\", "/").replace("\\", "/")
    for path in task_paths:
        needle = str(path).lower().replace("\\", "/").rstrip("/")
        if needle and needle in text:
            return True
    return False


# --- Relais : écrivain de requests.jsonl qui compte les requêtes sans réponse ----------------


class RequestSink:
    """Écrit ``requests.jsonl`` et note, par passage, les requêtes sans réponse de l'amont
    (``http_status`` nul : Ollama injoignable) et celles qu'Ollama a rendues en 5xx (panne du
    serveur ou du processus du modèle : mémoire, plantage) ; les deux sont des erreurs du banc.
    Une requête mal formée par le harnais est rendue en 4xx par Ollama : elle reste au harnais."""

    def __init__(self, appender: JsonlAppender) -> None:
        self._appender = appender
        self.unanswered: Counter[str] = Counter()
        self.server_errors: Counter[str] = Counter()

    def append(self, record: dict[str, Any]) -> None:
        if record["key"] in self._appender:
            # Passage rejoué après un arrêt brutal (processus tué) : la ligne de la tentative
            # interrompue garde la clé ; celle-ci n'est pas écrite, mais reste comptée au bilan.
            logger.warning(
                "requête %s déjà écrite (tentative interrompue) : non réécrite", record["key"]
            )
        else:
            self._appender.append(record)
        status = record.get("http_status")
        if status is None:
            self.unanswered[record.get("run_key", "")] += 1
        elif status >= SERVER_ERROR:
            self.server_errors[record.get("run_key", "")] += 1


# --- Runner ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Planned:
    harness: str
    model: str
    task: Task
    pass_no: int

    @property
    def key(self) -> str:
        return schema.run_key(self.harness, self.model, self.task.id, self.pass_no)


def plan(cfg: AgentCampaign, tasks: Sequence[Task]) -> list[Planned]:
    """Tous les passages, dans l'ordre de jeu : modèle, passage, tâche, harnais."""
    return [
        Planned(harness, model, task, pass_no)
        for model in cfg.models
        for pass_no in range(1, cfg.passes + 1)
        for task in tasks
        for harness in cfg.harnesses
    ]


def read_version(adapter: HarnessAdapter, scratch: Path) -> str:
    """Version installée du harnais, lue sous l'environnement d'un passage (profil redirigé
    sous ``scratch``, proxy piège : une vérification de mise à jour ne sort pas) ; une commande
    en échec rend un texte qui le dit."""
    with TrapProxy() as trap:
        ctx = RunContext(
            workdir=scratch / WORK_DIR,
            config_dir=scratch / CONFIG_DIR,
            relay_url="http://127.0.0.1:9",
            proxy_url=trap.url,
            model="version",
            instruction="version",
            num_ctx=schema.NUM_CTX,
            timeout_s=VERSION_TIMEOUT_S,
        )
        ctx.workdir.mkdir(parents=True, exist_ok=True)
        try:
            done = subprocess.run(
                adapter.version_command(),
                cwd=ctx.workdir,
                env={**harness_environment(adapter, ctx), **trap.env()},
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=VERSION_TIMEOUT_S,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return f"<illisible : {type(exc).__name__}>"
    try:
        return adapter.parse_version((done.stdout + done.stderr).decode("utf-8", errors="replace"))
    except ValueError as exc:
        return f"<illisible : {type(exc).__name__}>"


def expected_tool_versions(
    adapters: Mapping[str, HarnessAdapter], harnesses: Iterable[str]
) -> dict[str, str]:
    """Outils auxiliaires épinglés des harnais de la campagne (crochet facultatif
    ``tool_versions()``, ripgrep d'OpenCode) : ``<harnais>.<outil>`` → version attendue."""
    out: dict[str, str] = {}
    for harness in harnesses:
        hook = getattr(adapters[harness], "tool_versions", None)
        for tool, version in (hook() if hook is not None else {}).items():
            out[f"{harness}.{tool}"] = version
    return out


def expected_startup_hosts(
    adapters: Mapping[str, HarnessAdapter], harnesses: Iterable[str]
) -> dict[str, list[str]]:
    """Hôtes de démarrage connus des harnais de la campagne (attribut facultatif
    ``startup_hosts``, ``hôte:port``) : relevés mais non invalidants, donc bloquants au manifeste.
    """
    out: dict[str, list[str]] = {}
    for harness in harnesses:
        hosts = getattr(adapters[harness], "startup_hosts", ())
        if hosts:
            out[harness] = sorted(hosts)
    return out


def check_tool_versions(
    manifest: Mapping[str, Any], adapters: Mapping[str, HarnessAdapter], harnesses: Iterable[str]
) -> None:
    """Relit les outils auxiliaires (``read_tool_versions()``) et refuse tout écart avec
    ``blocking.tools`` (``ManifestMismatchError``) : un outil absent ou d'une autre version
    changerait la mesure sans bruit, ou ferait télécharger le harnais (``invalide/egress``)."""
    expected = manifest["blocking"].get("tools") or {}
    if not expected:
        return
    observed: dict[str, str] = {}
    for harness in harnesses:
        hook = getattr(adapters[harness], "read_tool_versions", None)
        for tool, version in (hook() if hook is not None else {}).items():
            observed[f"{harness}.{tool}"] = version
    for key, version in sorted(expected.items()):
        if observed.get(key) != version:
            raise ManifestMismatchError(f"blocking.tools[{key}]", version, observed.get(key))


class CampaignRunner:
    """Joue les passages manquants d'une campagne (verrous détenus par l'appelant)."""

    def __init__(
        self,
        *,
        cfg: AgentCampaign,
        manifest: Mapping[str, Any],
        planned: Sequence[Planned],
        adapters: Mapping[str, HarnessAdapter],
        runs: JsonlAppender,
        requests: RequestSink,
        client: OllamaClient,
        ollama_url: str,
        runs_dir: Path,
        stop: StopFlag,
        harness_versions: Mapping[str, str],
        task_roots: Sequence[Path],
        transport: Any = None,
        egress_snapshot: Snapshot = snapshot_connections,
        keep_workdirs: bool = False,
        clock: Callable[[], float] = time.monotonic,
        timeouts: Mapping[str, int] | None = None,
        version_reader: Callable[[], Mapping[str, str]] | None = None,
        code_python: Path | None = None,
    ) -> None:
        self.cfg = cfg
        self.manifest = manifest
        self.manifest_hash = blocking_hash(manifest)
        self.planned = list(planned)
        self.adapters = adapters
        self.runs = runs
        self.requests = requests
        self.client = client
        self.ollama_url = ollama_url
        self.runs_dir = runs_dir
        self.stop = stop
        self.harness_versions = dict(harness_versions)
        self.task_roots = list(task_roots)
        self.transport = transport
        self.egress_snapshot = egress_snapshot
        self.keep_workdirs = keep_workdirs
        self.clock = clock
        self.timeouts = dict(timeouts or {})
        self.version_reader = version_reader
        self.code_python = code_python  # campagne de code : interpréteur de l'environnement partagé
        self.set_aside: dict[str, str] = {}  # modèles écartés par le seuil d'erreurs du banc
        self.digests = {m["id"]: m["digest"] for m in manifest["blocking"]["models"]}
        self.num_ctx = int(manifest["blocking"]["num_ctx"])
        self.expected = Counter(p.model for p in self.planned)
        self.done: Counter[str] = Counter()
        self.wall: Counter[str] = Counter()
        self.capped: dict[str, str] = {}

    # -- Plafond ---------------------------------------------------------------------------

    def load_progress(self, records: Iterable[Mapping[str, Any]]) -> None:
        for record in records:
            self.done[record["model"]] += 1
            self.wall[record["model"]] += float(record["wall_s"])

    def cap_reason(self, model: str) -> str | None:
        """Motif d'arrêt du modèle s'il dépasse son plafond (durée cumulée ou projetée)."""
        cap_s = self.cfg.model_cap_h * 3600
        wall, done, expected = self.wall[model], self.done[model], self.expected[model]
        if wall > cap_s:
            return f"durée cumulée {wall / 3600:.2f} h > plafond {self.cfg.model_cap_h:g} h"
        if done >= PROJECTION_MIN_RUNS and done < expected:
            projected = wall / done * expected
            if projected > cap_s:
                return (
                    f"projection {projected / 3600:.2f} h ({done}/{expected} passages, "
                    f"{wall / 3600:.2f} h) > plafond {self.cfg.model_cap_h:g} h"
                )
        return None

    # -- Boucle ----------------------------------------------------------------------------

    def run(self) -> bool:
        """Rend ``True`` si tous les passages prévus sont écrits ou écartés par un plafond ou
        par le seuil d'erreurs du banc (``set_aside``, rejoués à la reprise), ``False`` après un
        arrêt demandé (``STOP``, Ctrl+C). Les versions des harnais sont relues avant chaque
        modèle après le premier (``ManifestMismatchError`` si un harnais s'est mis à jour)."""
        first = True
        for model in self.cfg.models:
            todo = [p for p in self.planned if p.model == model and p.key not in self.runs]
            if not todo:
                continue
            if self.stop.should_stop():
                return False
            if not first and self.version_reader is not None:
                versions = dict(self.version_reader())
                schema.check_harness_versions(self.manifest, versions)
                self.harness_versions = versions
            first = False
            if not self._run_model(model, todo):
                return False
        return True

    def _run_model(self, model: str, todo: Sequence[Planned]) -> bool:
        errors_in_a_row = 0
        logger.info("Modèle %s : %d passage(s) à jouer", model, len(todo))
        with Relay(
            model=model,
            upstream=self.ollama_url,
            requests=self.requests,
            num_ctx=self.num_ctx,
            transport=self.transport,
        ) as relay:
            try:
                for planned in todo:
                    if self.stop.should_stop():
                        return False
                    reason = self.cap_reason(model)
                    if reason is not None:
                        self.capped[model] = reason
                        logger.warning(
                            "Modèle %s arrêté (plafond A 6) : %s ; %d passage(s) non joué(s)",
                            model,
                            reason,
                            sum(1 for p in todo if p.key not in self.runs),
                        )
                        break
                    record = self.play(relay, planned)
                    # Avant l'écriture : un passage joué au mauvais contexte n'est pas écrit,
                    # il est rejoué à la reprise (ses lignes de requêtes restent, choix 10).
                    self._check_context(model)
                    self.runs.append(record)
                    self.done[model] += 1
                    self.wall[model] += record["wall_s"]
                    logger.info(
                        "%s : %s%s (%.1f s, %s requête(s))",
                        planned.key,
                        record["verdict"],
                        f"/{record['invalid_reason']}" if record["invalid_reason"] else "",
                        record["wall_s"],
                        record["requests"],
                    )
                    if record["invalid_reason"] == "bench_error":
                        errors_in_a_row += 1
                        if errors_in_a_row >= self.cfg.bench_error_limit:
                            self.set_aside[model] = f"{errors_in_a_row} erreurs du banc d'affilée"
                            logger.error(
                                "Modèle %s écarté pour cette session : %d erreurs du banc "
                                "d'affilée (dernière : %s) ; passages restants rejoués à la "
                                "reprise",
                                model,
                                errors_in_a_row,
                                record["bench_error"],
                            )
                            break
                    else:
                        errors_in_a_row = 0
            finally:
                self._unload(model)
        return True

    def _check_context(self, model: str) -> None:
        """Contexte réellement chargé par Ollama (``/api/ps``) : un écart à ``num_ctx`` veut dire
        qu'Ollama n'a pas été lancé avec ``OLLAMA_CONTEXT_LENGTH`` (contrat § 8) ; la campagne
        s'arrête sans écrire le passage qui vient d'être joué."""
        try:
            loaded = self.client.ps()
        except OllamaError as exc:
            logger.warning("/api/ps illisible après le passage : %s", exc)
            return
        for entry in loaded:
            if model not in (entry.get("name"), entry.get("model")):
                continue
            context = entry.get("context_length")
            if isinstance(context, int) and context != self.num_ctx:
                raise RunnerError(
                    f"Ollama a chargé {model} avec un contexte de {context} au lieu de "
                    f"{self.num_ctx} : relancer Ollama avec {CONTEXT_ENV}={self.num_ctx} "
                    "(docs/LANCER-AGENTS.md), puis reprendre la campagne"
                )

    def _unload(self, model: str) -> None:
        try:
            self.client.unload(model)
        except OllamaError as exc:
            logger.warning("Déchargement de %s impossible : %s", model, exc)

    # -- Un passage ------------------------------------------------------------------------

    def play(self, relay: Relay, planned: Planned) -> dict[str, Any]:
        """Joue un passage et rend sa ligne ``qb.agent_run/1`` validée."""
        task, adapter = planned.task, self.adapters[planned.harness]
        key = planned.key
        folder = self.runs_dir / passage_dirname(key)
        workdir = folder / WORK_DIR
        outcome = Outcome()
        tally: RunTally | None = None
        output = b""
        started_at = utc_now()
        started = self.clock()
        try:
            if folder.exists():
                _remove_tree(folder)  # reste d'un passage interrompu : jamais réutilisé
            if folder.exists():
                raise RuntimeError(f"dossier du passage impossible à vider : {folder}")
            (folder / CONFIG_DIR).mkdir(parents=True)  # config_dir neuf et vide
            if task.fixture_dir is not None:
                shutil.copytree(task.fixture_dir, workdir)
            else:
                workdir.mkdir()
            outcome, tally, output = self._launch(relay, planned, adapter, folder)
        except Exception as exc:  # noqa: BLE001 - erreur du banc : ligne invalide, jamais echec
            logger.exception("%s : erreur du banc", key)
            outcome.bench_error = f"{type(exc).__name__} : {exc}"[:500]
        wall_s = round(max(self.clock() - started, 0.0), 1)
        ended_at = utc_now()
        unanswered = self.requests.unanswered.pop(key, 0)
        server_errors = self.requests.server_errors.pop(key, 0)
        if outcome.bench_error is None and unanswered:
            outcome.bench_error = f"Ollama injoignable : {unanswered} requête(s) sans réponse"
        if outcome.bench_error is None and server_errors:
            outcome.bench_error = f"Ollama en erreur : {server_errors} requête(s) en 5xx"
        verdict, near, reason, detail, bench_error = decide(outcome, lambda: task.verify(workdir))
        task_path_seen = mentions_task_paths(output, [task.directory, *self.task_roots])
        if task_path_seen:
            logger.warning("%s : le journal du harnais cite le paquet de tâches", key)
        record = {
            "schema": schema.RUN_SCHEMA_ID,
            "key": key,
            "manifest": self.manifest_hash,
            "campaign": self.cfg.id,
            "harness": planned.harness,
            "harness_version": self.harness_versions[planned.harness],
            "model": planned.model,
            "model_digest": self.digests[planned.model],
            "task_id": task.id,
            "task_hash": task.hash,
            "family": task.family,
            "level": task.level,
            "pass_no": planned.pass_no,
            "started_at": started_at,
            "ended_at": ended_at,
            "wall_s": wall_s,
            "exit_code": outcome.exit_code,
            "verdict": verdict,
            "near_miss": near,
            "invalid_reason": reason,
            "detail": detail,
            "bench_error": bench_error,
            "requests": tally.requests if tally is not None else None,
            "tokens_in": tally.tokens_in if tally is not None else None,
            "tokens_out": tally.tokens_out if tally is not None else None,
            "max_request_tokens": tally.max_request_tokens if tally is not None else None,
            "egress": outcome.egress[: schema.LIST_MAX_ITEMS],
            "outside_writes": outcome.outside_writes[: schema.LIST_MAX_ITEMS],
            "output_tail": schema.output_tail(output),
            # Facultatifs (contrat, choix 11) :
            "task_path_seen": task_path_seen,
            "requests_in_flight": tally.in_flight if tally is not None else None,
            "prompt_chars": tally.prompt_chars if tally is not None else None,
            "max_prompt_chars": tally.max_prompt_chars if tally is not None else None,
        }
        if outcome.egress_startup:
            record["egress_startup"] = outcome.egress_startup[: schema.LIST_MAX_ITEMS]
        schema.validate_run(record, key)
        if not self.keep_workdirs:
            _remove_tree(folder)
        return record

    def _launch(
        self, relay: Relay, planned: Planned, adapter: HarnessAdapter, folder: Path
    ) -> tuple[Outcome, RunTally | None, bytes]:
        task = planned.task
        timeout_s = self.timeouts.get(task.id, task.timeout_s)
        workdir, config_dir, log_file = folder / WORK_DIR, folder / CONFIG_DIR, folder / HARNESS_LOG
        outcome = Outcome()
        guard = EgressGuard(snapshot=self.egress_snapshot).start()
        tally: RunTally | None = None
        roots = [self.runs_dir, *self.task_roots, *self.cfg.watch]
        exclude = [workdir, config_dir, log_file]
        try:
            ctx = RunContext(
                workdir=workdir,
                config_dir=config_dir,
                relay_url=relay.url,
                proxy_url=guard.env()["HTTPS_PROXY"],
                model=planned.model,
                instruction=task.instruction,
                num_ctx=self.num_ctx,
                timeout_s=timeout_s,
            )
            for relative, text in adapter.config_files(ctx).items():
                target = config_dir / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(text, encoding="utf-8", newline="")
            base = harness_environment(adapter, ctx)
            if self.code_python is not None:
                base = prepend_to_path(base, self.code_python.parent)
            env = guard.env(base)
            before = tree_state(roots, exclude)
            relay.begin_run(planned.key)
            try:
                with open(log_file, "wb") as log:
                    process = subprocess.Popen(
                        adapter.command(ctx),
                        cwd=workdir,
                        env=env,
                        stdin=subprocess.DEVNULL,
                        stdout=log,
                        stderr=subprocess.STDOUT,
                        start_new_session=os.name != "nt",
                        creationflags=_CREATE_SUSPENDED if os.name == "nt" else 0,
                    )
                    job: int | None = None
                    try:
                        job = _windows_job(process)
                        guard.watch(process.pid)
                        outcome.exit_code = process.wait(timeout=timeout_s)
                    except subprocess.TimeoutExpired:
                        outcome.timed_out = True
                    finally:
                        _kill_tree(process, job)  # harnais et descendants, avant end_run
            finally:
                tally = relay.end_run()
            targets = guard.stop()
            known = getattr(adapter, "startup_hosts", ())
            outcome.egress_startup = [t for t in targets if t in known]
            outcome.egress = [t for t in targets if t not in known]
            # Sonde en échec : erreur du banc dès qu'il ne reste aucune cible hors liste (un
            # hôte de démarrage connu ne prouve pas que la fenêtre ratée était vide).
            if guard.probe_failures and not outcome.egress:
                outcome.bench_error = "relevé du trafic sortant en échec"
            outcome.outside_writes = changed_paths(before, tree_state(roots, exclude))
        finally:
            guard.__exit__(None, None, None)
        output = log_file.read_bytes() if log_file.exists() else b""
        return outcome, tally, output


# --- Lancement -------------------------------------------------------------------------------


def prepend_to_path(env: Mapping[str, str], directory: Path) -> dict[str, str]:
    """Copie de ``env`` avec ``directory`` en tête du ``PATH`` (nom retrouvé sans tenir compte
    de la casse : ``Path`` sous Windows), pour que ``python -m pytest`` vise l'environnement
    partagé des tâches de code."""
    out = dict(env)
    name = next((key for key in out if key.upper() == "PATH"), "PATH")
    current = out.get(name, "")
    out[name] = f"{directory}{os.pathsep}{current}" if current else str(directory)
    return out


def _models_with_digest(client: OllamaClient, models: Sequence[str]) -> list[dict[str, str]]:
    tags = {}
    for entry in client.tags():
        for name in (entry.get("name"), entry.get("model")):
            if isinstance(name, str):
                tags[name] = entry.get("digest")
    resolved = []
    for model in models:
        digest = tags.get(model)
        if not isinstance(digest, str) or not digest:
            raise ConfigError(f"modèle {model} absent d'Ollama (/api/tags) ou sans digest")
        resolved.append({"id": model, "digest": digest})
    return resolved


def run_campaign(
    campaign: str,
    *,
    ollama_url: str = DEFAULT_BASE_URL,
    config_path: Path | None = None,
    adapters: Mapping[str, HarnessAdapter] | None = None,
    tasks_root: Path | None = None,
    private_root: Path | None = None,
    runs_root: Path | None = None,
    transport: Any = None,
    egress_snapshot: Snapshot = snapshot_connections,
    keep_workdirs: bool = False,
    sync: bool | None = None,
    sync_repo: Path | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> bool:
    """Lance ou reprend la campagne ; rend ``False`` après un arrêt propre. ``ConfigError`` :
    configuration refusée (rien n'est écrit) ; ``RunnerError``, ``LockBusyError``,
    ``ManifestMismatchError`` : refus du banc."""
    cfg = load_agent_campaign(campaign, config_path)
    context = os.environ.get(CONTEXT_ENV, "").strip()
    if context and context != str(schema.NUM_CTX):
        raise ConfigError(
            f"{CONTEXT_ENV}={context} dans l'environnement : {schema.NUM_CTX} exigé (contrat § 8)"
        )
    adapters = discover_adapters() if adapters is None else adapters
    missing = [h for h in cfg.harnesses if h not in adapters]
    if missing:
        raise ConfigError(f"adaptateur(s) absent(s) : {', '.join(missing)}")
    tasks_root = TASKS_ROOT if tasks_root is None else Path(tasks_root)
    private_root = schema.private_tasks_root() if private_root is None else Path(private_root)
    tasks = select_tasks(cfg, discover_tasks(tasks_root, private_root, kind=cfg.task_kind))
    timeouts = task_timeouts(cfg, tasks)
    runs_dir = campaign_runs_dir(campaign, runs_root)
    code_env: dict[str, str] | None = None
    if cfg.task_kind == "code":
        try:  # avant Ollama et tout passage : un environnement absent ou cassé refuse le lancement
            code_env = check_code_environment()
        except CodeEnvironmentError as exc:
            raise RunnerError(str(exc)) from None
    planned = plan(cfg, tasks)
    expected = Counter(p.model for p in planned)

    with FileLock(paths.machine_lock_path()):
        client = OllamaClient(check_local_base_url(ollama_url), transport=transport)
        try:
            try:
                ollama_version = client.version()
                models = _models_with_digest(client, cfg.models)
            except OllamaError as exc:
                raise RunnerError(f"Ollama injoignable ou en erreur : {exc}") from None
            with FileLock(lock_path(campaign)) as campaign_lock:
                setup_logging(COMMAND, log_path(campaign))
                informative = collect_informative()
                informative.update(
                    {
                        "runs_expected": dict(expected),
                        "tasks": [task.id for task in tasks],
                        "order": "model > pass > task > harness",
                        "bench_error_limit": cfg.bench_error_limit,
                        "sync": cfg.sync,
                        "watch": [str(path) for path in cfg.watch],
                    }
                )
                manifest = schema.build_manifest(
                    campaign=campaign,
                    kind=cfg.task_kind,
                    harnesses={h: adapters[h].expected_version for h in cfg.harnesses},
                    ollama_version=ollama_version,
                    models=models,
                    tasks_hash=tasks_hash(tasks),
                    passes=cfg.passes,
                    timeout_s=cfg.timeout_s,
                    model_cap_h=cfg.model_cap_h,
                    informative=informative,
                )
                if cfg.watch:
                    # Les racines relevées changent le verdict outside_write : bloquantes, et
                    # émises seulement hors du cas par défaut (champ facultatif, choix 11).
                    manifest["blocking"]["watch"] = sorted(str(path) for path in cfg.watch)
                if code_env is not None:
                    # Besoins et Python de l'environnement partagé : bloquants, émis seulement
                    # pour une campagne de code (champ facultatif, choix 11 du contrat).
                    manifest["blocking"]["code_env"] = {
                        "requirements_hash": code_env["requirements"],
                        "python": code_env["python"],
                    }
                tools = expected_tool_versions(adapters, cfg.harnesses)
                if tools:
                    # Outils auxiliaires épinglés (ripgrep d'OpenCode) : bloquants, émis seulement
                    # si un harnais de la campagne en déclare (champ facultatif, choix 11).
                    manifest["blocking"]["tools"] = tools
                startup = expected_startup_hosts(adapters, cfg.harnesses)
                if startup:
                    # Hôtes de démarrage connus (Goose, models.dev) : changent le verdict,
                    # émis seulement si un harnais en déclare (champ facultatif, choix 11).
                    manifest["blocking"]["startup_hosts"] = startup
                existing = schema.ensure_manifest(schema.agent_manifest_path(campaign), manifest)
                runs_dir.mkdir(parents=True, exist_ok=True)

                def read_versions() -> dict[str, str]:
                    # Outils auxiliaires d'abord : absents ou changés, refus avant tout passage
                    # (au lancement) ou avant le modèle suivant.
                    check_tool_versions(existing, adapters, cfg.harnesses)
                    try:
                        return {
                            h: read_version(adapters[h], runs_dir / f"_version-{h}")
                            for h in cfg.harnesses
                        }
                    finally:
                        for h in cfg.harnesses:
                            _remove_tree(runs_dir / f"_version-{h}")

                versions = read_versions()
                schema.check_harness_versions(existing, versions)
                previous = schema.read_runs(schema.agent_runs_path(campaign))
                logger.info(
                    "Campagne %s : %d passage(s) prévus, %d déjà écrit(s), Ollama %s",
                    campaign,
                    len(planned),
                    len(previous),
                    ollama_version,
                )
                with (
                    keep_awake(display=False),
                    StopFlag(stop_path(campaign)) as stop,
                    open_for_append(schema.agent_runs_path(campaign), campaign_lock) as runs,
                    open_for_append(schema.agent_requests_path(campaign), campaign_lock) as reqs,
                ):
                    runner = CampaignRunner(
                        cfg=cfg,
                        manifest=existing,
                        planned=planned,
                        adapters=adapters,
                        runs=runs,
                        requests=RequestSink(reqs),
                        client=client,
                        ollama_url=ollama_url,
                        runs_dir=runs_dir,
                        stop=stop,
                        harness_versions=versions,
                        task_roots=[tasks_root, private_root],
                        transport=transport,
                        egress_snapshot=egress_snapshot,
                        keep_workdirs=keep_workdirs,
                        clock=clock,
                        timeouts=timeouts,
                        version_reader=read_versions,
                        # Absolu : le harnais tourne depuis son dossier de travail.
                        code_python=code_python().absolute() if code_env is not None else None,
                    )
                    runner.load_progress(previous)
                    completed = runner.run()
        finally:
            client.close()
    if completed and runner.set_aside:
        logger.warning(
            "Campagne %s incomplète : modèle(s) écarté(s) par le seuil d'erreurs du banc (%s) ; "
            "passages manquants rejoués par la même commande",
            campaign,
            ", ".join(f"{m} : {why}" for m, why in runner.set_aside.items()),
        )
    elif completed:
        logger.info("Campagne %s terminée (passages écrits ou écartés par plafond)", campaign)
    else:
        logger.info("Campagne %s arrêtée proprement ; reprise par la même commande", campaign)
    if sync if sync is not None else cfg.sync:
        from .sync import sync_campaign  # import tardif : la synchro ne bloque jamais le run

        try:
            sync_campaign(campaign, sync_repo)
        except Exception as exc:  # noqa: BLE001 - la synchro ne fait jamais échouer le run
            logger.warning("Synchronisation des résultats impossible : %s", exc)
    return completed


# --- Commande --------------------------------------------------------------------------------


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--campaign", required=True, help="identifiant de la campagne d'agents")
    parser.add_argument(
        "--ollama-url",
        default=DEFAULT_BASE_URL,
        help=f"URL locale d'Ollama (défaut : {DEFAULT_BASE_URL})",
    )
    parser.add_argument(
        "--keep-workdirs",
        action="store_true",
        help="garde les dossiers de travail des passages (diagnostic)",
    )
    parser.add_argument(
        "--no-sync", action="store_true", help="pas de synchronisation en fin de campagne"
    )


def _run(args: argparse.Namespace) -> int:
    setup_logging(COMMAND, None)
    try:
        paths.check_id(args.campaign, "campagne")
        check_local_base_url(args.ollama_url)
        paths.require_data_root()
        run_campaign(
            args.campaign,
            ollama_url=args.ollama_url,
            keep_workdirs=args.keep_workdirs,
            sync=False if args.no_sync else None,
        )
    except (ConfigError, ValueError) as exc:
        logger.error("Lancement refusé : %s", exc)
        return 2
    except (RunnerError, LockBusyError, ManifestMismatchError) as exc:
        logger.error("%s", exc)
        return 1
    return 0


AGENTS_RUN = (
    COMMAND,
    "Campagne du banc harnais × SLM (reprenable, machine.lock, STOP) : passages, verdicts, "
    "requêtes ; processus détaché (docs/LANCER-AGENTS.md)",
    _configure,
    _run,
)

__all__ = [
    "AGENTS_RUN",
    "AgentCampaign",
    "CampaignRunner",
    "Outcome",
    "RunnerError",
    "changed_paths",
    "decide",
    "load_agent_campaign",
    "mentions_task_paths",
    "passage_dirname",
    "plan",
    "run_campaign",
    "tree_state",
]
