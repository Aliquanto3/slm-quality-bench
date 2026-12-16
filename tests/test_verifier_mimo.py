"""Script ``verifier_mimo.py`` : items inventés, client simulé, aucun réseau."""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.decision_factories import choice_question, entry, noul_question, write_private

SCRIPT = (
    Path(__file__).resolve().parent.parent
    / "docs"
    / "mesures"
    / "decision-fr-redaction"
    / "verifier_mimo.py"
)
_spec = importlib.util.spec_from_file_location("verifier_mimo", SCRIPT)
vm = importlib.util.module_from_spec(_spec)
sys.modules["verifier_mimo"] = vm
_spec.loader.exec_module(vm)


class FakeClient:
    """Répond « B »/« oui » (comme l'auteur) sauf sur les états de ``disagree``."""

    def __init__(self, disagree=(), tokens=(100, 5), content=None):
        self.disagree = set(disagree)
        self.tokens = tokens
        self.content = content
        self.calls: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        self.calls.append(kwargs)
        user = kwargs["messages"][-1]["content"]
        number = int(re.search(r"Zébulon(\d+)", user).group(1))
        if self.content is not None:
            text = self.content
        elif "oui ou non" in user:
            text = "non" if number in self.disagree else "oui"
        else:
            text = "A" if number in self.disagree else "B"
        message = SimpleNamespace(content=text)
        choice = SimpleNamespace(finish_reason="stop", message=message)
        usage = SimpleNamespace(prompt_tokens=self.tokens[0], completion_tokens=self.tokens[1])
        return SimpleNamespace(choices=[choice], usage=usage)


def make_entries(count, types=("tri",)):
    questions = {"q1": choice_question(), "q2": noul_question(True)}
    return [
        entry(n, decision_type=types[n % len(types)], generated=True, questions=questions)
        for n in range(1, count + 1)
    ]


def run(tmp_path, entries, client, *extra):
    write_private(tmp_path, entries)
    out = tmp_path / "review"
    args = ["--file", str(tmp_path / "private" / "decision-fr.yaml"), "--out-dir", str(out)]
    code = vm.main([*args, *extra], client=client, sleep=lambda _s: None)
    return code, out


def test_un_desaccord_isole(tmp_path, capsys):
    client = FakeClient(disagree={2})
    code, out = run(tmp_path, make_entries(3), client)
    assert code == 0
    disagreements = (out / "desaccords.md").read_text(encoding="utf-8")
    assert "decision/decision-fr/0002" in disagreements
    assert "decision/decision-fr/0001" not in disagreements
    assert "decision/decision-fr/0003" not in disagreements
    assert "Réponse de l'auteur : B (Libellé élu 1)" in disagreements
    assert "Réponse de mimo : A (Libellé élu 0)" in disagreements
    assert "Décision d'Anaël : [ ] garder  [ ] corriger en …  [ ] retirer" in disagreements
    sample = (out / "echantillon.md").read_text(encoding="utf-8")
    assert "decision/decision-fr/0002" not in sample
    assert "decision/decision-fr/0001" in sample and "decision/decision-fr/0003" in sample
    assert "[ ] juste  [ ] réponse fausse  [ ] ambigu" in sample
    stats = json.loads((out / "stats.json").read_text(encoding="utf-8"))
    assert stats["items"] == 3 and stats["requests_answered"] == 6
    assert stats["items_in_disagreement"] == 1
    assert stats["disagreements_by_type"] == {"tri": 1}
    assert stats["disagreements_by_question"] == {"q1": 1, "q2": 1}
    assert stats["agreements"] == 4 and stats["unreadable"] == 0 and stats["complete"] is True
    assert "Zébulon" not in json.dumps(stats)
    assert len(client.calls) == 6
    assert "Coût cumulé" in capsys.readouterr().out


def test_aucune_reponse_de_l_auteur_envoyee(tmp_path):
    base = make_entries(1)
    other = make_entries(1)
    other[0]["questions"]["q1"]["answer"] = "C"
    other[0]["questions"]["q2"]["answer"] = False
    messages = []
    for index, entries in enumerate((base, other)):
        client = FakeClient()
        run(tmp_path / str(index), entries, client)
        messages.append([c["messages"] for c in client.calls])
    assert messages[0] == messages[1]
    body = json.dumps(messages[0], ensure_ascii=False)
    assert "answer" not in body and "auteur" not in body
    first = messages[0][0][1]["content"]
    assert "A. Libellé élu 0" in first and "B. Libellé élu 1" in first
    assert "Zébulon1" in first


def test_plafond_de_cout(tmp_path, capsys):
    client = FakeClient(tokens=(1_000_000, 0))  # 0,435 $ par requête
    code, out = run(tmp_path, make_entries(3), client, "--max-cost-usd", "0.87")
    assert code == 1
    assert len(client.calls) == 2  # la troisième dépasserait le plafond
    err = capsys.readouterr().err
    assert "Plafond de coût" in err and "0.8700" in err
    stats = json.loads((out / "stats.json").read_text(encoding="utf-8"))
    assert stats["complete"] is False and stats["requests_answered"] == 2
    assert stats["cost_usd"] == pytest.approx(0.87)
    assert len((out / "mimo_answers.jsonl").read_text(encoding="utf-8").splitlines()) == 2


