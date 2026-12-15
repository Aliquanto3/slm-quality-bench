"""Lanceur de l'essai des modèles de décision de 2 à 5 B servis par llama-server (b13097).

Pour chaque modèle : prend machine.lock (AD-12), décharge les modèles qu'Ollama aurait chargés
(keep_alive: 0, consigné), contrôle le sha256 du GGUF, lance llama-server avec les arguments du
juge du banc (story F : -c 8192 -ngl <ngl> --parallel 1 --host 127.0.0.1, plus --device none
si ngl vaut 0), mesure le chargement (lancement → /health 200), sonde /v1/systemone (501 =
GGUF sans métadonnée decision.type : noté, modèle suivant), lance essai_decision.py contre ce
serveur, puis arrête le serveur par son pid. Une passe processeur dépassant --cpu-budget-s est
interrompue et notée. Prévu pour tourner dans un processus détaché (Start-Process).

Usage : python -I essai_llamacpp.py --out-dir <data/.../essai-decision-2-5b> --machine-lock
<data/.../machine.lock> --binary <llama-server.exe> --run id=chemin.gguf=sha256=ngl ...
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from slm_quality_bench.common.locks import FileLock

OLLAMA = "http://127.0.0.1:11434"
HERE = Path(__file__).resolve().parent


def log(out: Path, message: str) -> None:
    line = f"{dt.datetime.now().isoformat(timespec='seconds')} {message}"
    print(line, flush=True)
    with open(out / "essai.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def http(url: str, body: dict | None = None, timeout: float = 30) -> tuple[int, str]:
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode(errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(errors="replace")
    except (urllib.error.URLError, OSError) as e:
        return 0, str(e)


def unload_ollama(out: Path) -> None:
    status, raw = http(OLLAMA + "/api/ps")
    if status != 200:
        log(out, f"ollama /api/ps injoignable ({status}) : rien à décharger")
        return
    for model in json.loads(raw).get("models", []):
        name = model["name"]
        st, _ = http(OLLAMA + "/api/generate", {"model": name, "keep_alive": 0})
        if st != 200:
            st, _ = http(OLLAMA + "/api/embed", {"model": name, "input": "", "keep_alive": 0})
        log(
            out,
            f"ollama : {name} chargé ({model.get('size_vram')} o sur la carte), déchargé ({st})",
        )
    for _ in range(30):
        status, raw = http(OLLAMA + "/api/ps")
        if status != 200 or not json.loads(raw).get("models"):
            return
        time.sleep(1)
    log(out, f"ollama : modèles encore chargés après 30 s : {raw[:200]}")


def vram_used_mib() -> int:
    out = subprocess.run(
        ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
        capture_output=True,
        text=True,
    ).stdout
    return int(out.split()[0])


def ollama_loaded() -> list[str]:
    status, raw = http(OLLAMA + "/api/ps")
    return [m["name"] for m in json.loads(raw).get("models", [])] if status == 200 else []


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 24), b""):
            h.update(chunk)
    return h.hexdigest()


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def stop(proc: subprocess.Popen) -> None:
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(30)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(30)


# Texte inventé, répété pour les sondes longues (diagnostic de la taille de lot physique).
FILLER = (
    "Le service informatique rappelle que les postes doivent être redémarrés chaque vendredi "
    "soir afin d'appliquer les mises à jour, et que toute anomalie se signale par un ticket. "
)


def long_probes(base: str, run_id: str) -> list[dict]:
    """Sondes /v1/systemone d'environ 300, 700, 1 500 et 4 000 tokens d'entrée."""
    results = []
    for repeat in (8, 20, 45, 120):
        body = {
            "model": run_id,
            "state": FILLER * repeat,
            "questions": {
                "q0": {
                    "type": "noul",
                    "instructions": "Le texte parle de mises à jour.",
                    "criteria": {"true": "Oui.", "false": "Non."},
                }
            },
        }
        t0 = time.perf_counter()
        status, raw = http(base + "/v1/systemone", body, timeout=600)
        tokens = None
        if status == 200:
            tokens = json.loads(raw).get("usage", {}).get("input_tokens")
        results.append(
            {
                "repeat": repeat,
                "status": status,
                "input_tokens": tokens,
                "seconds": round(time.perf_counter() - t0, 2),
                "error": None if status == 200 else raw[:200],
                "vram_mib": vram_used_mib(),
            }
        )
    return results


def run_one(a, out: Path, run_id: str, gguf: Path, expected: str, ngl: int) -> None:
    label = "gpu" if ngl > 0 else "cpu"
    tag = f"{label}-{run_id}{a.tag_suffix}"
    summary: dict = {"id": run_id, "label": label, "ngl": ngl, "gguf": gguf.name}
    log(out, f"début {tag}")
    if not gguf.exists():
        summary["error"] = "GGUF absent"
        log(out, f"{tag} : GGUF absent, passé")
        return finish(out, tag, summary)
    actual = sha256(gguf)
    summary["sha256_ok"] = actual == expected
    if actual != expected:
        log(out, f"{tag} : sha256 différent ({actual}), passé")
        return finish(out, tag, summary)
    unload_ollama(out)
    port = free_port()
    argv = [a.binary, "-m", str(gguf), "-c", str(a.ctx), "-ngl", str(ngl), "--parallel", "1"]
    argv += ["--host", "127.0.0.1", "--port", str(port)]
    if ngl == 0:
        argv += ["--device", "none"]
    argv += a.extra.split()
    summary["argv"] = [Path(argv[0]).name, *argv[1:2], gguf.name, *argv[3:]]
    time.sleep(3)
    summary["vram_before_launch_mib"] = vram_used_mib()
    with open(out / f"{tag}-server.log", "w", encoding="utf-8") as srv_log:
        t0 = time.perf_counter()
        proc = subprocess.Popen(argv, stdout=srv_log, stderr=subprocess.STDOUT)
    base = f"http://127.0.0.1:{port}"
    summary["pid"] = proc.pid
    try:
        while time.perf_counter() - t0 < a.wait_s:
            if proc.poll() is not None:
                summary["error"] = f"llama-server sorti au chargement (code {proc.returncode})"
                log(out, f"{tag} : {summary['error']}")
                return finish(out, tag, summary)
            if http(base + "/health", timeout=5)[0] == 200:
                break
            time.sleep(0.5)
        else:
            summary["error"] = f"/health non prêt après {a.wait_s} s"
            log(out, f"{tag} : {summary['error']}")
            return finish(out, tag, summary)
        summary["load_s"] = round(time.perf_counter() - t0, 2)
        summary["vram_loaded_mib"] = vram_used_mib()
        status, raw = http(
            base + "/v1/systemone",
            {
                "model": run_id,
                "state": "Bonjour, la réunion est déplacée à jeudi.",
                "questions": {
                    "q0": {
                        "type": "noul",
                        "instructions": "Le message annonce un changement de date.",
                        "criteria": {"true": "Oui.", "false": "Non."},
                    }
                },
            },
            timeout=600,
        )
        summary["probe"] = {"status": status, "body": raw[:300] if status != 200 else None}
        if status != 200:
            log(out, f"{tag} : sonde /v1/systemone statut {status}, passé")
            return finish(out, tag, summary)
        if a.long_probes_only:
            summary["long_probes"] = long_probes(base, run_id)
            return finish(out, tag, summary)
        cmd = [sys.executable, "-I", str(HERE / "essai_decision.py"), "--model", run_id]
        cmd += ["--label", label, "--rounds", str(a.rounds), "--base", base]
        cmd += ["--server", "llamacpp", "--pid", str(proc.pid), "--out", str(out / f"{tag}.json")]
        budget = a.cpu_budget_s if ngl == 0 else None
        try:
            with open(out / f"{tag}-essai.log", "w", encoding="utf-8") as essai_log:
                t1 = time.perf_counter()
                subprocess.run(cmd, stdout=essai_log, stderr=subprocess.STDOUT, timeout=budget)
            summary["essai_s"] = round(time.perf_counter() - t1, 1)
        except subprocess.TimeoutExpired:
            summary["error"] = f"passe interrompue après {budget} s"
            log(out, f"{tag} : {summary['error']}")
    finally:
        summary["ollama_loaded_after"] = ollama_loaded()
        stop(proc)
        log(out, f"{tag} : serveur pid {proc.pid} arrêté")
    finish(out, tag, summary)


def finish(out: Path, tag: str, summary: dict) -> None:
    with open(out / f"{tag}-lanceur.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    log(out, f"fin {tag}")
    time.sleep(5)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--machine-lock", required=True)
    ap.add_argument("--binary", required=True)
    ap.add_argument("--ctx", type=int, default=8192)
    ap.add_argument("--rounds", type=int, default=5)
    ap.add_argument("--wait-s", type=float, default=600)
    ap.add_argument("--cpu-budget-s", type=float, default=900)
    ap.add_argument("--extra", default="", help="arguments ajoutés à llama-server")
    ap.add_argument("--tag-suffix", default="")
    ap.add_argument("--long-probes-only", action="store_true")
    ap.add_argument("--run", action="append", required=True, help="id=gguf=sha256=ngl")
    a = ap.parse_args()
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with FileLock(a.machine_lock):
        log(out, "essai lancé (machine.lock pris)")
        for spec in a.run:
            run_id, gguf, expected, ngl = spec.split("=")
            run_one(a, out, run_id, Path(gguf), expected, int(ngl))
        log(out, "essai fini")


if __name__ == "__main__":
    main()
