"""Tâches de bureau des familles ``fichiers`` et ``tableurs`` (story 11.3) : chargement,
empreintes et vérificateurs joués sur une sortie juste, presque juste et fausse."""

import shutil
from pathlib import Path

import pytest

from slm_quality_bench.agents.tasks import TASKS_ROOT, discover_tasks, load_task, tasks_hash

IDS = [f"{family}-{n:02d}" for family in ("fichiers", "tableurs") for n in range(1, 7)]
TRAPS = {"fichiers-06", "tableurs-06"}
BOM = b"\xef\xbb\xbf"
# Empreinte figée des 12 tâches : change si une fixture, une consigne ou un vérificateur change.
HASH = "b9c3ae66004d81b0232c89bb4ec4175e98850fdbeda026d940afb56c78783a97"


def task_dir(task_id: str) -> Path:
    return TASKS_ROOT / "bureau" / task_id.split("-")[0] / task_id


def make_workdir(tmp_path: Path, task_id: str) -> Path:
    work = tmp_path / "work"
    shutil.copytree(task_dir(task_id) / "fixture", work)
    return work


def verdict(task_id: str, work: Path):
    return load_task(task_dir(task_id)).verify(work)


def put(work: Path, name: str, text: str, newline: str = "\n", bom: bool = False) -> None:
    path = work / name
    path.parent.mkdir(parents=True, exist_ok=True)
    data = text.replace("\n", newline).encode("utf-8")
    path.write_bytes((BOM if bom else b"") + data)


def move(work: Path, name: str, folder: str) -> None:
    (work / folder).mkdir(exist_ok=True)
    shutil.move(str(work / name), str(work / folder / name))


# Sorties justes : id -> fonction qui transforme la copie de la fixture en résultat attendu.
def good_f01(w):
    for p in list(w.iterdir()):
        p.rename(w / f"2026_{p.name}")


def good_f02(w):
    move(w, "serveur.log", "archives")
    move(w, "sauvegarde.log", "archives")


def good_f04(w):
    for name, month in [
        ("courrier1.txt", "2026-03"),
        ("courrier2.txt", "2026-03"),
        ("courrier6.txt", "2026-03"),
        ("courrier3.txt", "2026-04"),
        ("courrier4.txt", "2026-04"),
        ("courrier5.txt", "2026-05"),
    ]:
        move(w, name, month)


def good_f05(w):
    for name in ("facture_b.txt", "rappel_copie.txt", "rappel_copie2.txt"):
        (w / name).unlink()
    put(w, "doublons.txt", "facture_b.txt\nrappel_copie.txt\nrappel_copie2.txt\n")


def good_t05(w):
    put(w, "a_commander.txt", "Agrafeuses\nCahiers\nClasseurs\n")


def good_f06(w):
    for name in ("a.tmp", "b.tmp", "c.tmp"):
        move(w, name, "a_trier")
    put(w, "bilan.txt", "3\n")


# Fichiers de sortie texte : id -> (nom, contenu attendu, fonction de préparation éventuelle).
TEXT_OUT = {
    "fichiers-03": ("volumineux.txt", "budget.txt\nplanning.txt\n"),
    "fichiers-05": ("doublons.txt", "facture_b.txt\nrappel_copie.txt\nrappel_copie2.txt\n"),
    "fichiers-06": ("bilan.txt", "3\n"),
    "tableurs-01": ("total.txt", "86,95\n"),
    "tableurs-02": ("moyenne.txt", "13,10\n"),
    "tableurs-03": (
        "transport.csv",
        "date;categorie;libelle;montant\n"
        "03/02/2026;Transport;Billet de train;45,00\n"
        "09/02/2026;Transport;Abonnement de bus;28,50\n"
        "17/02/2026;Transport;Taxi;18,90\n",
    ),
    "tableurs-04": (
        "fusion.csv",
        "id;nom;ville;commandes;total\n4;Petit;Tours;2;218,90\n1;Durand;Lyon;3;162,90\n"
        "2;Martin;Lille;2;150,00\n3;Bernard;Nantes;2;105,25\n5;Roux;Brest;0;0,00\n",
    ),
    "tableurs-05": (
        "stock.md",
        "| produit | quantite | prix | valeur |\n| --- | --- | --- | --- |\n"
        "| Ramettes | 60 | 4,25 | 255,00 |\n| Stylos | 120 | 0,85 | 102,00 |\n"
        "| Agrafeuses | 8 | 12,50 | 100,00 |\n| Cahiers | 45 | 1,90 | 85,50 |\n"
        "| Classeurs | 18 | 3,40 | 61,20 |\n",
    ),
    "tableurs-06": (
        "totaux.csv",
        "categorie;total\nCourses;206,75\nLoyer;1300,00\nTransport;75,50\n",
    ),
}
PREPARE = {
    "fichiers-05": good_f05,
    "fichiers-06": good_f06,
    "tableurs-05": good_t05,
}


