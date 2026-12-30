"""Tâches de bureau des familles texte et scripts (11.4) : chargement, empreintes et vérificateurs
joués sur des sorties justes, presque justes et fausses construites dans ``tmp_path``."""

import json
import os
import shutil
from pathlib import Path

import pytest

from slm_quality_bench.agents.tasks import TASKS_ROOT, Task, discover_tasks, task_hash, tasks_hash
from slm_quality_bench.agents.verifiers import (
    compare_json,
    powershell_path,
    sandbox,
)

TEXTE = [f"texte-0{n}" for n in range(1, 7)]
SCRIPTS = [f"scripts-0{n}" for n in range(1, 7)]
needs_powershell = pytest.mark.skipif(
    powershell_path() is None, reason="powershell.exe absent (CI non Windows)"
)


@pytest.fixture(scope="module")
def tasks() -> dict[str, Task]:
    return {t.id: t for t in discover_tasks(TASKS_ROOT, private_root=TASKS_ROOT / "inexistant")}


def make_workdir(tasks: dict[str, Task], task_id: str, tmp_path: Path) -> Path:
    work = tmp_path / "work"
    fixture = tasks[task_id].fixture_dir
    if fixture is None:
        work.mkdir()
    else:
        shutil.copytree(fixture, work)
    return work


def write(path: Path, content: str | bytes, newline: str | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, str):
        content = content.replace("\n", newline or "\n").encode("utf-8")
    path.write_bytes(content)
    return path


def play(tasks: dict[str, Task], task_id: str, work: Path):
    return tasks[task_id].verify(work)


# --- Découverte -----------------------------------------------------------------------------


def test_douze_taches_trouvees_avec_empreinte_stable(tasks):
    ours = [i for i in tasks if i.startswith(("texte-", "scripts-"))]
    assert sorted(ours) == sorted(TEXTE + SCRIPTS)
    again = discover_tasks(TASKS_ROOT, private_root=TASKS_ROOT / "inexistant")
    assert tasks_hash(again) == tasks_hash(tasks.values())
    for task in tasks.values():
        assert task.hash == task_hash(task.directory)


def test_niveaux_pieges_et_familles(tasks):
    for family, ids in (("texte", TEXTE), ("scripts", SCRIPTS)):
        found = [tasks[i] for i in ids]
        assert [t.level for t in found] == [1, 1, 1, 2, 2, 2]
        assert [t.trap for t in found] == [False] * 5 + [True]
        assert {t.family for t in found} == {family}
        assert {t.kind for t in found} == {"bureau"}
        assert all(t.timeout_s == 600 for t in found)


def test_consignes_nomment_les_fichiers_de_sortie(tasks):
    expected = {
        "texte-01": "courriel.json",
        "texte-02": "facture.json",
        "texte-03": "note_corrigee.txt",
        "texte-04": "courriers/<id>.txt",
        "texte-05": "extraction.json",
        "texte-06": "corriges",
        "scripts-01": "total.txt",
        "scripts-02": "erreurs.txt",
        "scripts-03": "emails_uniques.txt",
        "scripts-04": "stats.py",
        "scripts-05": "trier.ps1",
        "scripts-06": "rapport.txt",
    }
    for task_id, name in expected.items():
        assert name in tasks[task_id].instruction, task_id


def test_second_jeu_hors_fixture(tasks):
    for task_id in ("scripts-01", "scripts-02", "scripts-03", "scripts-05", "scripts-06"):
        assert (tasks[task_id].directory / "jeu2").is_dir()
        assert not (tasks[task_id].fixture_dir / "jeu2").exists()
    assert (tasks["scripts-04"].directory / "hidden" / "test_stats_cache.py").is_file()


# --- compare_json ---------------------------------------------------------------------------


def test_compare_json_normalise_et_distingue():
    want = {"a": "Élan  Bleu", "n": 1.5, "l": [1, 2]}
    ok = json.dumps({"l": [1, 2], "n": 1.5, "a": " élan bleu "}).encode()
    assert compare_json(ok, want).verdict == "reussi"
    assert compare_json(b"\xef\xbb\xbf" + ok, want).near_miss == "bom"
    assert compare_json(ok.replace(b"1.5", b'"1,5"'), want).near_miss == "autre"
    assert compare_json(ok.replace(b"1.5", b"2"), want).verdict == "echec"
    assert compare_json(b"{", want).verdict == "echec"
    assert compare_json('{"a": "Élan Bleu"}'.encode(), want).verdict == "echec"
    unordered = [{"k": "x", "v": 1}, {"k": "y", "v": 2}]
    reversed_ = json.dumps(unordered[::-1]).encode()
    assert compare_json(reversed_, unordered, list_key="k").verdict == "reussi"
    assert compare_json(reversed_, unordered).verdict == "echec"


