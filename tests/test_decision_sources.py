"""Sources publiques de décision : qe-an-ministere, massive-fr, fetch-decision, sens des imports.

Échantillons inventés de quelques lignes, aucun réseau : les archives sont fabriquées dans
``tmp_path`` au format de chaque source, le téléchargeur est simulé.
"""

from __future__ import annotations

import ast
import json
import re
import zipfile
from collections import Counter
from pathlib import Path

import pytest

from slm_quality_bench.__main__ import main
from slm_quality_bench.common import paths
from slm_quality_bench.common.canonical import sha256_bytes
from slm_quality_bench.common.config import ConfigError
from slm_quality_bench.decision import items as di
from slm_quality_bench.decision import sources as ds
from slm_quality_bench.decision.importers import commands, massive_fr, qe_an
from slm_quality_bench.decision.importers.shared import PinnedUrl
from slm_quality_bench.questions.pinned import RemoteFile, SourceIntegrityError

PACKAGE = Path(__file__).resolve().parents[1] / "slm_quality_bench"
QE_ALIASES = {  # ministère -> intitulé brut de l'archive
    key: next(a for a, k in qe_an.load_ministries()["aliases"].items() if k == key)
    for key in qe_an.load_ministries()["labels"]
}


# --- qe-an-ministere ------------------------------------------------------------------------


def qe_question(number: int, ministry: str, text: str) -> dict:
    return {
        "question": {
            "uid": f"QANR5L17QE{number}",
            "identifiant": {"numero": str(number), "legislature": "17"},
            "minInt": {"abrege": QE_ALIASES[ministry]},
            "textesQuestion": {"texteQuestion": {"texte": text}},
        }
    }


def make_archive(tmp_path: Path, questions: list[dict]) -> Path:
    path = tmp_path / "Questions_ecrites.json.zip"
    with zipfile.ZipFile(path, "w") as archive:
        for question in questions:
            name = f"json/{question['question']['uid']}.json"
            archive.writestr(name, json.dumps(question, ensure_ascii=False))
    return path


def invented_qe(n: int = 120) -> list[dict]:
    ministries = list(qe_an.load_ministries()["labels"])
    return [
        qe_question(
            number,
            ministries[number % len(ministries)],
            f"M. Zébulon{number} attire l'attention de M. le ministre de l'étrange sur les "
            f"gadgets n°{number}. Que compte faire le Gouvernement ?",
        )
        for number in range(1, n + 1)
    ]


def build_rows(loaded: ds.LoadedSource, source: str) -> list[dict]:
    info = ds.SOURCES[source]
    rows = [di.normalize_entry(item, info, rank + 1) for rank, item in enumerate(loaded.items)]
    return [di.finalize({**row, "split": "test"}) for row in rows]


def test_registry_of_public_sources(monkeypatch):
    qe, massive = ds.SOURCES["qe-an-ministere"], ds.SOURCES["massive-fr"]
    assert (qe.license, qe.private, qe.cloud_ok, qe.contamination) == (
        "Licence-Ouverte-Etalab",
        False,
        True,
        "unknown",
    )
    assert (massive.license, massive.private, massive.cloud_ok, massive.contamination) == (
        "CC-BY-4.0",
        False,
        True,
        "likely",
    )
    assert "qe-an-ministere" in ds.LOADERS and "massive-fr" in ds.LOADERS
    bench = ds.SOURCES["decisionbench-fr"]  # story 4d ; REFUSED reste vide
    assert (bench.license, bench.private, bench.cloud_ok, bench.contamination) == (
        "MIT",
        False,
        True,
        "unknown",
    )
    assert "decisionbench-fr" in ds.LOADERS and ds.REFUSED == {}
    monkeypatch.setitem(ds.REFUSED, "x-refusee", "motif inventé")
    with pytest.raises(ValueError, match="refusée : x-refusee"):
        ds.register_source(ds.DecisionSource("x-refusee", "MIT", False, True, "p", "unknown"))


def test_qe_sample_is_valid(tmp_path):
    archive = make_archive(tmp_path, invented_qe(120))
    loaded = qe_an.convert(archive, 100, seed=7)
    assert len(loaded.items) == 100 and loaded.skipped == {}
    for row in build_rows(loaded, "qe-an-ministere"):
        di.validate_item(row)
        assert (row["license"], row["private"], row["cloud_ok"]) == (
            "Licence-Ouverte-Etalab",
            False,
            True,
        )
        assert row["decision_type"] == "ministere" and row["origin_question_id"] is None
        assert row["group"].startswith("qe-an-ministere/l17-")


