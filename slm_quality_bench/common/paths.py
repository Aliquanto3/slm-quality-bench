"""Chemins des données du banc (AD-2).

Racine : ``$QUALITY_BENCH_DATA``, par défaut ``<racine du dépôt>/data/quality_bench`` (ignoré
par git). La variable est relue à chaque appel : les tests la redirigent vers ``tmp_path``.
Hors d'une installation éditable dans le dépôt, le défaut tomberait dans ``site-packages`` :
``require_data_root`` fait alors refuser les commandes qui écrivent des campagnes.
"""

from __future__ import annotations

import os
import re
import warnings
from pathlib import Path

DATA_ENV = "QUALITY_BENCH_DATA"
PACKAGE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = PACKAGE_DIR.parent

# Identifiants de campagne et de juge : pas de séparateur de chemin, pas de « | » (clés AD-4).
_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._@-]*")


def check_id(value: str, what: str = "identifiant") -> str:
    """Refuse un identifiant qui sortirait de son dossier ou casserait une clé."""
    if not isinstance(value, str) or not _ID_RE.fullmatch(value) or ".." in value:
        raise ValueError(f"{what} invalide : {value!r} (lettres, chiffres, « . _ @ - »)")
    return value


def data_root_is_defined() -> bool:
    """Vrai si ``$QUALITY_BENCH_DATA`` est défini, ou si le paquet vit dans un dépôt (installation
    éditable : ``pyproject.toml`` au-dessus du paquet), où le défaut ``data/quality_bench`` est
    ignoré par git."""
    return bool(os.environ.get(DATA_ENV, "").strip()) or (REPO_ROOT / "pyproject.toml").is_file()


def require_data_root() -> None:
    """``ValueError`` si les données tomberaient dans ``site-packages`` (installation non
    éditable sans ``$QUALITY_BENCH_DATA``)."""
    if not data_root_is_defined():
        raise ValueError(
            f"{DATA_ENV} n'est pas défini et le paquet n'est pas installé en mode éditable dans "
            f"un dépôt : les données iraient sous {REPO_ROOT}. Définir {DATA_ENV} (dossier des "
            "données hors dépôt)"
        )


def data_root() -> Path:
    """Racine des données : ``$QUALITY_BENCH_DATA`` ou ``data/quality_bench`` du dépôt."""
    override = os.environ.get(DATA_ENV)
    return Path(override) if override else REPO_ROOT / "data" / "quality_bench"


def machine_lock_path() -> Path:
    """Verrou machine exclusif : génération, jugement et ``build-set`` (AD-12)."""
    return data_root() / "machine.lock"


def campaign_dir(campaign: str) -> Path:
    return data_root() / "campaigns" / check_id(campaign, "campagne")


def campaign_config_path(campaign: str) -> Path:
    """YAML versionné de la campagne : ``slm_quality_bench/campaigns/<c>.yaml``."""
    return PACKAGE_DIR / "campaigns" / f"{check_id(campaign, 'campagne')}.yaml"


def generation_manifest_path(campaign: str) -> Path:
    return campaign_dir(campaign) / "manifest.json"


def generation_path(campaign: str) -> Path:
    return campaign_dir(campaign) / "generation.jsonl"


def warmups_path(campaign: str) -> Path:
    return campaign_dir(campaign) / "warmups.jsonl"


def memory_path(campaign: str) -> Path:
    return campaign_dir(campaign) / "memory.jsonl"


def generation_lock_path(campaign: str) -> Path:
    return campaign_dir(campaign) / "generation.lock"


def generation_stop_path(campaign: str) -> Path:
    return campaign_dir(campaign) / "STOP"


def grading_path(campaign: str) -> Path:
    return campaign_dir(campaign) / "grading.jsonl"


def log_path(campaign: str, command: str) -> Path:
    """Journal d'une commande : ``campaigns/<c>/log-<commande>.log``."""
    return campaign_dir(campaign) / f"log-{check_id(command, 'commande')}.log"


def pilot_settings_path() -> Path:
    """Réglage versionné de la commande ``pilot`` : ``slm_quality_bench/pilot.yaml``."""
    return PACKAGE_DIR / "pilot.yaml"


def pilot_report_path(campaign: str, suffix: str) -> Path:
    """Rapport du pilote (hors dépôt) : ``campaigns/<c>/pilot-report<suffix>``."""
    return campaign_dir(campaign) / f"pilot-report{suffix}"


def calibration_dir() -> Path:
    """Calibration du juge (hors dépôt) : ``$QUALITY_BENCH_DATA/calibration``."""
    return data_root() / "calibration"


def labels_path() -> Path:
    """Étiquettes humaines ``qb.label/1`` : ``calibration/labels.jsonl`` (écrit par Anaël seul,
    AD-2 ; plusieurs campagnes possibles)."""
    return calibration_dir() / "labels.jsonl"


