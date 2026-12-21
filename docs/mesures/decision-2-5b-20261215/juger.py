"""Note de juge des modèles de décision de 2 à 5 B (essai du 2026-12-15).

Pour chaque juge : décharge les modèles qu'Ollama a chargés (keep_alive: 0, consigné), attend
que /api/ps soit vide, puis lance aussitôt ``judge`` (le banc prend machine.lock, contrôle
/api/ps, lance llama-server, juge et l'arrête). Une application du poste recharge parfois de
petits modèles dans Ollama entre les deux : le banc refuse alors le lancement (« modèle(s)
chargé(s) dans Ollama ») et le juge est relancé, 20 fois au plus. À lancer dans un processus
détaché (Start-Process) avec QUALITY_BENCH_DATA ; journal sous
$QUALITY_BENCH_DATA/review/essai-decision-2-5b/.

Usage : python -I juger.py --campaign pilot-20261017 juge…
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

OLLAMA = "http://127.0.0.1:11434"
REFUSED = "dans Ollama autre(s) que le juge"


def post(path: str, body: dict | None = None) -> dict | None:
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(OLLAMA + path, data, {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode() or "{}")
    except urllib.error.URLError, OSError, ValueError:
        return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--campaign", required=True)
    ap.add_argument("--tries", type=int, default=20)
    ap.add_argument("judges", nargs="+")
    a = ap.parse_args()
    out = Path(os.environ["QUALITY_BENCH_DATA"]) / "review" / "essai-decision-2-5b"
    out.mkdir(parents=True, exist_ok=True)

    def log(message: str) -> None:
        with open(out / "juger.log", "a", encoding="utf-8") as f:
            f.write(f"{dt.datetime.now().isoformat(timespec='seconds')} {message}\n")

    for judge in a.judges:
        for attempt in range(1, a.tries + 1):
            for model in (post("/api/ps") or {}).get("models", []):
                name = model["name"]
                ok = post("/api/generate", {"model": name, "keep_alive": 0}) is not None
                if not ok:
                    ok = (
                        post("/api/embed", {"model": name, "input": "", "keep_alive": 0})
                        is not None
                    )
                log(f"ollama : {name} chargé avant {judge}, déchargé ({'ok' if ok else 'échec'})")
            for _ in range(60):  # le déchargement n'est pas immédiat : attendre /api/ps vide
                if not (post("/api/ps") or {}).get("models"):
                    break
                time.sleep(0.5)
            log(f"début {judge} (essai {attempt})")
            judge_log = out / f"judge-{judge}.log"
            start = judge_log.stat().st_size if judge_log.exists() else 0
            t0 = time.perf_counter()
            with open(judge_log, "a", encoding="utf-8") as f:
                code = subprocess.run(
                    [sys.executable, "-m", "slm_quality_bench", "judge"]
                    + ["--campaign", a.campaign, "--judge", judge],
                    stdout=f,
                    stderr=subprocess.STDOUT,
                    env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                ).returncode
            log(f"fin {judge} code {code} durée {round(time.perf_counter() - t0)} s")
            with open(judge_log, "rb") as f:
                f.seek(start)
                text = f.read().decode("utf-8", errors="replace")
            if code == 0 or REFUSED not in text:
                break
            time.sleep(2)
    log("jugements finis")


if __name__ == "__main__":
    main()