def test_reprise_sans_renvoi(tmp_path):
    entries = make_entries(3)
    first = FakeClient(tokens=(1_000_000, 0))
    run(tmp_path, entries, first, "--max-cost-usd", "0.87")
    second = FakeClient()
    code, out = run(tmp_path, entries, second, "--max-cost-usd", "5")
    assert code == 0 and len(second.calls) == 4
    sent = {c["messages"][-1]["content"] for c in first.calls + second.calls}
    assert len(sent) == 6  # aucune question envoyée deux fois
    stats = json.loads((out / "stats.json").read_text(encoding="utf-8"))
    assert stats["complete"] is True and stats["cost_usd"] > 0.87
    third = FakeClient()
    run(tmp_path, entries, third)
    assert third.calls == []


def test_reprise_ignore_ligne_coupee(tmp_path):
    path = tmp_path / "a.jsonl"
    path.write_text('{"key": "x|q1", "answer": "B"}\n{"key": "y|q', encoding="utf-8")
    assert list(vm.read_done(path)) == ["x|q1"]


def test_dry_run_sans_client(tmp_path, capsys):
    write_private(tmp_path, make_entries(3))
    path = str(tmp_path / "private" / "decision-fr.yaml")
    code = vm.main(["--file", path, "--out-dir", str(tmp_path / "o"), "--dry-run"], client=None)
    assert code == 0
    out = capsys.readouterr().out
    assert "3 items, 6 requêtes dont 6 à envoyer" in out and "Aucun envoi" in out
    assert not (tmp_path / "o").exists()


def test_reponse_illisible_comptee_a_part(tmp_path, capsys):
    client = FakeClient(content="je ne sais pas")
    code, out = run(tmp_path, make_entries(2), client)
    assert code == 0
    stats = json.loads((out / "stats.json").read_text(encoding="utf-8"))
    assert stats["unreadable"] == 4 and stats["agreements"] == 0
    assert stats["items_in_disagreement"] == 0
    assert "Avertissement : 4 réponses illisibles sur 4" in capsys.readouterr().err
    sample = (out / "echantillon.md").read_text(encoding="utf-8")
    assert "decision/decision-fr/0001" in sample


def test_echantillon_par_type_et_graine(tmp_path):
    entries = make_entries(60, types=("tri", "route", "urgence"))
    entries += make_entries(70)[60:]  # ids 61 à 70, type tri
    for position, row in enumerate(entries):
        row["id"] = f"decision/decision-fr/{position + 1:04d}"
        row["group"] = f"decision-fr/{position + 1:04d}"
        row["state"] = f"Zébulon{position + 1} signale."
    samples = []
    for index, seed in enumerate((1, 1, 2)):
        code, out = run(tmp_path / str(index), entries, FakeClient(), "--seed", str(seed))
        assert code == 0
        samples.append((out / "echantillon.md").read_text(encoding="utf-8"))
    counts = {
        kind: len(re.findall(rf"\({kind}\)", samples[0])) for kind in ("tri", "route", "urgence")
    }
    assert counts == {"tri": 20, "route": 20, "urgence": 20}
    assert samples[0] == samples[1] != samples[2]
    stats = json.loads((tmp_path / "0" / "review" / "stats.json").read_text(encoding="utf-8"))
    assert stats["sample_size"] == 60


def test_echantillon_tous_si_moins(tmp_path):
    items = [{"id": f"i{n}", "decision_type": "t"} for n in range(5)]
    assert len(vm.draw_sample(items, {"i1"}, 7, 20)) == 4


def test_analyse_des_reponses():
    choice, noul = choice_question(), noul_question()
    assert vm.parse_answer(" **b**. ", choice) == "B"
    assert vm.parse_answer("Z", choice) is None
    assert vm.parse_answer("B, parce que", choice) is None
    assert vm.parse_answer("Oui.", noul) is True
    assert vm.parse_answer("NON", noul) is False
    assert vm.parse_answer("peut-être", noul) is None
    assert vm.parse_answer("", noul) is None


def test_cle_absente_refusee(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("MIMO_API_KEY", raising=False)
    write_private(tmp_path, make_entries(1))
    path = str(tmp_path / "private" / "decision-fr.yaml")
    assert vm.main(["--file", path, "--out-dir", str(tmp_path / "o")]) == 2
    assert "MIMO_API_KEY" in capsys.readouterr().err


def test_fichier_absent(tmp_path, capsys):
    assert vm.main(["--file", str(tmp_path / "nope.yaml")]) == 2
    assert "Erreur de configuration" in capsys.readouterr().err
