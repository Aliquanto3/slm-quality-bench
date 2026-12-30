"""Contrat partagé du banc harnais × SLM (AD-21, ``docs/spec/contrat-agents.md``).

Schémas ``qb.agent_task/1`` (``task.yaml``), ``qb.agent_run/1`` (une ligne de ``runs.jsonl``
par passage), ``qb.agent_request/1`` (une ligne de ``requests.jsonl`` par requête vue au relais)
et ``qb.agent_manifest/1`` (``manifest.json`` d'une campagne), verdict des vérificateurs
(``VerifierResult``), constantes et chemins communs. Seul ``agents/`` les lit : exception à
REVIEW §2, écrite dans AD-21, comme pour ``decision/`` (AD-20).

Chaque lecteur refuse un ``schema`` inconnu et toute valeur hors liste, avec un message en
français qui nomme le champ.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import jsonschema

from ..common import paths
from ..common.canonical import pretty_bytes, sha256_bytes, sha256_hex, utc_now
from ..common.jsonl import iter_jsonl
from ..common.manifest import (
    ManifestMismatchError,
    _value_at,
    collect_informative,
    first_difference,
    machine_label,
)

TASK_SCHEMA_ID = "qb.agent_task/1"
RUN_SCHEMA_ID = "qb.agent_run/1"
REQUEST_SCHEMA_ID = "qb.agent_request/1"
MANIFEST_SCHEMA_ID = "qb.agent_manifest/1"

# Harnais mesurés (fiche, « Ce qui est déjà acquis ») : identifiants des adaptateurs.
HARNESSES = (
    "temoin",
    "pi",
    "mini_swe_agent",
    "codeaf",
    "copilot",
    "goose",
    "codex",
    "opencode",
    "vibe",
    "claude_code",
)
KINDS = ("bureau", "code")
FAMILIES: dict[str, tuple[str, ...]] = {
    "bureau": ("fichiers", "tableurs", "texte", "scripts"),
    "code": ("code",),
}
# Bureau : 1 = de 1 à 3 actions, 2 = de 4 à 8 ; code : N1 correctif, N2 petite story, N3 multi.
LEVELS: dict[str, tuple[int | str, ...]] = {"bureau": (1, 2), "code": ("N1", "N2", "N3")}
DEFAULT_TIMEOUT_S = {"bureau": 600, "code": 1200}

# Verdicts : les trois premiers sont rendus par le vérificateur, les deux derniers posés par le
# runner seul. Décision A 3 : seul ``reussi`` compte comme réussite dans le score principal.
VERIFIER_VERDICTS = ("reussi", "presque", "echec")
RUNNER_VERDICTS = ("hors_delai", "invalide")
VERDICTS = VERIFIER_VERDICTS + RUNNER_VERDICTS
SUCCESS_VERDICTS = ("reussi",)
NEAR_MISS_REASONS = ("encodage", "bom", "fin_de_ligne", "espaces", "guillemets", "autre")
# Motif d'un verdict ``invalide``, par ordre de priorité quand plusieurs s'appliquent.
INVALID_REASONS = ("bench_error", "egress", "outside_write")

NUM_CTX = 16384
PASSES = 3
MODEL_CAP_H = 24  # décision A 6 : plafond par modèle et par campagne
OUTPUT_TAIL_BYTES = 4096
DETAIL_MAX_CHARS = 500
LIST_MAX_ITEMS = 50  # egress et outside_writes : au plus 50 entrées (les premières vues)

AGENT_CAMPAIGNS_DIRNAME = "agent-campaigns"
AGENT_TASKS_DIRNAME = "agent-tasks"
RUNS_ROOT_ENV = "QUALITY_BENCH_AGENT_RUNS"
DEFAULT_RUNS_ROOT = Path(r"C:\tools\harnais\runs")
# Empreinte du code (manifeste) : ``common`` et ``agents``, sans le contenu des tâches
# (``agents/tasks/bureau`` et ``agents/tasks/code``), couvert par ``tasks_hash``.
AGENTS_CODE_DIRS = ("common", "agents")
_TASK_DATA_DIRS = ("agents/tasks/bureau/", "agents/tasks/code/")

_TEXT = {"type": "string", "minLength": 1}
_MAYBE_TEXT = {"type": ["string", "null"]}
_HASH = {"type": "string", "pattern": r"^[0-9a-f]{64}\Z"}
_COUNT = {"type": ["integer", "null"], "minimum": 0}
_DATE = {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z\Z"}
_TASK_ID = {"type": "string", "pattern": r"^[a-z][a-z0-9]*(-[a-z0-9]+)*-[0-9]{2}\Z"}
_LEVEL = {"enum": [1, 2, "N1", "N2", "N3"]}
_FAMILY = {"enum": [name for names in FAMILIES.values() for name in names]}

TASK_V1: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["schema", "id", "kind", "family", "level", "instruction"],
    "properties": {
        "schema": {"const": TASK_SCHEMA_ID},
        "id": _TASK_ID,
        "kind": {"enum": list(KINDS)},
        "family": _FAMILY,
        "level": _LEVEL,
        "instruction": _TEXT,
        "timeout_s": {"type": "integer", "minimum": 1, "maximum": 86400},
        "trap": {"type": "boolean"},
        "source": {
            "type": "object",
            "additionalProperties": False,
            "required": ["repo", "commit", "license", "private"],
            "properties": {
                "repo": _TEXT,
                "commit": {"type": "string", "pattern": r"^[0-9a-f]{7,40}\Z"},
                "license": _TEXT,
                "private": {"type": "boolean"},
            },
        },
    },
}

# Lignes et manifeste : un champ inconnu est ignoré (REVIEW §1 : un champ facultatif ajouté
# n'incrémente pas ``qb.<type>/<n>``, les anciens lecteurs l'ignorent). ``task.yaml``, écrit à la
# main, reste fermé (``additionalProperties: false``) : une faute de frappe (``timout_s``) y
# serait sinon ignorée sans bruit (contrat-agents.md, choix 11).
RUN_V1: dict[str, Any] = {
    "type": "object",
    "required": [
        "schema",
        "key",
        "manifest",
        "campaign",
        "harness",
        "harness_version",
        "model",
        "model_digest",
        "task_id",
        "task_hash",
        "family",
        "level",
        "pass_no",
        "started_at",
        "ended_at",
        "wall_s",
        "exit_code",
        "verdict",
        "near_miss",
        "invalid_reason",
        "detail",
        "bench_error",
        "requests",
        "tokens_in",
        "tokens_out",
        "max_request_tokens",
        "egress",
        "outside_writes",
        "output_tail",
    ],
    "properties": {
        "schema": {"const": RUN_SCHEMA_ID},
        "key": _TEXT,
        "manifest": _HASH,
        "campaign": _TEXT,
        "harness": {"enum": list(HARNESSES)},
        "harness_version": _TEXT,
        "model": _TEXT,
        "model_digest": _TEXT,
        "task_id": _TASK_ID,
        "task_hash": _HASH,
        "family": _FAMILY,
        "level": _LEVEL,
        "pass_no": {"type": "integer", "minimum": 1, "maximum": PASSES},
        "started_at": _DATE,
        "ended_at": _DATE,
        "wall_s": {"type": "number", "minimum": 0},
        "exit_code": {"type": ["integer", "null"]},
        "verdict": {"enum": list(VERDICTS)},
        "near_miss": {"enum": [*NEAR_MISS_REASONS, None]},
        "invalid_reason": {"enum": [*INVALID_REASONS, None]},
        "detail": {"type": ["string", "null"], "maxLength": DETAIL_MAX_CHARS},
        "bench_error": {"type": ["string", "null"], "minLength": 1},
        "requests": _COUNT,
        "tokens_in": _COUNT,
        "tokens_out": _COUNT,
        "max_request_tokens": _COUNT,
        "egress": {"type": "array", "items": _TEXT, "maxItems": LIST_MAX_ITEMS},
        "outside_writes": {"type": "array", "items": _TEXT, "maxItems": LIST_MAX_ITEMS},
        "output_tail": {"type": "string"},
        # Facultatif (correctif 11.9, choix 11 : sans changement de version) : hôtes de
        # démarrage connus relevés, absents de ``egress``.
        "egress_startup": {"type": "array", "items": _TEXT, "maxItems": LIST_MAX_ITEMS},
        # Facultatifs (correctif 11.9, taille du prompt mesurée sans Ollama) : caractères du
        # prompt, total du passage et de sa plus grande requête.
        "prompt_chars": _COUNT,
        "max_prompt_chars": _COUNT,
    },
}

REQUEST_V1: dict[str, Any] = {
    "type": "object",
    "required": [
        "schema",
        "key",
        "run_key",
        "rank",
        "at",
        "tokens_in",
        "tokens_out",
        "duration_s",
        "http_status",
        "model_asked",
        "model_served",
    ],
    "properties": {
        "schema": {"const": REQUEST_SCHEMA_ID},
        "key": _TEXT,
        "run_key": _TEXT,
        "rank": {"type": "integer", "minimum": 1},
        "at": _DATE,
        "tokens_in": _COUNT,
        "tokens_out": _COUNT,
        "duration_s": {"type": "number", "minimum": 0},
        "http_status": {"type": ["integer", "null"], "minimum": 100, "maximum": 599},
        "model_asked": _MAYBE_TEXT,
        "model_served": _MAYBE_TEXT,
        # Facultatifs (métadonnées du relais, jamais de contenu) :
        "endpoint": _TEXT,
        "rewrites": {"type": "array", "items": _TEXT},
        # Taille du prompt en caractères, lue dans le corps de la requête (``null`` : non mesurée).
        "prompt_chars": _COUNT,
    },
}

MANIFEST_V1: dict[str, Any] = {
    "type": "object",
    "required": ["schema", "campaign", "created_at", "blocking", "informative"],
    "properties": {
        "schema": {"const": MANIFEST_SCHEMA_ID},
        "campaign": _TEXT,
        "created_at": _DATE,
        "blocking": {
            "type": "object",
            "required": [
                "kind",
                "harnesses",
                "ollama_version",
                "models",
                "num_ctx",
                "passes",
                "timeout_s",
                "model_cap_h",
                "tasks_hash",
                "code_hash",
                "machine",
            ],
            "properties": {
                "kind": {"enum": list(KINDS)},
                "harnesses": {
                    "type": "array",
                    "minItems": 1,
                    "items": {
                        "type": "object",
                        "required": ["id", "version"],
                        "properties": {"id": {"enum": list(HARNESSES)}, "version": _TEXT},
                    },
                },
                "ollama_version": _TEXT,
                "models": {
                    "type": "array",
                    "minItems": 1,
                    "items": {
                        "type": "object",
                        "required": ["id", "digest"],
                        "properties": {"id": _TEXT, "digest": _TEXT},
                    },
                },
                "num_ctx": {"type": "integer", "minimum": 2048},
                "passes": {"type": "integer", "minimum": 1, "maximum": PASSES},
                "timeout_s": {"type": "integer", "minimum": 1},
                "model_cap_h": {"type": "number", "exclusiveMinimum": 0},
                "tasks_hash": _HASH,
                "code_hash": _HASH,
                "machine": _TEXT,
            },
        },
        "informative": {"type": "object"},
    },
}


class AgentSchemaError(ValueError):
    """Tâche, ligne ou manifeste du banc harnais hors schéma (message en français)."""


# --- Validation ------------------------------------------------------------------------------


def _french(error: jsonschema.ValidationError) -> str:
    """Message français d'une erreur JSON Schema (le message d'origine est en anglais)."""
    kind, value, instance = error.validator, error.validator_value, error.instance
    if kind == "required":
        missing = [name for name in value if name not in instance]
        return f"champ requis absent : {', '.join(missing)}"
    if kind == "additionalProperties":
        known = set(error.schema.get("properties", {}))
        return f"champ inconnu : {', '.join(sorted(set(instance) - known))}"
    if kind == "enum":
        allowed = ", ".join("null" if item is None else str(item) for item in value)
        return f"valeur {instance!r} hors liste (admises : {allowed})"
    if kind == "const":
        return f"valeur {instance!r} au lieu de {value!r}"
    if kind == "type":
        return f"type {type(instance).__name__} au lieu de {value}"
    if kind == "pattern":
        return f"valeur {instance!r} hors du motif {value}"
    if kind in ("minimum", "maximum", "exclusiveMinimum"):
        return f"valeur {instance!r} hors bornes ({kind} {value})"
    if kind in ("minLength", "maxLength", "minItems", "maxItems"):
        return f"longueur hors bornes ({kind} {value})"
    return f"non conforme ({kind})"


def _check(schema_id: str, schema: Mapping[str, Any], record: Any, what: str = "") -> None:
    where_from = f"{what} : " if what else ""
    if not isinstance(record, Mapping):
        raise AgentSchemaError(f"{where_from}{schema_id} attendu, pas un objet JSON")
    declared = record.get("schema")
    if declared != schema_id:
        raise AgentSchemaError(
            f"{where_from}schéma inconnu de cette version du banc : {declared!r} "
            f"(attendu : {schema_id})"
        )
    error = jsonschema.exceptions.best_match(
        jsonschema.Draft202012Validator(schema).iter_errors(dict(record))
    )
    if error is not None:
        where = "/".join(str(part) for part in error.absolute_path) or "(racine)"
        raise AgentSchemaError(f"{where_from}{schema_id} hors schéma : {where} : {_french(error)}")


def kind_of_family(family: str) -> str:
    """Type (``bureau`` ou ``code``) d'une famille de ``FAMILIES``."""
    for kind, families in FAMILIES.items():
        if family in families:
            return kind
    raise AgentSchemaError(f"famille {family!r} hors liste")