def test_qe_correct_option_is_among_ten_and_position_follows_seed(tmp_path):
    table = qe_an.load_ministries()
    keys = list(table["labels"])
    archive = make_archive(tmp_path, invented_qe(150))
    loaded = qe_an.convert(archive, 100, seed=7)
    answers = []
    for item in loaded.items:
        number = int(re.search(r"n°(\d+)", item["state"]).group(1))
        truth = table["labels"][keys[number % len(keys)]]
        question = item["questions"]["q1"]
        options = question["options"]
        assert len(options) == 10 and len({o["label"] for o in options}) == 10
        assert all(o["label"] in {v["fr"] for v in table["labels"].values()} for o in options)
        correct = next(o for o in options if o["key"] == question["answer"])
        assert (correct["label"], correct["label_en"]) == (truth["fr"], truth["en"])
        assert item["group"] == f"qe-an-ministere/l17-{keys[number % len(keys)]}"
        assert (
            question["instructions"] == "À quel ministère cette question écrite est-elle adressée ?"
        )
        answers.append(question["answer"])
    positions = Counter(answers)
    assert len(positions) >= 8 and positions["A"] < 30  # pas toujours « A » : suit la graine
    assert sum(positions.values()) == 100
    again = qe_an.convert(archive, 100, seed=7)
    other = qe_an.convert(archive, 100, seed=8)
    assert again.items == loaded.items
    assert [i["questions"] for i in other.items] != [i["questions"] for i in loaded.items]


def test_qe_sample_is_balanced_across_ministries(tmp_path):
    archive = make_archive(tmp_path, invented_qe(250))
    loaded = qe_an.convert(archive, 100, seed=3)
    counts = Counter(item["group"] for item in loaded.items)
    assert set(counts.values()) == {4}  # 25 ministères de la table, 4 questions chacun


@pytest.mark.parametrize(
    "text,expected",
    [
        (
            "Mme Zoé Titi attire l'attention de Mme la ministre de la culture sur la situation "
            "des théâtres.",
            "Mme Zoé Titi attire l'attention sur la situation des théâtres.",
        ),
        (
            "M. Max Toto interroge M. le ministre de l’intérieur sur les cambriolages.",
            "M. Max Toto interroge sur les cambriolages.",
        ),
        (
            "M. Max Toto alerte Mme la ministre déléguée auprès du ministre de la santé, chargée "
            "de la prévention, sur le bruit.",
            "M. Max Toto alerte sur le bruit.",
        ),
        (
            "M. Max Toto appelle l'attention de M. le Premier ministre sur le calendrier.",
            "M. Max Toto appelle l'attention sur le calendrier.",
        ),
        (
            "M. X interroge Mmes les ministres de la culture et de l'éducation sur les classes.",
            "M. X interroge sur les classes.",
        ),
        (
            "M. X interroge MM. les ministres de l'intérieur et des armées sur les casernes.",
            "M. X interroge sur les casernes.",
        ),
        ("Pas de destinataire dans ce texte.", "Pas de destinataire dans ce texte."),
    ],
)
def test_mention_rule_removes_the_recipient(text, expected):
    rule = qe_an.MentionRule()
    stripped = rule.strip(text)
    assert stripped == expected
    assert not rule.residual(stripped, "justice")


@pytest.mark.parametrize(
    "text,ministry",
    [
        ("Le ministère de la culture a répondu hier.", "sante"),  # titre resté
        ("M. le ministre de l'Intérieur n'a pas répondu.", "culture"),
        ("Mme la ministre de la Mer, chargée des ports.", "transition_ecologique"),
        ("M. X demande un bilan du ministère de la Mer.", "transition_ecologique"),
        ("Les secrétaires d'État ont répondu.", "culture"),
        ("Moyens alloués à la transition écologique.", "transition_ecologique"),  # mot seul
        ("La Culture de la betterave progresse.", "culture"),
        ("Les hôpitaux et la SANTÉ publique.", "sante"),
        ("Le budget des collectivités.", "comptes_publics"),  # mention de la table
    ],
)
def test_mention_rule_skips_when_the_recipient_may_remain(text, ministry):
    assert qe_an.MentionRule().residual(text, ministry)