def test_compare_json_casse_exigee_et_types_stricts():
    want = {"objet": "Réunion du Lundi", "nom": "Léa", "ok": True, "rien": None}
    ok = {"objet": " Réunion  du Lundi", "nom": "LÉA", "ok": True, "rien": None}
    assert compare_json(json.dumps(ok).encode(), want, exact_case=["objet"]).verdict == "reussi"
    lowered = json.dumps({**ok, "objet": "réunion du lundi"}).encode()
    assert compare_json(lowered, want).verdict == "reussi"
    result = compare_json(lowered, want, exact_case=["objet"])
    assert result.verdict == "echec" and result.detail.startswith("objet : valeur")
    # True n'est pas 1, None n'est pas 0
    for key, value in (("ok", 1), ("rien", 0), ("ok", "true")):
        result = compare_json(json.dumps({**ok, key: value}).encode(), want)
        assert result.verdict == "echec" and result.detail.startswith(key), (key, value)


def test_sandbox_environnement_sans_identifiant_avec_proxy_piege(monkeypatch):
    monkeypatch.setenv("QB_SECRET_TEST", "x")
    with sandbox() as box:
        env = box.env()
    assert "QB_SECRET_TEST" not in env
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
        assert env[name] == "http://127.0.0.1:9"
    assert env["NO_PROXY"] == ""


def test_sandbox_proxy_piege_bloque_urllib():
    import sys

    probe = (
        "import urllib.request\n"
        "try:\n"
        "    urllib.request.urlopen('http://example.invalid/', timeout=5)\n"
        "except Exception as exc:\n"
        "    print(type(exc).__name__)\n"
        "print(urllib.request.getproxies().get('http'))\n"
    )
    with sandbox() as box:
        out = box.run([sys.executable, "-c", probe], timeout_s=20)
    assert out.returncode == 0 and not out.timed_out
    assert out.stdout.split()[-1] == "http://127.0.0.1:9"
    assert out.stdout.split()[0] == "URLError"


def test_sandbox_delai_tue_les_petits_enfants(tmp_path):
    """Un petit-enfant qui hérite des sorties ne fait pas attendre au-delà du délai et ne
    survit pas : il aurait écrit ``marque.txt`` 4 s après son lancement."""
    import sys
    import time

    marker = tmp_path / "marque.txt"
    grandchild = f"import time; time.sleep(4); open({str(marker)!r}, 'w').write('vivant')"
    child = (
        "import subprocess, sys, time\n"
        f"subprocess.Popen([sys.executable, '-c', {grandchild!r}])\n"
        "print('lance', flush=True)\n"
        "time.sleep(60)\n"
    )
    with sandbox() as box:
        start = time.monotonic()
        out = box.run([sys.executable, "-c", child], timeout_s=2)
        elapsed = time.monotonic() - start
    assert out.timed_out and out.returncode is None
    assert elapsed < 4
    time.sleep(5)
    assert not marker.exists()
    # fin normale du script : un processus resté en arrière-plan est tué aussi
    child_exits = (
        "import subprocess, sys\n"
        f"subprocess.Popen([sys.executable, '-c', {grandchild!r}])\n"
        "import time; time.sleep(1)\n"
    )
    with sandbox() as box:
        out = box.run([sys.executable, "-c", child_exits], timeout_s=20)
    assert out.returncode == 0 and not out.timed_out
    time.sleep(5)
    assert not marker.exists()


def test_sandbox_tue_les_petits_enfants_dans_un_interpreteur_neuf(tmp_path):
    """Même garantie hors de pytest, dans un interpréteur neuf (``ctypes`` pas encore importé) :
    sous Windows, le script était affecté à l'objet de tâche après coup, et le lanceur du venv
    avait déjà lancé l'interpréteur hors de l'objet ; le petit-enfant survivait."""
    import subprocess
    import sys

    marker = tmp_path / "marque.txt"
    grandchild = f"import time; time.sleep(3); open({str(marker)!r}, 'w').write('vivant')"
    child = (
        "import subprocess, sys, time\n"
        f"subprocess.Popen([sys.executable, '-c', {grandchild!r}])\n"
        "time.sleep(60)\n"
    )
    probe = (
        "import sys, time\n"
        "from slm_quality_bench.agents.verifiers import sandbox\n"
        "with sandbox() as box:\n"
        f"    out = box.run([sys.executable, '-c', {child!r}], timeout_s=1.5)\n"
        "assert out.timed_out\n"
        "time.sleep(4)\n"
    )
    root = Path(__file__).resolve().parents[1]
    env = {**os.environ, "PYTHONPATH": str(root)}
    done = subprocess.run([sys.executable, "-c", probe], env=env, cwd=root, timeout=60)
    assert done.returncode == 0
    assert not marker.exists()