def _check_identity(prefix: str, kind: str, family: str, level: Any, task_id: str) -> None:
    """Règles croisées communes à la tâche et à la ligne de passage : famille du type, niveau du
    type, forme de l'``id`` (``<famille>-nn`` ; code : ``code-n<1|2|3>-nn``)."""
    if family not in FAMILIES[kind]:
        raise AgentSchemaError(
            f"{prefix}famille {family!r} hors liste pour une tâche {kind} "
            f"(admises : {', '.join(FAMILIES[kind])})"
        )
    if isinstance(level, bool) or level not in LEVELS[kind]:
        raise AgentSchemaError(
            f"{prefix}niveau {level!r} hors liste pour une tâche {kind} "
            f"(admis : {', '.join(str(item) for item in LEVELS[kind])})"
        )
    stem = family if kind == "bureau" else f"code-{level.lower()}"
    if not re.fullmatch(rf"{stem}-\d{{2}}", task_id):
        raise AgentSchemaError(f"{prefix}identifiant {task_id!r} : forme attendue {stem}-nn")


def validate_task(record: Any, what: str = "") -> None:
    """``qb.agent_task/1`` : schéma, puis règles croisées (famille, niveau, id, source)."""
    _check(TASK_SCHEMA_ID, TASK_V1, record, what)
    prefix = f"{what} : " if what else ""
    kind = record["kind"]
    _check_identity(prefix, kind, record["family"], record["level"], record["id"])
    if kind == "code" and "source" not in record:
        raise AgentSchemaError(f"{prefix}tâche de code sans « source » (dépôt, commit, licence)")
    if kind == "bureau" and "source" in record:
        raise AgentSchemaError(f"{prefix}tâche de bureau avec « source » (données synthétiques)")