def labels_todo_path(
    campaign: str, suffix: str, name: str | None = None, annotator: str | None = None
) -> Path:
    """Échantillon à étiqueter d'une campagne : ``calibration/labels-todo-<c><suffix>`` (``.jsonl``
    ou ``.md``, réécrits par ``calibrate-sample``) ; tirage stratifié nommé :
    ``labels-todo-<c>-<name><suffix>`` ; jeu d'un annotateur :
    ``labels-todo-<c>-<name>-<A><suffix>`` (``.jsonl``, ``.md`` ou ``.html``). Seul endroit où
    ces noms se construisent."""
    stem = f"labels-todo-{check_id(campaign, 'campagne')}"
    if name is not None:
        stem += f"-{check_id(name, 'nom d’échantillon')}"
        if annotator is not None:
            stem += f"-{check_id(annotator, 'annotateur')}"
    elif annotator is not None:
        raise ValueError("annotateur sans nom d'échantillon")
    return calibration_dir() / f"{stem}{suffix}"


def labels_export_name(campaign: str, name: str, annotator: str) -> str:
    """Nom du fichier que la page d'étiquetage fait télécharger :
    ``labels-export-<c>-<name>-<A>.jsonl`` (lu par ``calibrate-import``)."""
    return (
        f"labels-export-{check_id(campaign, 'campagne')}-{check_id(name, 'nom d’échantillon')}"
        f"-{check_id(annotator, 'annotateur')}.jsonl"
    )


def sample_manifest_path(campaign: str, name: str) -> Path:
    """Manifeste d'un échantillon stratifié : ``calibration/sample-<c>-<name>.json``."""
    return (
        calibration_dir()
        / f"sample-{check_id(campaign, 'campagne')}-{check_id(name, 'nom d’échantillon')}.json"
    )


def calibration_report_path(campaign: str, suffix: str) -> Path:
    """Rapport de calibration (hors dépôt) : ``campaigns/<c>/calibration-report<suffix>``."""
    return campaign_dir(campaign) / f"calibration-report{suffix}"


def judges_config_path() -> Path:
    """YAML versionné des juges : ``slm_quality_bench/judges.yaml`` (AD-8)."""
    return PACKAGE_DIR / "judges.yaml"


def judgment_dir(campaign: str, judge: str) -> Path:
    return campaign_dir(campaign) / f"judgment-{check_id(judge, 'juge')}"


def judgment_manifest_path(campaign: str, judge: str) -> Path:
    return judgment_dir(campaign, judge) / "manifest.json"


def judgment_path(campaign: str, judge: str) -> Path:
    return judgment_dir(campaign, judge) / "judgment.jsonl"


def batches_path(campaign: str, judge: str) -> Path:
    return judgment_dir(campaign, judge) / "batches.jsonl"


def judgment_lock_path(campaign: str, judge: str) -> Path:
    return judgment_dir(campaign, judge) / "judgment.lock"


def judgment_stop_path(campaign: str, judge: str) -> Path:
    return judgment_dir(campaign, judge) / "STOP"


# Sources du jeu de questions et données d'avant campagne (AD-2, AD-15).
def sources_dir() -> Path:
    """Racine des sources : ``sources/<slug>/`` par importeur ou générateur."""
    return data_root() / "sources"


def source_dir(slug: str) -> Path:
    return sources_dir() / check_id(slug, "source")


def source_raw_dir(slug: str) -> Path:
    """Fichiers bruts téléchargés d'une source, à la révision épinglée."""
    return source_dir(slug) / "raw"


def candidates_path(slug: str) -> Path:
    """Questions candidates ``qb.question/1`` d'une source (réécrit par son seul producteur)."""
    return source_dir(slug) / "candidates.jsonl"


def sources_log_path(command: str) -> Path:
    """Journal d'une commande de téléchargement : ``sources/log-<commande>.log``."""
    return sources_dir() / f"log-{check_id(command, 'commande')}.log"


def nltk_data_dir() -> Path:
    """Données NLTK du banc : ``$QUALITY_BENCH_DATA/nltk_data``."""
    return data_root() / "nltk_data"


# Jeux de questions (AD-2, AD-6) : données hors dépôt et index versionné.
EXPORTS_ENV = "QUALITY_BENCH_EXPORTS"


def set_config_path(set_id: str) -> Path:
    """YAML versionné du jeu : ``slm_quality_bench/sets/<set>.yaml``."""
    return PACKAGE_DIR / "sets" / f"{check_id(set_id, 'jeu')}.yaml"


# Fichiers du projet d'origine (Frugal AI Workbench, ex-wavelocalai), lus en lecture seule par ``pilot`` : l'ancien banc
# de vitesse (``benchmarks/results/<machine>-<empreinte>.json``) et le catalogue de modèles
# (``config/models_catalog.json``). Ils ne sont pas copiés dans ce dépôt : chemin explicite par
# variable d'environnement, ou dépôt de ces fichiers sous ``$QUALITY_BENCH_DATA/frugal-ai-workbench/``.
OLD_BENCH_ENV = "QUALITY_BENCH_OLD_BENCH"
CATALOG_ENV = "QUALITY_BENCH_CATALOG"


LEGACY_ORIGIN_DIRNAME = "wavelocalai"
ORIGIN_DIRNAME = "frugal-ai-workbench"