def test_mention_rule_keeps_words_of_other_ministries():
    rule = qe_an.MentionRule()
    assert not rule.residual("La culture de la betterave progresse.", "agriculture")
    assert not rule.residual("Les cultures et la betterave.", "culture")  # mot entier seulement


def test_qe_recipient_never_stays_in_the_state(tmp_path):
    questions = [
        qe_question(
            1, "culture", "M. A attire l'attention de Mme la ministre de la culture sur X."
        ),
        qe_question(2, "sante", "M. B demande des précisions : le ministère de la santé a promis."),
        qe_question(3, "justice", "M. C demande de quoi la justice a besoin."),
        qe_question(4, "culture", "M. D demande de quoi les tribunaux ont besoin."),
    ]
    loaded = qe_an.convert(make_archive(tmp_path, questions), 10, seed=1)
    assert loaded.skipped == {"destinataire_restant": 2}
    states = {item["state"] for item in loaded.items}
    assert states == {
        "M. A attire l'attention sur X.",
        "M. D demande de quoi les tribunaux ont besoin.",
    }


def test_qe_skips_are_counted(tmp_path):
    unknown = qe_question(1, "culture", "M. A interroge M. le ministre de x sur Y.")
    unknown["question"]["minInt"]["abrege"] = "Ministère de la fantaisie"
    empty = qe_question(2, "culture", "   ")
    no_text = qe_question(3, "justice", "x")
    no_text["question"]["textesQuestion"] = None
    good = qe_question(4, "culture", "M. D interroge M. le ministre de la culture sur Z.")
    list_form = qe_question(5, "justice", "M. E demande ce qu'il en est.")
    list_form["question"]["textesQuestion"]["texteQuestion"] = [
        {"texte": "M. E demande ce qu'il en est."}
    ]
    loaded = qe_an.convert(
        make_archive(tmp_path, [unknown, empty, no_text, good, list_form]), 10, 1
    )
    assert loaded.skipped == {"ministere_hors_table": 1, "texte_vide": 2}
    assert [item["id"] for item in loaded.items] == [
        "decision/qe-an-ministere/0001",
        "decision/qe-an-ministere/0002",
    ]


def test_qe_pool_smaller_than_count_returns_everything(tmp_path):
    loaded = qe_an.convert(make_archive(tmp_path, invented_qe(30)), 100, seed=1)
    assert len(loaded.items) == 30  # set_builder refusera l'effectif demandé (select_rows)


def test_qe_loader_checks_the_pinned_archive(tmp_path):
    with pytest.raises(SourceIntegrityError, match="fetch-decision --source qe-an-ministere"):
        qe_an.load({"source": "qe-an-ministere", "count": 1, "seed": 1})


def test_qe_pin_is_an_immutable_snapshot():
    assert qe_an.ARCHIVE.url.startswith(
        "https://web.archive.org/web/20260522123552id_/https://data.assemblee-nationale.fr/"
    )
    assert qe_an.ARCHIVE.date == "2026-05-22"
    assert qe_an.ARCHIVE.sha256 == (
        "f0d3a7724def7e604e33290a4f2296f198df0f3fa75bcb6d973d4e5603b799b9"
    )
    assert qe_an.ARCHIVE.local_path(Path("raw")) == Path(
        "raw/url/f0d3a7724def/Questions_ecrites.json.zip"
    )
    with pytest.raises(ValueError, match="sha256"):
        PinnedUrl("https://x.test/a", "a.zip", "abc", "2026-01-01")


def test_ministry_table_is_consistent():
    table = qe_an.load_ministries()
    assert len(table["labels"]) == 25 and table["version"] == 1
    assert all(len(v["fr"]) <= 64 and len(v["en"]) <= 64 for v in table["labels"].values())
    assert len(table["aliases"]) == 69
    assert set(table["aliases"].values()) == set(table["labels"])


# --- massive-fr -----------------------------------------------------------------------------