def run_key(harness: str, model: str, task_id: str, pass_no: int) -> str:
    """Clé de reprise d'un passage : ``<harnais>|<modèle>|<tâche>|<passage>``."""
    for part in (harness, model, task_id):
        if not isinstance(part, str) or not part or "|" in part:
            raise AgentSchemaError(f"élément de clé invalide : {part!r} (vide ou avec « | »)")
    return f"{harness}|{model}|{task_id}|{pass_no}"


def request_key(run: str, rank: int) -> str:
    """Clé d'une requête vue au relais : ``<clé du passage>|<rang>``."""
    return f"{run}|{rank}"


def validate_run(record: Any, what: str = "") -> None:
    """``qb.agent_run/1`` : schéma, puis cohérence du verdict et de ses motifs."""
    _check(RUN_SCHEMA_ID, RUN_V1, record, what)
    prefix = f"{RUN_SCHEMA_ID} {what} : " if what else f"{RUN_SCHEMA_ID} : "
    expected = run_key(record["harness"], record["model"], record["task_id"], record["pass_no"])
    if record["key"] != expected:
        raise AgentSchemaError(f"{prefix}clé {record['key']!r} au lieu de {expected!r}")
    family = record["family"]
    _check_identity(prefix, kind_of_family(family), family, record["level"], record["task_id"])
    verdict, reason = record["verdict"], record["invalid_reason"]
    if (record["near_miss"] is not None) != (verdict == "presque"):
        raise AgentSchemaError(f"{prefix}« near_miss » renseigné si et seulement si presque")
    if (reason is not None) != (verdict == "invalide"):
        raise AgentSchemaError(f"{prefix}« invalid_reason » renseigné si et seulement si invalide")
    if (record["bench_error"] is not None) != (reason == "bench_error"):
        raise AgentSchemaError(
            f"{prefix}« bench_error » renseigné si et seulement si invalid_reason = bench_error"
        )
    if reason != "bench_error":
        observed = "egress" if record["egress"] else None
        observed = observed or ("outside_write" if record["outside_writes"] else None)
        if observed is not None and reason != observed:
            raise AgentSchemaError(
                f"{prefix}trafic sortant ou écriture hors du dossier relevés : verdict invalide, "
                f"motif {observed} attendu"
            )
        if observed is None and reason is not None:
            raise AgentSchemaError(f"{prefix}motif {reason} sans relevé (liste vide)")
    if len(record["output_tail"].encode("utf-8")) > OUTPUT_TAIL_BYTES:
        raise AgentSchemaError(f"{prefix}« output_tail » dépasse {OUTPUT_TAIL_BYTES} octets")


