"""Journaux des ``llama-server`` d'une campagne (``campaigns/<c>/llamacpp-<n>.log``, AD-19) :
numérotation qui ne réécrit jamais un journal existant, et lecture des faits que `precheck`
et `status` y trouvent. Lecture seule ; aucun contenu de requête ni de réponse n'est lu.

Format lu (llama-server b13097, lancé avec ``-lv 4`` : sans ce niveau de verbosité, les lignes de
déchargement sont absentes du journal et les couches sur le GPU restent inconnues) :

- ``load_tensors: offloaded 37/37 layers to GPU`` : couches sur le GPU / couches du modèle ;
- ``srv    load_model: loading model '<chemin du GGUF>'`` ;
- ``llama_context: n_ctx         = 8192`` : contexte (``-c``) du serveur.
"""

from __future__ import annotations

import re
from pathlib import Path

LOG_RE = re.compile(r"llamacpp-(\d+)\.log")
GPU_LAYERS_RE = re.compile(r"offloaded\s+(\d+)\s*/\s*(\d+)\s+layers\s+to\s+GPU")
MODEL_RE = re.compile(r"loading model '([^'\r\n]+)'")
N_CTX_RE = re.compile(r"llama_context:\s+n_ctx\s*=\s*(\d+)")
READ_LIMIT = 4 * 1024 * 1024  # les lignes utiles sont au début du journal


def log_name(number: int) -> str:
    return f"llamacpp-{number}.log"


def list_logs(campaign_dir: Path) -> list[tuple[int, Path]]:
    """Journaux ``llamacpp-<n>.log`` du dossier, par numéro croissant (vide si absent)."""
    try:
        entries = list(Path(campaign_dir).iterdir())
    except OSError:
        return []
    found = []
    for entry in entries:
        match = LOG_RE.fullmatch(entry.name)
        if match:
            found.append((int(match.group(1)), entry))
    return sorted(found)


def next_log_number(campaign_dir: Path) -> int:
    """Premier numéro libre : au-dessus de tout journal existant (une reprise ne réécrit pas les
    journaux de l'exécution précédente)."""
    logs = list_logs(campaign_dir)
    return logs[-1][0] + 1 if logs else 1


def _read(path: Path) -> str | None:
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return handle.read(READ_LIMIT)
    except OSError:
        return None


def gpu_layers(path: Path) -> tuple[int, int] | None:
    """``(couches sur le GPU, couches du modèle)`` lues dans le journal ; ``None`` si le fichier
    ou la ligne est absent."""
    text = _read(path)
    match = GPU_LAYERS_RE.search(text) if text else None
    return (int(match.group(1)), int(match.group(2))) if match else None


def served_pair(path: Path) -> tuple[str | None, int | None]:
    """``(chemin du GGUF, n_ctx)`` du serveur du journal ; ``None`` pour chaque valeur absente."""
    text = _read(path)
    if not text:
        return None, None
    model, ctx = MODEL_RE.search(text), N_CTX_RE.search(text)
    return (model.group(1) if model else None), (int(ctx.group(1)) if ctx else None)