def make_massive(tmp_path: Path, per_scenario: int = 3, *, names=None, with_meta=True) -> Path:
    import pyarrow as pa
    import pyarrow.parquet as pq

    declared, _ = massive_fr.load_scenarios()
    rows = {"id": [], "locale": [], "partition": [], "scenario": [], "utt": []}
    number = 0
    for scenario in range(len(declared)):
        for _ in range(per_scenario):
            rows["id"].append(str(number))
            rows["locale"].append("fr-FR")
            rows["partition"].append("test")
            rows["scenario"].append(scenario)
            rows["utt"].append(f"énoncé inventé numéro {number}")
            number += 1
    table = pa.table(rows)
    if with_meta:
        meta = {"info": {"features": {"scenario": {"names": names or declared}}}}
        table = table.replace_schema_metadata({"huggingface": json.dumps(meta)})
    path = tmp_path / "0000.parquet"
    pq.write_table(table, path)
    return path


def test_massive_sample_is_valid_public_and_labelled_likely(tmp_path):
    loaded = massive_fr.convert(make_massive(tmp_path), 18, seed=5)
    assert len(loaded.items) == 18 and loaded.skipped == {}
    rows = build_rows(loaded, "massive-fr")
    for row in rows:
        di.validate_item(row)
        assert (row["license"], row["private"], row["cloud_ok"]) == ("CC-BY-4.0", False, True)
        assert row["decision_type"] == "intention" and row["group"].startswith("massive-fr/")
        question = row["questions"]["q1"]
        assert question["instructions"] == "Quel est le scénario de cet énoncé ?"
        assert len(question["options"]) == 18
        assert all(o["label_en"] for o in question["options"])
    assert ds.SOURCES["massive-fr"].contamination == "likely"
    scenarios = Counter(
        next(
            o for o in r["questions"]["q1"]["options"] if o["key"] == r["questions"]["q1"]["answer"]
        )["label"]
        for r in rows
    )
    assert len(scenarios) == 18 and set(scenarios.values()) == {1}  # un énoncé par scénario


def test_massive_answer_matches_the_scenario_and_group_is_the_utterance_id(tmp_path):
    loaded = massive_fr.convert(make_massive(tmp_path), 54, seed=5)
    assert len(loaded.items) == 54
    item = loaded.items[0]  # énoncé 0 : scénario 0 (« social »)
    assert item["group"] == "massive-fr/0" and item["state"] == "énoncé inventé numéro 0"
    options = item["questions"]["q1"]["options"]
    answer = next(o for o in options if o["key"] == item["questions"]["q1"]["answer"])
    assert (answer["label"], answer["label_en"]) == ("Réseaux sociaux", "Social media")
    positions = Counter(i["questions"]["q1"]["answer"] for i in loaded.items)
    assert len(positions) >= 10 and positions["A"] < 15  # la position suit la graine


def test_massive_scenario_order_is_checked_against_the_file(tmp_path):
    names, _ = massive_fr.load_scenarios()
    swapped = [names[1], names[0], *names[2:]]
    with pytest.raises(ConfigError, match="l'ordre des scénarios"):
        massive_fr.convert(make_massive(tmp_path, names=swapped), 5, seed=1)
    loaded = massive_fr.convert(make_massive(tmp_path, with_meta=False), 5, seed=1)
    assert len(loaded.items) == 5  # sans métadonnées, la table versionnée fait foi


def test_massive_pin_and_labels():
    pin = massive_fr.TEST_FILE
    assert (pin.repo, pin.revision, pin.path) == (
        "AmazonScience/massive",
        "ed58ac423a2f4121720918bf5301577edce4ffd3",
        "fr-FR/test/0000.parquet",
    )
    assert pin.sha256 == "aacd57aa2bcf6e1d037a350a41b70cb756bbf51199d2023f40a3ebb9d38a1981"
    names, labels = massive_fr.load_scenarios()
    assert len(names) == 18 and names[0] == "social" and names[-1] == "weather"
    assert labels["iot"] == {"fr": "Objets connectés", "en": "Connected devices"}


# --- group des sources publiques ------------------------------------------------------------


