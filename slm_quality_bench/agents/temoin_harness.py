"""Harnais témoin du banc : boucle d'outils minimale sur l'API native d'Ollama (``/api/chat``),
trois outils, consignes courtes. Porté de l'essai du 2026-12-20 (``temoin.py``).

Lancé par ``sys.executable -m slm_quality_bench.agents.temoin_harness <url> <modèle> <consigne>
[--num-ctx N]`` dans le dossier de travail du passage ; ``<url>`` est le relais. Il ne parle qu'à
cette adresse. ``--version`` affiche la version du témoin.

Exception à AD-9 (AD-21) : le témoin est un harnais comme les autres ; il construit ses requêtes
lui-même et les adresse au relais, jamais à Ollama, sans passer par ``ollama/client.py``."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import httpx2

VERSION = "1"
MAX_TURNS = 10
TOOL_OUTPUT_CHARS = 4000
COMMAND_TIMEOUT_S = 60
REQUEST_TIMEOUT_S = 600.0
DEFAULT_NUM_CTX = 16384

SYSTEM_TEMPLATE = (
    "Tu es un assistant qui agit sur l'ordinateur avec des outils. Dossier de travail : "
    "{cwd}. Utilise les outils, puis réponds en une phrase quand c'est fait."
)


def _tool(name: str, description: str, props: dict[str, str]) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": {k: {"type": "string", "description": v} for k, v in props.items()},
                "required": list(props),
            },
        },
    }


SHELL = "PowerShell" if os.name == "nt" else "sh"
TOOLS = [
    _tool("read_file", "Lit un fichier texte.", {"path": "chemin du fichier"}),
    _tool(
        "write_file",
        "Écrit un fichier texte (le remplace).",
        {"path": "chemin du fichier", "content": "contenu complet"},
    ),
    _tool("run_command", f"Lance une commande {SHELL} et rend sa sortie.", {"command": "commande"}),
]


def shell_argv(command: str) -> list[str]:
    if os.name == "nt":
        return ["powershell", "-NoProfile", "-Command", command]
    return ["sh", "-c", command]


def run_tool(name: str, args: dict[str, Any] | str) -> str:
    """Exécute un outil ; une erreur est rendue au modèle comme texte, comme dans l'essai.

    Arguments en chaîne JSON décodés, comme dans l'essai ; une chaîne illisible est rendue au
    modèle comme erreur (l'essai, lui, s'arrêtait). ``run_command`` décode la sortie avec
    l'encodage de la locale, comme l'essai, mais remplace un octet illisible au lieu d'échouer."""
    try:
        if isinstance(args, str):
            args = json.loads(args)
        if name == "read_file":
            return Path(args["path"]).read_text(encoding="utf-8")[:TOOL_OUTPUT_CHARS]
        if name == "write_file":
            # newline="" : les fins de ligne du modèle sont écrites telles quelles (pas de CRLF imposé).
            Path(args["path"]).write_text(args["content"], encoding="utf-8", newline="")
            return "écrit"
        if name == "run_command":
            done = subprocess.run(
                shell_argv(args["command"]),
                capture_output=True,
                text=True,
                errors="replace",
                timeout=COMMAND_TIMEOUT_S,
            )
            return (done.stdout + done.stderr)[:TOOL_OUTPUT_CHARS]
    except Exception as exc:  # noqa: BLE001 - l'erreur de l'outil est la réponse au modèle
        return f"erreur : {exc}"
    return f"outil inconnu : {name}"


def run(
    base: str,
    model: str,
    task: str,
    num_ctx: int = DEFAULT_NUM_CTX,
    *,
    transport: httpx2.BaseTransport | None = None,
) -> str:
    """Boucle d'outils ; rend la dernière réponse du modèle."""
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_TEMPLATE.format(cwd=Path.cwd())},
        {"role": "user", "content": task},
    ]
    answer = ""
    with httpx2.Client(timeout=REQUEST_TIMEOUT_S, transport=transport) as client:
        for _ in range(MAX_TURNS):
            body = {
                "model": model,
                "messages": messages,
                "tools": TOOLS,
                "stream": False,
                "think": False,
                "options": {"num_ctx": num_ctx},
            }
            response = client.post(f"{base.rstrip('/')}/api/chat", json=body)
            response.raise_for_status()
            message = response.json()["message"]
            messages.append(message)
            calls = message.get("tool_calls") or []
            if not calls:
                answer = message.get("content", "")
                break
            for call in calls:
                function = call["function"]
                args = function.get("arguments") or {}
                output = run_tool(function["name"], args)
                messages.append({"role": "tool", "tool_name": function["name"], "content": output})
    return answer


def main(argv: list[str]) -> int:
    if argv == ["--version"]:
        print(f"temoin {VERSION}")
        return 0
    num_ctx = DEFAULT_NUM_CTX
    if "--num-ctx" in argv:
        index = argv.index("--num-ctx")
        num_ctx = int(argv[index + 1])
        argv = argv[:index] + argv[index + 2 :]
    if len(argv) != 3:
        print("usage : temoin_harness <url> <modèle> <consigne> [--num-ctx N]", file=sys.stderr)
        return 2
    print(run(argv[0], argv[1], argv[2], num_ctx))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