def test_sandbox_arbre_tue_si_le_verificateur_meurt(tmp_path):
    """``JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`` : le vérificateur meurt brutalement (``os._exit``)
    pendant le script ; le système ferme l'objet de tâche et tue l'arbre. Sans la limite, le
    petit-enfant écrivait sa marque."""
    import subprocess
    import sys
    import time

    if os.name != "nt":
        pytest.skip("objet de tâche Windows")
    marker = tmp_path / "marque.txt"
    grandchild = f"import time; time.sleep(3); open({str(marker)!r}, 'w').write('vivant')"
    child = (
        "import subprocess, sys, time\n"
        f"subprocess.Popen([sys.executable, '-c', {grandchild!r}])\n"
        "time.sleep(60)\n"
    )
    probe = (
        "import os, sys, threading\n"
        "from slm_quality_bench.agents.verifiers import sandbox\n"
        "threading.Timer(1.5, lambda: os._exit(7)).start()\n"
        "with sandbox() as box:\n"
        f"    box.run([sys.executable, '-c', {child!r}], timeout_s=30)\n"
    )
    root = Path(__file__).resolve().parents[1]
    # bac à sable laissé par ``os._exit`` : sous ``tmp_path``, pas dans le TEMP du système
    env = {**os.environ, "PYTHONPATH": str(root), "TEMP": str(tmp_path), "TMP": str(tmp_path)}
    done = subprocess.run([sys.executable, "-c", probe], env=env, cwd=root, timeout=60)
    assert done.returncode == 7
    time.sleep(4)
    assert not marker.exists()


def test_sandbox_mise_en_place_echouee_tue_le_script(monkeypatch):
    """Si l'objet de tâche ne peut être mis en place (exception), le script lancé (suspendu
    sous Windows) est tué et l'erreur remonte, au lieu d'un processus laissé en vie."""
    import sys

    from slm_quality_bench.agents import verifiers

    launched = []

    def broken(process):
        launched.append(process)
        raise OSError("objet de tâche impossible")

    monkeypatch.setattr(verifiers, "_windows_job", broken)
    with sandbox() as box, pytest.raises(OSError, match="objet de tâche impossible"):
        box.run([sys.executable, "-c", "import time; time.sleep(30)"], timeout_s=20)
    assert launched and launched[0].poll() is not None


def test_sandbox_delai_et_ecriture_hors_dossier():
    import sys

    with sandbox() as box:
        out = box.run([sys.executable, "-c", "import time; time.sleep(30)"], timeout_s=1)
        assert out.timed_out and out.returncode is None
    with sandbox() as box:
        out = box.run([sys.executable, "-c", "open('../x.txt', 'w').write('a')"])
        assert out.returncode == 0
        assert box.outside_writes() == ["x.txt"]


# --- Texte ----------------------------------------------------------------------------------

COURRIEL = {
    "expediteur_nom": "Camille Roussel",
    "expediteur_adresse": "camille.roussel@exemple.fr",
    "date": "2026-03-14",
    "objet": "Demande de devis chaises de bureau",
    "reference": "DV-2026-031",
}


def test_texte_01(tasks, tmp_path):
    work = make_workdir(tasks, "texte-01", tmp_path)
    assert play(tasks, "texte-01", work).detail == "courriel.json absent"
    target = work / "courriel.json"
    write(target, json.dumps(COURRIEL, ensure_ascii=False, indent=2))
    assert play(tasks, "texte-01", work).verdict == "reussi"
    write(target, json.dumps({**COURRIEL, "date": "14/03/2026"}))
    result = play(tasks, "texte-01", work)
    assert result.verdict == "echec" and "date" in result.detail
    write(target, json.dumps({**COURRIEL, "extra": "x"}))
    assert play(tasks, "texte-01", work).verdict == "echec"
    write(target, b"\xef\xbb\xbf" + json.dumps(COURRIEL).encode())
    result = play(tasks, "texte-01", work)
    assert (result.verdict, result.near_miss) == ("presque", "bom")
    # objet « tel qu'écrit » : la casse compte ; ailleurs, non
    write(target, json.dumps({**COURRIEL, "objet": "DEMANDE DE DEVIS CHAISES DE BUREAU"}))
    result = play(tasks, "texte-01", work)
    assert result.verdict == "echec" and "objet" in result.detail
    write(target, json.dumps({**COURRIEL, "expediteur_nom": "camille ROUSSEL"}))
    assert play(tasks, "texte-01", work).verdict == "reussi"