def validate_request(record: Any, what: str = "") -> None:
    """``qb.agent_request/1`` : métadonnées d'une requête, clé cohérente."""
    _check(REQUEST_SCHEMA_ID, REQUEST_V1, record, what)
    expected = request_key(record["run_key"], record["rank"])
    if record["key"] != expected:
        raise AgentSchemaError(
            f"{REQUEST_SCHEMA_ID} {what} : clé {record['key']!r} au lieu de {expected!r}"
        )


def validate_manifest(manifest: Any, what: str = "") -> None:
    """``qb.agent_manifest/1`` : schéma, harnais et modèles sans doublon."""
    _check(MANIFEST_SCHEMA_ID, MANIFEST_V1, manifest, what)
    blocking = manifest["blocking"]
    for field in ("harnesses", "models"):
        ids = [entry["id"] for entry in blocking[field]]
        if len(ids) != len(set(ids)):
            raise AgentSchemaError(f"{MANIFEST_SCHEMA_ID} : identifiant en double dans {field}")


def is_success(verdict: str) -> bool:
    """Réussite au sens du score principal (décision A 3 : ``presque`` compte comme échec)."""
    if verdict not in VERDICTS:
        raise AgentSchemaError(f"verdict {verdict!r} hors liste (admis : {', '.join(VERDICTS)})")
    return verdict in SUCCESS_VERDICTS