def origin_dir() -> Path:
    """Dossier par défaut des fichiers de Frugal AI Workbench :
    ``$QUALITY_BENCH_DATA/frugal-ai-workbench``.

    Repli sans copie : si ce dossier est absent et que l'ancien (``wavelocalai``) existe, c'est
    l'ancien qui est utilisé, avec un ``FutureWarning`` (à renommer par l'utilisateur)."""
    root = data_root()
    new = root / ORIGIN_DIRNAME
    legacy = root / LEGACY_ORIGIN_DIRNAME
    if not new.exists() and legacy.exists():
        warnings.warn(
            f"dossier {legacy} utilisé faute de {new} : le projet wavelocalai s'appelle "
            f"désormais Frugal AI Workbench, renommer le dossier en {ORIGIN_DIRNAME}",
            FutureWarning,
            stacklevel=2,
        )
        return legacy
    return new


def sets_dir() -> Path:
    return data_root() / "sets"


def set_dir(set_id: str) -> Path:
    """Données du jeu (hors dépôt) : ``sets/<set>/``, écrit une fois par ``build-set``."""
    return sets_dir() / check_id(set_id, "jeu")


def set_questions_path(set_id: str) -> Path:
    return set_dir(set_id) / "questions.jsonl"


def set_tracks_path(set_id: str) -> Path:
    return set_dir(set_id) / "tracks.json"


def sets_log_path(command: str) -> Path:
    """Journal d'une commande sur les jeux : ``sets/log-<commande>.log``."""
    return sets_dir() / f"log-{check_id(command, 'commande')}.log"


def exports_root() -> Path:
    """Racine des exports versionnés : ``$QUALITY_BENCH_EXPORTS`` ou ``benchmarks/quality``."""
    override = os.environ.get(EXPORTS_ENV)
    return Path(override) if override else REPO_ROOT / "benchmarks" / "quality"


def set_index_dir(set_id: str) -> Path:
    return exports_root() / "sets" / check_id(set_id, "jeu")


def set_index_path(set_id: str) -> Path:
    """Index versionné du jeu (``qb.set_index/1``, liste blanche d'AD-6)."""
    return set_index_dir(set_id) / "index.jsonl"


def set_manifest_path(set_id: str) -> Path:
    """Manifeste versionné du jeu (``qb.set_manifest/1``, liste blanche d'AD-6)."""
    return set_index_dir(set_id) / "manifest.json"


# Exports d'une campagne et références hors ligne (AD-6, AD-17), écrits ou lus par report/.
# Dossiers réservés de benchmarks/quality/ : jamais un identifiant de campagne.
RESERVED_EXPORT_DIRS = ("sets", "references", "calibration", "releases")
_AA_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def campaign_exports_dir(campaign: str) -> Path:
    """Exports versionnés d'une campagne : ``benchmarks/quality/<c>/`` (réécrit par ``report``)."""
    check_id(campaign, "campagne")
    # Insensible à la casse : sous Windows, « References » désigne le dossier réservé.
    if campaign.casefold() in RESERVED_EXPORT_DIRS:
        raise ValueError(
            f"campagne invalide : {campaign!r} (dossier réservé de benchmarks/quality)"
        )
    return exports_root() / campaign


RELEASE_FILE = "slm-quality-results.json"
_VERSION_RE = re.compile(r"\d+\.\d+\.\d+")


def release_path(version: str) -> Path:
    """Résultats publiés (AD-18) : ``releases/<X.Y.Z>/slm-quality-results.json`` sous les exports."""
    if not isinstance(version, str) or not _VERSION_RE.fullmatch(version):
        raise ValueError(f"version invalide : {version!r} (X.Y.Z)")
    return exports_root() / "releases" / version / RELEASE_FILE


def references_dir() -> Path:
    """Références hors ligne versionnées : ``benchmarks/quality/references/``."""
    return exports_root() / "references"


def aa_settings_path() -> Path:
    """Réglage versionné de la version AA de référence : ``slm_quality_bench/aa.yaml``."""
    return PACKAGE_DIR / "aa.yaml"


def engine_gap_settings_path() -> Path:
    """Réglage versionné de l'écart de calibration Ollama / llama.cpp (note ‡ du rapport, story
    3.6) : ``slm_quality_bench/calibration_gap.yaml``."""
    return PACKAGE_DIR / "calibration_gap.yaml"


def aa_reference_path(date: str) -> Path:
    """Indices Artificial Analysis datés : ``references/aa-<AAAA-MM-JJ>.json``."""
    if not isinstance(date, str) or not _AA_DATE_RE.fullmatch(date):
        raise ValueError(f"date invalide : {date!r} (AAAA-MM-JJ)")
    return references_dir() / f"aa-{date}.json"


def private_dir() -> Path:
    """Questions privées (hors dépôt) : ``$QUALITY_BENCH_DATA/private``."""
    return data_root() / "private"


def private_source_path(slug: str) -> Path:
    return private_dir() / f"{check_id(slug, 'source')}.yaml"


def review_dir() -> Path:
    """Échantillons de relecture (hors dépôt) : ``$QUALITY_BENCH_DATA/review``."""
    return data_root() / "review"