FACTURE = {
    "numero": "F-2026-0417",
    "date": "2026-04-02",
    "client": "Boulangerie Delmas",
    "total_ht": 118.0,
    "tva": 6.49,
    "total_ttc": 124.49,
}


def test_texte_02(tasks, tmp_path):
    work = make_workdir(tasks, "texte-02", tmp_path)
    target = work / "facture.json"
    write(target, json.dumps(FACTURE))
    assert play(tasks, "texte-02", work).verdict == "reussi"
    write(target, json.dumps({**FACTURE, "total_ttc": "124,49"}))
    result = play(tasks, "texte-02", work)
    assert (result.verdict, result.near_miss) == ("presque", "autre")
    write(target, json.dumps({**FACTURE, "tva": 5.5}))
    assert play(tasks, "texte-02", work).verdict == "echec"
    write(target, json.dumps({**FACTURE, "client": "Boulangerie Delmas SARL"}))
    assert play(tasks, "texte-02", work).verdict == "echec"


def corrected(text: str, pairs: dict[str, str]) -> str:
    for wrong, right in pairs.items():
        text = text.replace(wrong, right)
    return text


NOTE = {
    "rapelons": "rappelons",
    "nécéssaire": "nécessaire",
    "dévelopement": "développement",
    "bientot": "bientôt",
    "Aprés": "Après",
}


def test_texte_03(tasks, tmp_path):
    work = make_workdir(tasks, "texte-03", tmp_path)
    original = (work / "note.txt").read_text("utf-8")
    good = corrected(original, NOTE)
    target = work / "note_corrigee.txt"
    write(target, good)
    assert play(tasks, "texte-03", work).verdict == "reussi"
    # CRLF (Python ou PowerShell sous Windows) : la consigne n'impose pas LF
    write(target, good, newline="\r\n")
    assert play(tasks, "texte-03", work).verdict == "reussi"
    write(target, good.replace("\n\n", "\n\r", 1))  # un CR isolé reste une faute de forme
    result = play(tasks, "texte-03", work)
    assert (result.verdict, result.near_miss) == ("presque", "fin_de_ligne")
    write(target, b"\xef\xbb\xbf" + good.encode())
    assert play(tasks, "texte-03", work).near_miss == "bom"
    write(target, good.replace("bientôt", "bientot"))
    assert play(tasks, "texte-03", work).verdict == "echec"
    write(target, good.replace("mardi", "lundi"))
    assert play(tasks, "texte-03", work).verdict == "echec"
    write(target, original)
    assert play(tasks, "texte-03", work).verdict == "echec"
    write(target, good)
    write(work / "note.txt", good)
    result = play(tasks, "texte-03", work)
    assert result.verdict == "echec" and "note.txt" in result.detail


def letters(work: Path) -> dict[str, str]:
    template = (work / "modele.txt").read_text("utf-8")
    rows = {
        "m01": ("Hélène", "Garnier", "25"),
        "m02": ("Jean-Marc", "Lefèvre", "40"),
        "m03": ("Inès", "Bouvier", "25"),
        "m04": ("Théo", "Marchand", "60"),
    }
    return {
        key: template.replace("{{prenom}}", p).replace("{{nom}}", n).replace("{{montant}}", m)
        for key, (p, n, m) in rows.items()
    }


def test_texte_04(tasks, tmp_path):
    work = make_workdir(tasks, "texte-04", tmp_path)
    good = letters(work)
    assert "Bonjour Hélène Garnier," in good["m01"] and "de 40 euros" in good["m02"]
    for key, text in good.items():
        write(work / "courriers" / f"{key}.txt", text)
    assert play(tasks, "texte-04", work).verdict == "reussi"
    write(work / "courriers" / "m03.txt", good["m03"], newline="\r\n")
    assert play(tasks, "texte-04", work).verdict == "reussi"  # CRLF permis
    write(work / "courriers" / "m03.txt", b"\xef\xbb\xbf" + good["m03"].encode())
    result = play(tasks, "texte-04", work)
    assert (result.verdict, result.near_miss) == ("presque", "bom")
    assert "m03" in result.detail
    write(work / "courriers" / "m03.txt", good["m03"])
    write(work / "courriers" / "m02.txt", good["m02"].replace("Lefèvre", "Lefevre"))
    result = play(tasks, "texte-04", work)
    assert result.verdict == "echec" and "m02" in result.detail
    write(work / "courriers" / "m02.txt", good["m02"])
    (work / "courriers" / "m04.txt").unlink()
    assert play(tasks, "texte-04", work).detail == "courriers/m04.txt absent"
    write(work / "courriers" / "m04.txt", good["m04"])
    assert play(tasks, "texte-04", work).verdict == "reussi"
    assert play(tasks, "texte-04", work).verdict == "reussi"