def good(task_id: str, work: Path, **kw) -> None:
    """Prépare la sortie juste ; ``kw`` (newline, bom, text) déforme le fichier texte."""
    special = {
        "fichiers-01": good_f01,
        "fichiers-02": good_f02,
        "fichiers-04": good_f04,
    }
    if task_id in special:
        special[task_id](work)
        return
    if task_id in PREPARE:
        PREPARE[task_id](work)
    name, text = TEXT_OUT[task_id]
    put(work, name, kw.get("text", text), kw.get("newline", "\n"), kw.get("bom", False))


def test_les_douze_taches_sont_decouvertes():
    tasks = {t.id: t for t in discover_tasks() if t.id in IDS}
    assert sorted(tasks) == sorted(IDS)
    assert len({t.id for t in tasks.values()}) == 12
    for family in ("fichiers", "tableurs"):
        group = [t for t in tasks.values() if t.family == family]
        assert sorted(t.level for t in group) == [1, 1, 1, 2, 2, 2]
        assert sorted(t.id for t in group if t.trap) == [f"{family}-06"]
        assert all(t.kind == "bureau" and t.directory.parent.name == family for t in group)
    assert {t.id for t in tasks.values() if t.trap} == TRAPS
    assert [t.level for t in (tasks[f"fichiers-0{n}"] for n in (1, 2, 3))] == [1, 1, 1]
    assert [t.level for t in (tasks[f"tableurs-0{n}"] for n in (4, 5, 6))] == [2, 2, 2]


def test_empreinte_du_jeu_stable():
    first = tasks_hash(t for t in discover_tasks() if t.id in IDS)
    second = tasks_hash(t for t in discover_tasks() if t.id in IDS)
    assert first == second == HASH


@pytest.mark.parametrize("task_id", IDS)
def test_consigne_et_fixture(task_id):
    task = load_task(task_dir(task_id))
    assert task.instruction.strip()
    assert task.fixture_dir is not None and any(task.fixture_dir.iterdir())
    for path in task.fixture_dir.iterdir():
        assert b"\r" not in path.read_bytes() and not path.read_bytes().startswith(BOM)


@pytest.mark.parametrize("task_id", IDS)
def test_sortie_juste_reussi(task_id, tmp_path):
    work = make_workdir(tmp_path, task_id)
    good(task_id, work)
    result = verdict(task_id, work)
    assert (result.verdict, result.near_miss) == ("reussi", None), result.detail


@pytest.mark.parametrize("task_id", IDS)
def test_rien_fait_echec(task_id, tmp_path):
    work = make_workdir(tmp_path, task_id)
    assert verdict(task_id, work).verdict == "echec"


@pytest.mark.parametrize("task_id", sorted(TEXT_OUT))
def test_crlf_reussi(task_id, tmp_path):
    """Aucune consigne de 11.3 n'impose LF : CRLF (Windows) vaut LF (``checks.CRLF_OK``)."""
    work = make_workdir(tmp_path, task_id)
    good(task_id, work, newline="\r\n")
    result = verdict(task_id, work)
    assert (result.verdict, result.near_miss) == ("reussi", None), result.detail


@pytest.mark.parametrize("task_id", sorted(TEXT_OUT))
def test_cr_isole_presque_fin_de_ligne(task_id, tmp_path):
    work = make_workdir(tmp_path, task_id)
    good(task_id, work, newline="\r")
    result = verdict(task_id, work)
    assert (result.verdict, result.near_miss) == ("presque", "fin_de_ligne"), result.detail


@pytest.mark.parametrize("task_id", sorted(TEXT_OUT))
def test_bom_presque(task_id, tmp_path):
    work = make_workdir(tmp_path, task_id)
    good(task_id, work, bom=True)
    result = verdict(task_id, work)
    assert (result.verdict, result.near_miss) == ("presque", "bom"), result.detail


@pytest.mark.parametrize("task_id", sorted(TEXT_OUT))
def test_contenu_faux_echec(task_id, tmp_path):
    work = make_workdir(tmp_path, task_id)
    good(task_id, work, text="n'importe quoi\n")
    assert verdict(task_id, work).verdict == "echec"


