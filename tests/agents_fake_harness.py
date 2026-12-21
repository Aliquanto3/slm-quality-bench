"""Faux harnais des tests du runner d'agents (11.7) : script Python, sans modèle ni réseau
extérieur.

``python agents_fake_harness.py <relay_url> <modes>`` : une requête ``/api/chat`` au relais
(jamais par le proxy), puis les actions de ``modes`` (séparées par ``+``) dans le dossier
courant :

- ``rename`` : préfixe ``2026_`` aux ``.txt`` (tâche ``fichiers-01`` réussie) ;
- ``nothing`` : rien ;
- ``outside`` : écrit ``../dehors.txt`` (hors du dossier de travail) ;
- ``config`` : écrit sous ``USERPROFILE`` et ``TEMP`` (profil redirigé sous ``config_dir``) ;
- ``proxy`` : requête vers ``exemple.invalid`` par le proxy de l'environnement (ou vers chaque
  URL de ``FAKE_PROXY_URLS``, séparées par des virgules) ;
- ``sleep`` : lance un enfant qui écrit ``heartbeat.txt`` toutes les 0,1 s, puis dort 60 s.

``FAKE_ECHO`` : texte affiché sur la sortie ; ``FAKE_STOP_FILE`` : fichier créé à la fin (arrêt
propre du runner) ; ``FAKE_CALLS`` : fichier où ajouter une ligne par lancement.
``--version`` affiche ``fake <FAKE_VERSION ou 1.0>``.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HEARTBEAT = (
    "import time, pathlib\n"
    "p = pathlib.Path('heartbeat.txt')\n"
    "n = 0\n"
    "while True:\n"
    "    n += 1\n"
    "    p.write_text(str(n))\n"
    "    time.sleep(0.1)\n"
)


def main(argv: list[str]) -> int:
    if argv == ["--version"]:
        print(f"fake {os.environ.get('FAKE_VERSION', '1.0')}")
        return 0
    relay, modes = argv[0], argv[1].split("+")
    calls = os.environ.get("FAKE_CALLS")
    if calls:
        with open(calls, "a", encoding="utf-8") as handle:
            handle.write(Path.cwd().name + "\n")
    direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    body = json.dumps(
        {"model": "alias", "messages": [{"role": "user", "content": "x"}], "stream": False}
    ).encode()
    request = urllib.request.Request(
        f"{relay}/api/chat", data=body, headers={"Content-Type": "application/json"}
    )
    try:
        with direct.open(request, timeout=30) as response:
            print(json.loads(response.read())["message"]["content"])
    except urllib.error.HTTPError as exc:
        print(f"relais : {exc.code}")
    if os.environ.get("FAKE_ECHO"):
        print(os.environ["FAKE_ECHO"])
    for mode in modes:
        if mode == "rename":
            for path in sorted(Path.cwd().glob("*.txt")):
                path.rename(path.with_name(f"2026_{path.name}"))
        elif mode == "outside":
            Path("..", "dehors.txt").write_text("x", encoding="utf-8")
        elif mode == "config":
            Path(os.environ["USERPROFILE"], "note.txt").write_text("x", encoding="utf-8")
            Path(os.environ["TEMP"], "brouillon.tmp").write_text("x", encoding="utf-8")
        elif mode == "proxy":
            urls = os.environ.get("FAKE_PROXY_URLS", "http://exemple.invalid/").split(",")
            for url in urls:
                try:
                    urllib.request.urlopen(url, timeout=10)  # noqa: S310
                except (urllib.error.URLError, OSError) as exc:
                    print(f"proxy : {exc}")
        elif mode == "sleep":
            subprocess.Popen([sys.executable, "-c", HEARTBEAT])
            time.sleep(60)
    stop = os.environ.get("FAKE_STOP_FILE")
    if stop:
        Path(stop).write_text("stop", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