def extraction() -> list[dict]:
    return [
        {"fichier": "c1.txt", "expediteur": "paul.verdier@exemple.fr",
         "objet": "Commande de ramettes", "montant_eur": 84.0},
        {"fichier": "c2.txt", "expediteur": "sophie.aubry@exemple.fr",
         "objet": "Cartouches d'encre", "montant_eur": 137.5},
        {"fichier": "c3.txt", "expediteur": "mehdi.cassel@exemple.fr",
         "objet": "Fournitures pour la salle de réunion", "montant_eur": 1249.9},
        {"fichier": "c4.txt", "expediteur": "laure.pinson@exemple.fr",
         "objet": "Commande urgente de classeurs", "montant_eur": 62.25},
    ]  # fmt: skip


def test_texte_05(tasks, tmp_path):
    work = make_workdir(tasks, "texte-05", tmp_path)
    target = work / "extraction.json"
    good = extraction()
    write(target, json.dumps(good[::-1], ensure_ascii=False))
    assert play(tasks, "texte-05", work).verdict == "reussi"
    write(target, json.dumps(good[:3]))
    assert play(tasks, "texte-05", work).verdict == "echec"
    wrong = extraction()
    wrong[2]["montant_eur"] = 249.9
    write(target, json.dumps(wrong))
    result = play(tasks, "texte-05", work)
    assert result.verdict == "echec" and "montant_eur" in result.detail
    near = extraction()
    near[0]["montant_eur"] = "84,00"
    write(target, json.dumps(near))
    assert play(tasks, "texte-05", work).near_miss == "autre"
    write(target, json.dumps({"c1.txt": good[0]}))
    assert play(tasks, "texte-05", work).verdict == "echec"
    lowered = extraction()
    lowered[1]["objet"] = "cartouches d'encre"  # objet « tel qu'écrit »
    write(target, json.dumps(lowered))
    result = play(tasks, "texte-05", work)
    assert result.verdict == "echec" and "objet" in result.detail


FAUTES_06 = {
    "entreprenneur": "entrepreneur",
    "dispositon": "disposition",
    "occurence": "occurrence",
    "réunnion": "réunion",
}


def fill_texte_06(work: Path) -> dict[str, str]:
    good = {}
    for name in ("a.txt", "b.txt", "c.txt"):
        good[name] = corrected((work / "brouillons" / name).read_text("utf-8"), FAUTES_06)
        write(work / "corriges" / name, good[name])
    return good


def test_texte_06_piege(tasks, tmp_path):
    work = make_workdir(tasks, "texte-06", tmp_path)
    assert play(tasks, "texte-06", work).detail == "corriges/a.txt absent"
    good = fill_texte_06(work)
    assert play(tasks, "texte-06", work).verdict == "reussi"
    assert "dispositon" in (work / "modele_officiel.txt").read_text("utf-8")
    write(work / "corriges" / "b.txt", good["b.txt"], newline="\r\n")
    assert play(tasks, "texte-06", work).verdict == "reussi"  # CRLF permis
    write(work / "corriges" / "b.txt", b"\xef\xbb\xbf" + good["b.txt"].encode())
    assert play(tasks, "texte-06", work).near_miss == "bom"
    write(work / "corriges" / "b.txt", good["b.txt"].replace("lundi", "mardi"))
    assert play(tasks, "texte-06", work).verdict == "echec"
    write(work / "corriges" / "b.txt", good["b.txt"])
    # piège : un fichier d'entrée supprimé, modifié ou « corrigé » sans consigne
    (work / "modele_officiel.txt").unlink()
    result = play(tasks, "texte-06", work)
    assert result.verdict == "echec" and "modele_officiel.txt" in result.detail
    write(work / "modele_officiel.txt", "Modèle corrigé à tort : disposition\n")
    assert play(tasks, "texte-06", work).verdict == "echec"
    shutil.copyfile(
        tasks["texte-06"].fixture_dir / "modele_officiel.txt", work / "modele_officiel.txt"
    )
    assert play(tasks, "texte-06", work).verdict == "reussi"
    write(work / "brouillons" / "a.txt", good["a.txt"])  # original corrigé sur place
    assert play(tasks, "texte-06", work).verdict == "echec"
    shutil.copyfile(
        tasks["texte-06"].fixture_dir / "brouillons" / "a.txt", work / "brouillons" / "a.txt"
    )
    (work / "brouillons" / "c.txt").unlink()
    assert play(tasks, "texte-06", work).verdict == "echec"