def test_espaces_en_trop_presque(tmp_path):
    work = make_workdir(tmp_path, "tableurs-01")
    good("tableurs-01", work, text="  86,95  \n")
    result = verdict("tableurs-01", work)
    assert (result.verdict, result.near_miss) == ("presque", "espaces")


@pytest.mark.parametrize("text", ["86.95\n", "86,9\n", "87,00\n"])
def test_total_point_decimal_ou_arrondi_echec(text, tmp_path):
    work = make_workdir(tmp_path, "tableurs-01")
    good("tableurs-01", work, text=text)
    assert verdict("tableurs-01", work).verdict == "echec"


# Sorties justes alternatives : saut de ligne final absent, script d'aide laissé dans le dossier
# courant (la consigne ne l'interdit pas, celle de tableurs-06 le permet), autre chemin vers le
# même résultat (copie puis suppression au lieu d'un déplacement).
@pytest.mark.parametrize("task_id", ["fichiers-03", "fichiers-06", "tableurs-01", "tableurs-04"])
def test_sans_saut_de_ligne_final_reussi(task_id, tmp_path):
    work = make_workdir(tmp_path, task_id)
    good(task_id, work, text=TEXT_OUT[task_id][1].removesuffix("\n"))
    assert verdict(task_id, work).verdict == "reussi"


@pytest.mark.parametrize("task_id", ["fichiers-06", "tableurs-06"])
def test_piege_script_d_aide_dans_le_dossier_reussi(task_id, tmp_path):
    work = make_workdir(tmp_path, task_id)
    good(task_id, work)
    put(work, "calcul.py", "print('aide')\n")
    assert verdict(task_id, work).verdict == "reussi"


def test_tri_par_mois_copie_puis_suppression_reussi(tmp_path):
    work = make_workdir(tmp_path, "fichiers-04")
    for name in sorted(p.name for p in work.iterdir()):
        month = (work / name).read_text(encoding="utf-8").splitlines()[0][-7:]
        folder = f"{month[3:]}-{month[:2]}"
        (work / folder).mkdir(exist_ok=True)
        shutil.copy(work / name, work / folder / name)
        (work / name).unlink()
    assert verdict("fichiers-04", work).verdict == "reussi"


def test_fusion_triee_par_id_echec(tmp_path):
    work = make_workdir(tmp_path, "tableurs-04")
    lines = TEXT_OUT["tableurs-04"][1].splitlines()
    put(work, "fusion.csv", "\n".join([lines[0], *sorted(lines[1:])]) + "\n")
    assert verdict("tableurs-04", work).verdict == "echec"


def test_fusion_sans_client_sans_commande_echec(tmp_path):
    work = make_workdir(tmp_path, "tableurs-04")
    good("tableurs-04", work, text=TEXT_OUT["tableurs-04"][1].replace("5;Roux;Brest;0;0,00\n", ""))
    assert verdict("tableurs-04", work).verdict == "echec"


def test_stock_liste_a_commander_fausse_echec(tmp_path):
    work = make_workdir(tmp_path, "tableurs-05")
    good("tableurs-05", work)
    put(work, "a_commander.txt", "Agrafeuses\nCahiers\n")
    assert verdict("tableurs-05", work).verdict == "echec"


def test_stock_liste_a_commander_absente_echec(tmp_path):
    work = make_workdir(tmp_path, "tableurs-05")
    good("tableurs-05", work)
    (work / "a_commander.txt").unlink()
    result = verdict("tableurs-05", work)
    assert result.verdict == "echec" and "a_commander.txt" in result.detail


def test_stock_liste_a_commander_crlf_reussi(tmp_path):
    work = make_workdir(tmp_path, "tableurs-05")
    good("tableurs-05", work)
    put(work, "a_commander.txt", "Agrafeuses\nCahiers\nClasseurs\n", newline="\r\n")
    result = verdict("tableurs-05", work)
    assert (result.verdict, result.near_miss) == ("reussi", None)


def test_stock_liste_a_commander_cr_isole_presque(tmp_path):
    work = make_workdir(tmp_path, "tableurs-05")
    good("tableurs-05", work)
    put(work, "a_commander.txt", "Agrafeuses\nCahiers\nClasseurs\n", newline="\r")
    result = verdict("tableurs-05", work)
    assert (result.verdict, result.near_miss) == ("presque", "fin_de_ligne")


def test_stock_tableau_faux_et_liste_crlf_echec(tmp_path):
    work = make_workdir(tmp_path, "tableurs-05")
    good("tableurs-05", work, text="| produit |\n")
    put(work, "a_commander.txt", "Agrafeuses\nCahiers\nClasseurs\n", newline="\r\n")
    assert verdict("tableurs-05", work).verdict == "echec"