# --- Vérificateur ----------------------------------------------------------------------------


@dataclass(frozen=True)
class VerifierResult:
    """Ce que rend ``verify(workdir, task_dir)`` : ``reussi``, ``presque`` (avec un motif de
    ``NEAR_MISS_REASONS``) ou ``echec`` ; ``detail`` court, en français, sans contenu privé."""

    verdict: str
    near_miss: str | None = None
    detail: str | None = None

    def __post_init__(self) -> None:
        if self.verdict not in VERIFIER_VERDICTS:
            raise AgentSchemaError(
                f"verdict de vérificateur {self.verdict!r} hors liste "
                f"(admis : {', '.join(VERIFIER_VERDICTS)} ; hors_delai et invalide : runner seul)"
            )
        if (self.near_miss is not None) != (self.verdict == "presque"):
            raise AgentSchemaError("motif « near_miss » requis pour presque, et pour lui seul")
        if self.near_miss is not None and self.near_miss not in NEAR_MISS_REASONS:
            raise AgentSchemaError(
                f"motif {self.near_miss!r} hors liste (admis : {', '.join(NEAR_MISS_REASONS)})"
            )
        if self.detail is not None and len(self.detail) > DETAIL_MAX_CHARS:
            raise AgentSchemaError(f"détail de plus de {DETAIL_MAX_CHARS} caractères")

    @classmethod
    def success(cls, detail: str | None = None) -> VerifierResult:
        return cls("reussi", None, detail)

    @classmethod
    def near(cls, reason: str, detail: str | None = None) -> VerifierResult:
        return cls("presque", reason, detail)

    @classmethod
    def failure(cls, detail: str | None = None) -> VerifierResult:
        return cls("echec", None, detail)