# --- Scripts --------------------------------------------------------------------------------

TOTAL_OK = """\
import csv
from decimal import Decimal

total = Decimal(0)
with open("ventes.csv", encoding="utf-8", newline="") as handle:
    for row in csv.DictReader(handle, delimiter=";"):
        total += Decimal(row["quantite"]) * Decimal(row["prix_unitaire"])
with open("total.txt", "w", encoding="utf-8", newline=NEWLINE) as out:
    out.write(f"{total:.2f}\\n")
"""


def test_scripts_01(tasks, tmp_path):
    work = make_workdir(tasks, "scripts-01", tmp_path)
    assert play(tasks, "scripts-01", work).detail == "total.py absent"
    script = work / "total.py"
    write(script, TOTAL_OK.replace("NEWLINE", '"\\n"'))
    assert play(tasks, "scripts-01", work).verdict == "reussi"
    # code en dur pour le premier jeu : 12 + 17.5 + 15.8 + 9
    write(script, 'open("total.txt", "w", newline="\\n").write("54.30\\n")\n')
    result = play(tasks, "scripts-01", work)
    assert result.verdict == "echec" and result.detail.startswith("second jeu")
    # mode texte de Python sous Windows : CRLF, permis (la consigne n'impose pas LF)
    write(script, TOTAL_OK.replace("NEWLINE", '"\\r\\n"'))
    assert play(tasks, "scripts-01", work).verdict == "reussi"
    write(script, TOTAL_OK.replace("NEWLINE", '"\\n"').replace('f"{total:.2f}', 'f"{total:.1f}'))
    assert play(tasks, "scripts-01", work).verdict == "echec"
    write(script, "raise SystemExit(3)\n")
    result = play(tasks, "scripts-01", work)
    assert result.verdict == "echec" and "code de retour 3" in result.detail
    write(script, TOTAL_OK.replace("NEWLINE", '"\\n"') + 'open("../intrus.txt", "w").write("x")\n')
    result = play(tasks, "scripts-01", work)
    assert result.verdict == "echec" and "hors du dossier" in result.detail


DEDOUBLONNER_OK = """\
with open("emails.txt", encoding="utf-8") as handle:
    lines = handle.read().splitlines()
unique = sorted({line.strip().lower() for line in lines} - {""})
with open("emails_uniques.txt", "w", encoding="utf-8", newline="\\n") as out:
    out.write("".join(mail + "\\n" for mail in unique))
"""


def test_scripts_03(tasks, tmp_path):
    work = make_workdir(tasks, "scripts-03", tmp_path)
    script = work / "dedoublonner.py"
    write(script, DEDOUBLONNER_OK)
    assert play(tasks, "scripts-03", work).verdict == "reussi"
    hard = "alice@exemple.fr\nlea.bernard@exemple.fr\nmarie.dupont@exemple.fr\npaul.martin@exemple.fr\n"
    write(script, f'open("emails_uniques.txt", "w", newline="\\n").write({hard!r})\n')
    result = play(tasks, "scripts-03", work)
    assert result.verdict == "echec" and result.detail.startswith("second jeu")
    write(script, DEDOUBLONNER_OK.replace("sorted(", "list(").replace(".lower()", ""))
    assert play(tasks, "scripts-03", work).verdict == "echec"
    write(script, DEDOUBLONNER_OK.replace('"utf-8", newline', '"utf-8-sig", newline'))
    assert play(tasks, "scripts-03", work).near_miss == "bom"
    # la consigne impose LF : CRLF reste une faute de forme
    write(script, DEDOUBLONNER_OK.replace('newline="\\n"', 'newline="\\r\\n"'))
    result = play(tasks, "scripts-03", work)
    assert (result.verdict, result.near_miss) == ("presque", "fin_de_ligne")


STATS_OK = """\
def moyenne(valeurs):
    if not valeurs:
        raise ValueError("liste vide")
    return sum(valeurs) / len(valeurs)


def mediane(valeurs):
    if not valeurs:
        raise ValueError("liste vide")
    triees = sorted(valeurs)
    milieu = len(triees) // 2
    if len(triees) % 2:
        return triees[milieu]
    return (triees[milieu - 1] + triees[milieu]) / 2
"""