def test_public_group_keeps_the_source_prefix():
    info = ds.SOURCES["massive-fr"]
    base = {
        "id": "decision/massive-fr/0001",
        "group": "massive-fr/12",
        "decision_type": "intention",
        "state": "texte",
        "questions": {"q1": {"type": "noul", "instructions": "Vrai ?", "answer": True}},
    }
    assert di.normalize_entry(base, info, 1)["group"] == "massive-fr/12"
    for bad in ("autre/12", "massive-fr/", "12", "massive-fr-bis/12"):
        with pytest.raises(di.DecisionItemError) as error:
            di.normalize_entry({**base, "group": bad}, info, 1)
        assert str(error.value) == (
            "decision/massive-fr/0001 : group : forme « massive-fr/<groupe> » attendue"
        )


# --- fetch-decision -------------------------------------------------------------------------


@pytest.fixture
def fake_pins(monkeypatch):
    """Deux sources aux fichiers inventés (empreinte de leur contenu) et un téléchargeur simulé."""
    blobs = {"hf": b"parquet invente", "url": b"archive inventee"}
    hf = RemoteFile("hf", "x/y", "a" * 40, "fr/0000.parquet", sha256_bytes(blobs["hf"]))
    url = PinnedUrl("https://x.test/a.zip", "a.zip", sha256_bytes(blobs["url"]), "2026-01-02")
    monkeypatch.setitem(commands.FILES, "massive-fr", (hf,))
    monkeypatch.setitem(commands.FILES, "qe-an-ministere", (url,))
    # `--all` lit aussi decisionbench-fr : pas de réseau, même pour elle.
    monkeypatch.setitem(commands.FILES, "decisionbench-fr", ())
    calls = []

    def downloader(remote, target):
        calls.append(remote.url)
        target.write_bytes(blobs["url" if isinstance(remote, PinnedUrl) else "hf"])

    monkeypatch.setattr(commands, "default_downloader", downloader)
    return calls, blobs, hf, url


def test_fetch_pins_and_does_not_download_twice(fake_pins):
    calls, blobs, hf, url = fake_pins
    assert main(["fetch-decision", "--source", "massive-fr", "--source", "qe-an-ministere"]) == 0
    assert calls == [hf.url, url.url]
    stored = hf.local_path(commands.raw_dir("massive-fr"))
    assert stored.read_bytes() == blobs["hf"]
    assert url.local_path(commands.raw_dir("qe-an-ministere")).read_bytes() == blobs["url"]
    assert main(["fetch-decision", "--all"]) == 0
    assert calls == [hf.url, url.url]  # second lancement : rien n'est retéléchargé
    log = (paths.data_root() / "decision-sources" / "log-fetch-decision.log").read_text("utf-8")
    assert f"sha256 {sha256_bytes(blobs['hf'])}" in log and f"révision {'a' * 40}" in log
    assert "révision 2026-01-02" in log and "déjà présent, empreinte vérifiée" in log


def test_fetch_rejects_an_unexpected_digest_and_removes_the_file(fake_pins, monkeypatch):
    calls, blobs, hf, _ = fake_pins

    def tampered(remote, target):
        target.write_bytes(b"autre contenu")

    monkeypatch.setattr(commands, "default_downloader", tampered)
    assert main(["fetch-decision", "--source", "massive-fr"]) == 1
    assert not hf.local_path(commands.raw_dir("massive-fr")).exists()
    with pytest.raises(SourceIntegrityError, match="Empreinte inattendue"):
        commands.fetch_decision_source("massive-fr", tampered)
    # un fichier local modifié est supprimé, le lancement suivant le retélécharge
    stored = hf.local_path(commands.raw_dir("massive-fr"))
    stored.parent.mkdir(parents=True, exist_ok=True)
    stored.write_bytes(b"modifie")
    assert main(["fetch-decision", "--source", "massive-fr"]) == 1
    assert not stored.exists()
    monkeypatch.setattr(commands, "default_downloader", lambda r, t: t.write_bytes(blobs["hf"]))
    assert main(["fetch-decision", "--source", "massive-fr"]) == 0
    assert stored.read_bytes() == blobs["hf"]
    assert calls == []


@pytest.mark.parametrize(
    "slug,fragment",
    [
        ("x-refusee", "Source refusée « x-refusee » : motif inventé"),
        ("tools-fr-decision", "conversion de set-v3 : rien à télécharger"),
        ("inconnue", "source inconnue"),
    ],
)
def test_fetch_refuses_without_downloading(fake_pins, slug, fragment, capsys, monkeypatch):
    calls, *_ = fake_pins
    monkeypatch.setitem(ds.REFUSED, "x-refusee", "motif inventé")
    assert main(["fetch-decision", "--source", slug]) == 2
    assert fragment in capsys.readouterr().err
    assert calls == []