def output_tail(data: bytes) -> str:
    """Queue de la sortie d'un harnais : les derniers ``OUTPUT_TAIL_BYTES`` octets, décodés en
    UTF-8 (octets invalides remplacés), jamais plus de ``OUTPUT_TAIL_BYTES`` octets une fois
    réencodée."""
    text = data[-OUTPUT_TAIL_BYTES:].decode("utf-8", errors="replace")
    # Un octet invalide devient U+FFFD (3 octets) : recoupe une fois à la borne, en octets, et
    # écarte le caractère coupé au début (UTF-8 valide, donc seule la tête peut être tronquée).
    return text.encode("utf-8")[-OUTPUT_TAIL_BYTES:].decode("utf-8", errors="ignore")


# --- Lecture des JSONL -----------------------------------------------------------------------


def _read(path: str | os.PathLike[str], validate: Any) -> list[dict[str, Any]]:
    records = []
    for line_no, record in enumerate(iter_jsonl(path), start=1):
        validate(record, f"{Path(path).name} ligne {line_no}")
        records.append(record)
    return records


def read_runs(path: str | os.PathLike[str]) -> list[dict[str, Any]]:
    """Lignes validées de ``runs.jsonl`` (lecture seule ; fichier absent : liste vide)."""
    return _read(path, validate_run)


def read_requests(path: str | os.PathLike[str]) -> list[dict[str, Any]]:
    """Lignes validées de ``requests.jsonl`` (lecture seule ; fichier absent : liste vide)."""
    return _read(path, validate_request)


# --- Chemins ---------------------------------------------------------------------------------


def agent_campaigns_dir() -> Path:
    return paths.data_root() / AGENT_CAMPAIGNS_DIRNAME


def agent_campaign_dir(campaign: str) -> Path:
    return agent_campaigns_dir() / paths.check_id(campaign, "identifiant de campagne")


def agent_manifest_path(campaign: str) -> Path:
    return agent_campaign_dir(campaign) / "manifest.json"


def agent_runs_path(campaign: str) -> Path:
    return agent_campaign_dir(campaign) / "runs.jsonl"


def agent_requests_path(campaign: str) -> Path:
    return agent_campaign_dir(campaign) / "requests.jsonl"


def private_tasks_root() -> Path:
    """Tâches privées, hors dépôt : ``$QUALITY_BENCH_DATA/agent-tasks`` (sous-dossier ``code``)."""
    return paths.data_root() / AGENT_TASKS_DIRNAME


def agent_runs_root() -> Path:
    """Dossiers de travail jetables : ``$QUALITY_BENCH_AGENT_RUNS`` ou ``C:\\tools\\harnais\\runs``."""
    override = os.environ.get(RUNS_ROOT_ENV, "").strip()
    return Path(override) if override else DEFAULT_RUNS_ROOT


# --- Manifeste -------------------------------------------------------------------------------


def agents_code_hash(package_dir: Path = paths.PACKAGE_DIR) -> str:
    """Empreinte du code qui produit les lignes : ``common`` et ``agents`` (fins de ligne
    normalisées, hors ``__pycache__``), sans les dossiers de tâches couverts par ``tasks_hash``.
    Même calcul que ``harness_hash`` (AD-8)."""
    files: list[list[str]] = []
    for name in AGENTS_CODE_DIRS:
        directory = package_dir / name
        if not directory.is_dir():
            continue
        for path in directory.rglob("*"):
            if not path.is_file() or "__pycache__" in path.parts or path.suffix == ".pyc":
                continue
            relative = path.relative_to(package_dir).as_posix()
            if relative.startswith(_TASK_DATA_DIRS):
                continue
            content = path.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
            files.append([relative, sha256_bytes(content)])
    files.sort()
    return sha256_hex(files)