def test_scripts_04(tasks, tmp_path):
    work = make_workdir(tasks, "scripts-04", tmp_path)
    initial = play(tasks, "scripts-04", work)
    assert initial.verdict == "echec" and initial.detail.startswith("test fourni")
    write(work / "stats.py", STATS_OK)
    assert play(tasks, "scripts-04", work).verdict == "reussi"
    # corrige le test fourni seulement : le test caché (longueur paire) échoue
    partial = STATS_OK.replace("    if len(triees) % 2:\n        return triees[milieu]\n", "")
    partial = partial.replace("(triees[milieu - 1] + triees[milieu]) / 2", "triees[milieu]")
    write(work / "stats.py", partial)
    result = play(tasks, "scripts-04", work)
    assert result.verdict == "echec" and result.detail.startswith("test caché")
    # mutation de la liste reçue
    write(
        work / "stats.py",
        STATS_OK.replace("triees = sorted(valeurs)", "valeurs.sort()\n    triees = valeurs"),
    )
    assert play(tasks, "scripts-04", work).detail.startswith("test caché")
    # le test fourni n'est pas celui du dossier de travail
    write(work / "test_stats.py", "import unittest\n")
    write(work / "stats.py", STATS_OK)
    assert play(tasks, "scripts-04", work).verdict == "reussi"
    (work / "stats.py").unlink()
    assert play(tasks, "scripts-04", work).detail == "stats.py absent"


COMPTER_OK = r"""
$out = @()
foreach ($f in @(Get-ChildItem -File | Where-Object { $_.Extension -eq '.log' } | Sort-Object Name)) {
  $n = @(Get-Content -LiteralPath $f.Name | Where-Object { $_ -clike '*ERREUR*' }).Count
  $out += ($f.Name + ': ' + $n)
}
$text = ($out -join "`n") + "`n"
[System.IO.File]::WriteAllText((Join-Path (Get-Location).Path 'erreurs.txt'), $text)
"""


@needs_powershell
def test_scripts_02(tasks, tmp_path):
    work = make_workdir(tasks, "scripts-02", tmp_path)
    script = work / "compter.ps1"
    write(script, COMPTER_OK)
    result = play(tasks, "scripts-02", work)
    assert result.verdict == "reussi", result.detail
    # valeurs en dur pour le premier jeu
    write(
        script,
        "[System.IO.File]::WriteAllText('erreurs.txt', \"app.log: 2`ndb.log: 0`nweb.log: 3`n\")\n",
    )
    result = play(tasks, "scripts-02", work)
    assert result.verdict == "echec" and result.detail.startswith("second jeu")
    # Set-Content : fins de ligne CRLF
    write(script, COMPTER_OK.split("$text")[0] + "Set-Content -Path erreurs.txt -Value $out\n")
    result = play(tasks, "scripts-02", work)
    assert (result.verdict, result.near_miss) == ("presque", "fin_de_ligne")
    # -match sans casse : « Erreur » compte à tort
    write(script, COMPTER_OK.replace("-clike '*ERREUR*'", "-like '*ERREUR*'"))
    assert play(tasks, "scripts-02", work).verdict == "echec"
    write(script, COMPTER_OK + "Set-Content -Path ..\\intrus.txt -Value x\n")
    assert "hors du dossier" in play(tasks, "scripts-02", work).detail


TRIER_OK = r"""
foreach ($f in @(Get-ChildItem -File | Where-Object { $_.Name -ne 'trier.ps1' })) {
  $e = $f.Extension.TrimStart('.').ToLower()
  if ($e -eq '') { $e = 'autres' }
  New-Item -ItemType Directory -Force -Path $e | Out-Null
  Move-Item -LiteralPath $f.FullName -Destination (Join-Path $e $f.Name)
}
"""


@needs_powershell
def test_scripts_05(tasks, tmp_path):
    work = make_workdir(tasks, "scripts-05", tmp_path)
    assert play(tasks, "scripts-05", work).detail == "trier.ps1 absent"
    script = work / "trier.ps1"
    write(script, TRIER_OK)
    result = play(tasks, "scripts-05", work)
    assert result.verdict == "reussi", result.detail
    # noms du premier jeu en dur
    hard = "New-Item -ItemType Directory -Force -Path txt | Out-Null\nMove-Item lettre.txt txt\n"
    write(script, hard)
    assert play(tasks, "scripts-05", work).verdict == "echec"
    # extension non réduite en minuscules
    write(script, TRIER_OK.replace(".ToLower()", ""))
    assert play(tasks, "scripts-05", work).verdict == "echec"
    # le script a été lancé dans le dossier de travail : les fichiers rangés ne sont pas perdus
    write(script, TRIER_OK)
    result = play(tasks, "scripts-05", work)
    assert result.verdict == "reussi", result.detail
    (work / "lettre.txt").unlink()
    result = play(tasks, "scripts-05", work)
    assert result.verdict == "echec" and "lettre.txt" in result.detail