def test_fetch_needs_the_machine_lock(fake_pins):
    from slm_quality_bench.common.locks import FileLock

    calls, *_ = fake_pins
    with FileLock(paths.machine_lock_path()):
        assert main(["fetch-decision", "--source", "massive-fr"]) == 1
    assert calls == []


@pytest.mark.parametrize(
    "remote",
    [
        RemoteFile("hf", "x/y", "b" * 40, "f.parquet", "0" * 64),
        PinnedUrl("https://x.test/a.zip", "a.zip", "1" * 64, "2026-01-02"),
    ],
    ids=["depot", "url"],
)
def test_fetch_downloader_defers_to_the_questions_one(monkeypatch, tmp_path, remote):
    from slm_quality_bench.questions.importers import remote as questions_remote

    seen = []
    monkeypatch.setattr(
        questions_remote, "default_downloader", lambda r, t: seen.append((r.url, t.name))
    )
    commands.default_downloader(remote, tmp_path / "f.part")
    assert seen == [(remote.url, "f.part")]


def test_pinned_url_is_read_as_is_by_the_questions_downloader(monkeypatch, tmp_path):
    from slm_quality_bench.questions.importers import remote as questions_remote

    opened = []

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, size=-1):
            return b"" if opened else opened.append("lu") or b"contenu"

    monkeypatch.setattr(questions_remote.urllib.request, "urlopen", lambda url, timeout: Response())
    pin = PinnedUrl("https://x.test/a.zip", "a.zip", "1" * 64, "2026-01-02")
    target = tmp_path / "a.part"
    commands.default_downloader(pin, target)
    assert pin.host == "github" and target.read_bytes() == b"contenu"


# --- sens des imports -----------------------------------------------------------------------


def _imported_modules(path: Path) -> set[str]:
    """Modules du paquet atteints par un fichier, en noms pointés relatifs au paquet."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    relative = path.relative_to(PACKAGE).with_suffix("").parts
    package = list(relative[:-1])
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(
                alias.name.removeprefix("slm_quality_bench.")
                for alias in node.names
                if alias.name.startswith("slm_quality_bench")
            )
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package[: len(package) - (node.level - 1)] if node.level > 1 else package
                module = ".".join([*base, *(node.module.split(".") if node.module else [])])
                found.add(module)
                found.update(f"{module}.{alias.name}" for alias in node.names)
            elif node.module and node.module.startswith("slm_quality_bench"):
                module = node.module.removeprefix("slm_quality_bench").lstrip(".")
                found.add(module)
                found.update(f"{module}.{alias.name}".lstrip(".") for alias in node.names)
    return found


def test_questions_never_imports_decision():
    offenders = [
        f"{path.relative_to(PACKAGE).as_posix()} -> {module}"
        for path in sorted((PACKAGE / "questions").rglob("*.py"))
        for module in _imported_modules(path)
        if module == "decision" or module.startswith("decision.")
    ]
    assert offenders == []


def test_decision_stays_out_of_forbidden_packages():
    forbidden = ("generation", "grading", "judge", "report")
    files = sorted((PACKAGE / "decision").rglob("*.py"))
    assert {p.name for p in files} >= {"qe_an.py", "massive_fr.py", "commands.py", "convert_set.py"}
    offenders = [
        f"{path.relative_to(PACKAGE).as_posix()} -> {module}"
        for path in files
        for module in _imported_modules(path)
        if module.split(".")[0] in forbidden
    ]
    assert offenders == []


def test_import_scanner_sees_relative_imports():
    modules = _imported_modules(PACKAGE / "decision" / "importers" / "commands.py")
    assert {"common.paths", "decision.sources", "decision.importers.massive_fr"} <= modules
    assert "questions.importers.remote" in modules  # importé à l'exécution seulement


def test_registration_does_not_load_the_network_stack():
    import subprocess
    import sys

    code = (
        "import sys; import slm_quality_bench.decision.importers; "
        "print('huggingface_hub' in sys.modules)"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, cwd=PACKAGE.parent, check=True
    )
    assert out.stdout.strip() == "False"