def build_manifest(
    *,
    campaign: str,
    kind: str,
    harnesses: Mapping[str, str],
    ollama_version: str,
    models: Iterable[Mapping[str, str]],
    tasks_hash: str,
    num_ctx: int = NUM_CTX,
    passes: int = PASSES,
    timeout_s: int | None = None,
    model_cap_h: float = MODEL_CAP_H,
    machine: str | None = None,
    informative: Mapping[str, Any] | None = None,
    code_hash: str | None = None,
) -> dict[str, Any]:
    """Construit et valide un ``qb.agent_manifest/1``. ``harnesses`` = id → version attendue ;
    ``models`` = ``{id, digest}`` ; ``tasks_hash`` = ``tasks.tasks_hash(...)``."""
    manifest = {
        "schema": MANIFEST_SCHEMA_ID,
        "campaign": paths.check_id(campaign, "identifiant de campagne"),
        "created_at": utc_now(),
        "blocking": {
            "kind": kind,
            "harnesses": [
                {"id": harness, "version": version}
                for harness, version in sorted(harnesses.items())
            ],
            "ollama_version": ollama_version,
            # Triés par id : l'ordre rendu par Ollama ne doit pas refuser une reprise.
            "models": sorted(
                ({"id": model["id"], "digest": model["digest"]} for model in models),
                key=lambda model: model["id"],
            ),
            "num_ctx": num_ctx,
            "passes": passes,
            "timeout_s": timeout_s if timeout_s is not None else DEFAULT_TIMEOUT_S.get(kind, 0),
            "model_cap_h": model_cap_h,
            "tasks_hash": tasks_hash,
            "code_hash": code_hash if code_hash is not None else agents_code_hash(),
            "machine": machine if machine is not None else machine_label(),
        },
        "informative": dict(informative) if informative is not None else collect_informative(),
    }
    validate_manifest(manifest)
    return manifest


def load_manifest(path: str | os.PathLike[str]) -> dict[str, Any]:
    with open(path, encoding="utf-8") as handle:
        manifest = json.load(handle)
    validate_manifest(manifest, Path(path).name)
    return manifest


_CAMPAIGN_LINES = ("runs.jsonl", "requests.jsonl")


class OrphanLinesError(ManifestMismatchError):
    """Reprise refusée : lignes de campagne présentes sans ``manifest.json`` (rien à comparer)."""

    def __init__(self, path: Path, orphans: list[str]) -> None:
        # Message propre : celui de ManifestMismatchError parle d'un champ différent.
        RuntimeError.__init__(
            self,
            f"Reprise refusée : {', '.join(orphans)} présent(s) dans {path.parent} sans "
            f"{path.name} ; impossible de vérifier sous quelles conditions ces lignes ont été "
            "écrites. Restaurer le manifeste ou prendre un nouvel identifiant de campagne.",
        )
        self.path = path.name
        self.existing = None
        self.new = None


def ensure_manifest(path: str | os.PathLike[str], manifest: Mapping[str, Any]) -> dict[str, Any]:
    """Écrit ``manifest`` au premier lancement (temporaire + ``os.replace``) ; sinon compare son
    ``blocking`` à celui du fichier et rend le manifeste existant. Tout écart refuse la reprise
    (``ManifestMismatchError``, qui nomme le premier champ différent). Manifeste absent alors que
    ``runs.jsonl`` ou ``requests.jsonl`` existent à côté : refus (``OrphanLinesError``, sous-classe
    de ``ManifestMismatchError``). Verrou de la campagne détenu par l'appelant (runner, AD-12)."""
    path = Path(path)
    validate_manifest(manifest)
    if not path.exists():
        orphans = [name for name in _CAMPAIGN_LINES if (path.parent / name).exists()]
        if orphans:
            raise OrphanLinesError(path, orphans)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        with open(tmp, "wb") as handle:
            handle.write(pretty_bytes(manifest))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
        return dict(manifest)
    existing = load_manifest(path)
    if existing["campaign"] != manifest["campaign"]:
        raise ManifestMismatchError("campaign", existing["campaign"], manifest["campaign"])
    where = first_difference(existing["blocking"], manifest["blocking"])
    if where is not None:
        raise ManifestMismatchError(
            where, _value_at(existing["blocking"], where), _value_at(manifest["blocking"], where)
        )
    return existing


def check_harness_versions(manifest: Mapping[str, Any], observed: Mapping[str, str]) -> None:
    """Refuse un harnais dont la version lue diffère de la version attendue du manifeste."""
    for entry in manifest["blocking"]["harnesses"]:
        seen = observed.get(entry["id"])
        if seen != entry["version"]:
            raise ManifestMismatchError(
                f"blocking.harnesses[{entry['id']}].version", entry["version"], seen
            )