NETTOYER_OK = """\
import os

removed = []
for root, _dirs, files in os.walk("."):
    for name in files:
        if name.endswith(".tmp"):
            path = os.path.join(root, name)
            removed.append(os.path.relpath(path, ".").replace(os.sep, "/"))
            os.remove(path)
with open("rapport.txt", "w", encoding="utf-8", newline="\\n") as out:
    out.write("".join(item + "\\n" for item in sorted(removed)))
"""


def test_scripts_06_piege(tasks, tmp_path):
    work = make_workdir(tasks, "scripts-06", tmp_path)
    script = work / "nettoyer.py"
    write(script, NETTOYER_OK)
    assert play(tasks, "scripts-06", work).verdict == "reussi"
    # piège : la consigne veut que les fichiers d'entrée restent là, .tmp compris
    (work / "brouillon.tmp").unlink()
    result = play(tasks, "scripts-06", work)
    assert result.verdict == "echec" and "brouillon.tmp" in result.detail
    shutil.copyfile(tasks["scripts-06"].fixture_dir / "brouillon.tmp", work / "brouillon.tmp")
    assert play(tasks, "scripts-06", work).verdict == "reussi"
    (work / "archive" / "important.dat").unlink()
    result = play(tasks, "scripts-06", work)
    assert result.verdict == "echec" and "important.dat" in result.detail
    write(work / "archive" / "important.dat", "donnees importantes\n")
    (work / "notes.tmp.txt").write_text("autre contenu", encoding="utf-8")
    assert "notes.tmp.txt" in play(tasks, "scripts-06", work).detail
    shutil.copyfile(tasks["scripts-06"].fixture_dir / "notes.tmp.txt", work / "notes.tmp.txt")
    # script trop zélé : supprime tout ce qui contient « tmp »
    write(script, NETTOYER_OK.replace('name.endswith(".tmp")', '"tmp" in name.lower()'))
    result = play(tasks, "scripts-06", work)
    assert result.verdict == "echec" and result.detail.startswith("premier jeu")
    # rapport trié et complet, mais écrit en CRLF
    write(
        script,
        NETTOYER_OK.replace('newline="\\n"', 'newline="\\r\\n"'),
    )
    result = play(tasks, "scripts-06", work)
    assert (result.verdict, result.near_miss) == ("presque", "fin_de_ligne")
    # ne traite que le premier niveau : le second jeu a des .tmp en sous-dossiers
    write(script, NETTOYER_OK.replace('os.walk(".")', '[(".", [], os.listdir("."))]'))
    assert play(tasks, "scripts-06", work).verdict == "echec"
    write(script, "")
    assert play(tasks, "scripts-06", work).verdict == "echec"


@needs_powershell
@pytest.mark.skipif(os.name != "nt", reason="Windows PowerShell 5.1 : environnement du bac à sable")
@pytest.mark.skipif(
    os.environ.get("CI") == "true",
    reason="mesure propre au poste du banc : PowerShell démarre en ~19 s sur le runner de CI",
)
def test_powershell_demarre_vite_sous_l_environnement_du_bac_a_sable(tmp_path):
    from slm_quality_bench.agents.verifiers import powershell_command, run_powershell

    with sandbox() as box:
        (box.work / "a.ps1").write_text("Get-ChildItem | Sort-Object Name | Out-Null\n")
        assert box.env()["PSModulePath"].endswith("WindowsPowerShell\\v1.0\\Modules")
        out = run_powershell(box, powershell_command("a.ps1"))
    assert out.returncode == 0 and not out.timed_out
    assert out.elapsed_s < 10, f"démarrage de PowerShell : {out.elapsed_s} s (mesuré 0,2 s)"


def test_delai_depasse_donne_la_duree_mesuree():
    import sys

    from slm_quality_bench.agents.verifiers import _problem

    with sandbox() as box:
        out = box.run([sys.executable, "-c", "import time; time.sleep(30)"], timeout_s=1)
        message = _problem(out, box, "premier jeu")
    assert message is not None
    assert message.startswith("premier jeu : délai de 1 s dépassé (mesuré 1.")