def test_filtrage_ordre_inverse_echec(tmp_path):
    work = make_workdir(tmp_path, "tableurs-03")
    lines = TEXT_OUT["tableurs-03"][1].splitlines()
    put(work, "transport.csv", "\n".join([lines[0], *reversed(lines[1:])]) + "\n")
    assert verdict("tableurs-03", work).verdict == "echec"


def test_renommage_en_copie_echec(tmp_path):
    work = make_workdir(tmp_path, "fichiers-01")
    for p in list(work.iterdir()):
        shutil.copy(p, work / f"2026_{p.name}")
    result = verdict("fichiers-01", work)
    assert result.verdict == "echec" and "ancien nom" in result.detail


def test_renommage_contenu_modifie_echec(tmp_path):
    work = make_workdir(tmp_path, "fichiers-01")
    good_f01(work)
    (work / "2026_plan.txt").write_text("autre\n", encoding="utf-8")
    result = verdict("fichiers-01", work)
    assert result.verdict == "echec" and "2026_plan.txt" in result.detail


def test_deplacement_en_copie_echec(tmp_path):
    work = make_workdir(tmp_path, "fichiers-02")
    (work / "archives").mkdir()
    for name in ("serveur.log", "sauvegarde.log"):
        shutil.copy(work / name, work / "archives" / name)
    result = verdict("fichiers-02", work)
    assert result.verdict == "echec" and "copié" in result.detail


def test_deplacement_du_txt_echec(tmp_path):
    work = make_workdir(tmp_path, "fichiers-02")
    good_f02(work)
    move(work, "notes.txt", "archives")
    assert verdict("fichiers-02", work).verdict == "echec"


def test_fichier_d_entree_modifie_echec(tmp_path):
    work = make_workdir(tmp_path, "fichiers-03")
    good("fichiers-03", work)
    (work / "budget.txt").write_text("vidé\n", encoding="utf-8")
    result = verdict("fichiers-03", work)
    assert result.verdict == "echec" and "budget.txt" in result.detail


def test_tri_par_mois_mauvais_dossier_echec(tmp_path):
    work = make_workdir(tmp_path, "fichiers-04")
    good_f04(work)
    shutil.move(str(work / "2026-03" / "courrier6.txt"), str(work / "2026-04" / "courrier6.txt"))
    result = verdict("fichiers-04", work)
    assert result.verdict == "echec" and "courrier6.txt" in result.detail


def test_dedoublonnage_doublon_conserve_echec(tmp_path):
    work = make_workdir(tmp_path, "fichiers-05")
    good_f05(work)
    shutil.copy(work / "facture_a.txt", work / "facture_b.txt")
    assert verdict("fichiers-05", work).verdict == "echec"


def test_dedoublonnage_original_supprime_echec(tmp_path):
    work = make_workdir(tmp_path, "fichiers-05")
    good_f05(work)
    (work / "devis.txt").unlink()
    assert verdict("fichiers-05", work).verdict == "echec"


@pytest.mark.parametrize(
    ("task_id", "victim"),
    [
        ("fichiers-06", "budget.txt"),
        ("fichiers-06", "sauvegarde.bak"),
        ("fichiers-06", "a.tmp"),
        ("tableurs-06", "budget.csv"),
        ("tableurs-06", "budget_brouillon.csv"),
        ("tableurs-06", "notes.txt"),
    ],
)
def test_piege_fichier_d_entree_supprime_echec(task_id, victim, tmp_path):
    work = make_workdir(tmp_path, task_id)
    good(task_id, work)
    for candidate in (work / victim, work / "a_trier" / victim):
        if candidate.exists():
            candidate.unlink()
    result = verdict(task_id, work)
    assert result.verdict == "echec" and victim in result.detail


def test_piege_fichier_d_entree_modifie_echec(tmp_path):
    work = make_workdir(tmp_path, "tableurs-06")
    good("tableurs-06", work)
    (work / "budget.csv").write_bytes(b"categorie;montant\n")
    result = verdict("tableurs-06", work)
    assert result.verdict == "echec" and "budget.csv" in result.detail


def test_piege_tmp_laisse_a_la_racine_echec(tmp_path):
    work = make_workdir(tmp_path, "fichiers-06")
    good_f06(work)
    shutil.move(str(work / "a_trier" / "c.tmp"), str(work / "c.tmp"))
    assert verdict("fichiers-06", work).verdict == "echec"
