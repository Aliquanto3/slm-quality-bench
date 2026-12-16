"""Source ``decisionbench-fr`` (story 4d) : lecteur de littéraux TypeScript et conversion.

Tout l'échantillon est inventé, au format des fichiers ``src/bench/core/*.ts`` de DecisionBench :
aucun texte réel du dépôt n'entre ici. Sans réseau : le téléchargeur est simulé.
"""

from __future__ import annotations

import json
import re
from collections import Counter

import pytest

from slm_quality_bench.__main__ import main
from slm_quality_bench.common import paths
from slm_quality_bench.common.canonical import sha256_bytes
from slm_quality_bench.decision import items as di
from slm_quality_bench.decision import sources as ds
from slm_quality_bench.decision.importers import commands
from slm_quality_bench.decision.importers import decisionbench_fr as db
from slm_quality_bench.decision.importers import tslite
from slm_quality_bench.decision.importers.shared import PinnedUrl
from slm_quality_bench.questions.pinned import SourceIntegrityError

# --- Échantillon inventé -----------------------------------------------------------------------

SAMPLE = r"""
import type { CoreLang, Pair } from './pair.ts'

// Un commentaire avec une apostrophe : l'état ne doit pas le lire.
const GRID = {
  fr: `Ligne un
Ligne "deux" avec \`accent\` et un tiret — long ${1 + 1}`,
  en: `Line one
Line "two"`,
}
const SCALE = {
  fr: ['Très bas', 'Bas', 'Moyen', 'Haut'],
  en: ['Very low', 'Low', 'Medium', 'High'],
}
const PREFIX = 'Préfixe : '
const SEED = 7
const count = (lang: CoreLang) => lang === 'fr' ? 'un' : 'one'
function synthetic(lang: CoreLang) {
  const re = /it's \/ "quoted"/g
  return [1, 2, 3].map((n) => `${n} ${lang}`)
}
const LONG = 'mot '.repeat(10)

export const BASE: Pair[] = [
  {
    id: 'mix-all-types',
    category: 'Support',
    complexity: 'simple',
    length: 'court',
    expected: { urgent: true, team: 'technical', mood: 2, cut: false },
    fr: {
      name: 'Mélange',
      description: 'Un noul, un choice, un score.',
      state: 'Le service est tombé ce matin.',
      questions: {
        urgent: { type: 'noul', instructions: 'Est-ce urgent ?' },
        team: {
          type: 'choice',
          instructions: 'Quelle équipe ?',
          criteria: { billing: 'Paiements', technical: 'Pannes', sales: 'Tarifs' },
        },
        mood: { type: 'score', instructions: 'Quelle humeur ?', criteria: SCALE.fr },
        cut: { type: 'noul', instructions: 'Coupé ?', },
      },
    },
    en: {
      name: 'Mix',
      description: 'One of each.',
      state: 'The service went down this morning.',
      questions: {
        urgent: { type: 'noul', instructions: 'Is it urgent?' },
        team: {
          type: 'choice',
          instructions: 'Which team?',
          criteria: { billing: 'Payments', technical: 'Outages', sales: 'Pricing' },
        },
        mood: { type: 'score', instructions: 'What mood?', criteria: SCALE.en },
        cut: { type: 'noul', instructions: 'Cut?' },
      },
    },
  },
  {
    id: 'accepted-list',
    category: 'Calibration',
    complexity: 'complexe',
    length: 'court',
    expected: { team: ['billing', 'sales'], ok: [0.15, 0.85], mood: [1, 2], keep: 'b' },
    fr: {
      name: 'Liste',
      description: 'Réponses acceptées.',
      state: PREFIX + `Texte ${SEED} ${GRID.fr}`,
      questions: {
        team: { type: 'choice', instructions: 'Quelle équipe ?', criteria: { billing: 'P', sales: 'T' } },
        ok: { type: 'noul', instructions: 'Satisfait ?' },
        mood: { type: 'score', instructions: 'Humeur ?', criteria: SCALE.fr },
        keep: { type: 'choice', instructions: 'Laquelle ?', criteria: { a: 'Un', b: 'Deux' } },
      },
    },
    en: {
      name: 'List',
      description: 'Accepted answers.',
      state: 'Text',
      questions: {
        team: { type: 'choice', instructions: 'Which team?', criteria: { billing: 'P', sales: 'T' } },
        ok: { type: 'noul', instructions: 'Satisfied?' },
        mood: { type: 'score', instructions: 'Mood?', criteria: SCALE.en },
        keep: { type: 'choice', instructions: 'Which one?', criteria: { a: 'One', b: 'Two' } },
      },
    },
  },
  {
    id: 'json-state',
    category: 'Structured data',
    complexity: 'simple',
    length: 'moyen',
    expected: { total: 'Haut' },
    fr: {
      name: 'Etat JSON',
      description: 'Etat objet.',
      state: { period: 'février', rows: [{ id: 1, label: 'café' }], ...{ extra: true } },
      questions: {
        total: { type: 'score', instructions: 'Niveau ?', criteria: SCALE.fr },
      },
    },
    en: {
      name: 'JSON state',
      description: 'Object state.',
      state: { period: 'February' },
      questions: { total: { type: 'score', instructions: 'Level?', criteria: SCALE.en } },
    },
  },
  {
    id: 'needs-code',
    category: 'Reasoning',
    complexity: 'simple',
    length: 'long',
    expected: { n: true },
    fr: {
      name: 'Code',
      description: 'Etat calculé.',
      state: { rows: synthetic('fr') },
      questions: { n: { type: 'noul', instructions: 'Vrai ?' } },
    },
    en: {
      name: 'Code',
      description: 'Computed state.',
      state: { rows: synthetic('en') },
      questions: { n: { type: 'noul', instructions: 'True?' } },
    },
  },
  {
    id: 'only-interval',
    category: 'Calibration',
    complexity: 'complexe',
    length: 'court',
    expected: { ok: [0.2, 0.8] },
    fr: {
      name: 'Intervalle',
      description: 'Rien à garder.',
      state: 'Ok.',
      questions: { ok: { type: 'noul', instructions: 'Satisfait ?' } },
    },
    en: {
      name: 'Interval',
      description: 'Nothing to keep.',
      state: 'Okay.',
      questions: { ok: { type: 'noul', instructions: 'Satisfied?' } },
    },
  },
]
"""

MANY_CHOICES = ", ".join(f"o{n}: 'D{n}'" for n in range(21))
MANY_LEVELS = ", ".join(f"'N{n}'" for n in range(11))
SAMPLE_TWO = f"""
export const LOGIC: Pair[] = [
  {{
    id: 'too-many',
    category: 'Logic',
    complexity: 'simple',
    length: 'court',
    expected: {{ c: 'o3', s: 4, c2: 'o9' }},
    fr: {{
      name: 'Trop',
      description: 'Limites.',
      state: 'Texte.',
      questions: {{
        c: {{ type: 'choice', instructions: 'Parmi 21 ?', criteria: {{ {MANY_CHOICES} }} }},
        s: {{ type: 'score', instructions: 'Sur 11 ?', criteria: [{MANY_LEVELS}] }},
        c2: {{ type: 'choice', instructions: 'Hors liste ?', criteria: {{ a: 'A', b: 'B' }} }},
      }},
    }},
    en: {{ name: 'x', description: 'x', state: 'x', questions: {{}} }},
  }},
  {{
    id: 'long-state',
    category: 'Logic',
    complexity: 'simple',
    length: 'long',
    expected: {{ n: false }},
    fr: {{
      name: 'Long',
      description: 'Plus de 6000 tokens.',
      state: '{"mot " * 6200}',
      questions: {{ n: {{ type: 'noul', instructions: 'Vrai ?' }} }},
    }},
    en: {{ name: 'x', description: 'x', state: 'x', questions: {{ n: {{ type: 'noul', instructions: 'T?' }} }} }},
  }},
  {{
    id: 'short-keep',
    category: 'Logic',
    complexity: 'simple',
    length: 'court',
    expected: {{ n: false }},
    fr: {{
      name: 'Court',
      description: 'Garde.',
      state: 'Texte court.',
      questions: {{ n: {{ type: 'noul', instructions: 'Vrai ?' }} }},
    }},
    en: {{ name: 'x', description: 'x', state: 'x', questions: {{ n: {{ type: 'noul', instructions: 'T?' }} }} }},
  }},
]
"""


def load_sample() -> ds.LoadedSource:
    return db.convert_sources({"base": SAMPLE, "logic": SAMPLE_TWO})


@pytest.fixture(scope="module")
def sample() -> ds.LoadedSource:
    return load_sample()


def by_group(loaded: ds.LoadedSource) -> dict[str, dict]:
    return {item["group"]: item for item in loaded.items}


# --- Lecteur TypeScript ------------------------------------------------------------------------


def evaluate(source: str, name: str):
    module = tslite.Module(source)
    return module.evaluate(module.consts[name])


@pytest.mark.parametrize(
    ("literal", "expected"),
    [
        ("'a\\'b'", "a'b"),
        ('"a\\"b\\n"', 'a"b\n'),
        ("'\\u00e9\\u{1F600}\\x41\\0'", "é\U0001f600A\0"),
        ("`a\\`b\\${c}`", "a`b${c}"),
        ("`ligne\r\nsuite`", "ligne\nsuite"),
        ("`${1 + 2} et ${'x' + 'y'} et ${[3][0]}`", "3 et xy et 3"),
        ("`a${`b${'c'}`}d`", "abcd"),
        ("'a' + 'b' + `c`", "abc"),
        ("[1, 2.5, -3, 1_000, 0.5e1]", [1, 2.5, -3, 1000, 5.0]),
        ("[1, , 2,]", [1, 2]),
        ("{ a: 1, 'b-c': 2, 3: 'x', d, }", {"a": 1, "b-c": 2, "3": "x", "d": 4}),
        ("{ ...{ a: 1 }, b: [...[1, 2], 3] }", {"a": 1, "b": [1, 2, 3]}),
        ("true", True),
        ("null", None),
        ("'x' as const", "x"),
        ("{ a: ['x'] as const }", {"a": ["x"]}),
        ("(1 + 2)", 3),
    ],
)
def test_literals_are_evaluated(literal, expected):
    source = f"const d = 4\nconst value = {literal}\n"
    assert evaluate(source, "value") == expected


def test_ternary_on_a_constant():
    source = "const cond = true\nconst value = cond ? 'oui' : 'non'\n"
    assert evaluate(source, "value") == "oui"


def test_comments_and_regex_do_not_confuse_the_lexer():
    source = """
// const hidden = 'apostrophe ' dans un commentaire
/* const hidden2 = ` ouvert */
function f(s: string) { return s.replace(/['"`\\/]/g, '').split(/[/]\\//) }
const url = 'https://x.test/a'  // fin de ligne
const after: string = "ok"
"""
    module = tslite.Module(source)
    assert set(module.consts) == {"url", "after"}
    assert module.evaluate(module.consts["url"]) == "https://x.test/a"
    assert module.evaluate(module.consts["after"]) == "ok"


def test_constants_members_and_indexes():
    source = """
const A = { fr: 'bonjour', en: 'hello', list: ['x', 'y'] }
const B = A.fr + ' ' + A['en'] + ' ' + A.list[1]
const C: Record<string, string[]> = { k: [A.list[0], `${B}!`] }
"""
    assert evaluate(source, "B") == "bonjour hello y"
    assert evaluate(source, "C") == {"k": ["x", "bonjour hello y!"]}


def test_code_is_never_executed():
    source = """
const f = (n: number) => n + 1
const g = function () { return 1 }
const calls = f(2)
const mapped = [1, 2].map((n) => n)
const unknown = MISSING.fr
const cycle = cycle2
const cycle2 = cycle
const ok = 'fin'
"""
    module = tslite.Module(source)
    for name in ("f", "g", "calls", "mapped", "unknown", "cycle"):
        with pytest.raises(tslite.TsUnsupportedError):
            module.evaluate(module.consts[name])
    assert module.evaluate(module.consts["ok"]) == "fin"


def test_broken_element_only_breaks_what_uses_it():
    source = "const D = { good: 'oui', bad: @@@, tail: 'fin' }\nconst E = ['a', ###, 'b']\nconst K = 'k'\n"
    module = tslite.Module(source)
    node = module.consts["D"]
    assert module.evaluate(tslite.prop(node, "good")) == "oui"
    assert module.evaluate(tslite.prop(node, "tail")) == "fin"
    with pytest.raises(tslite.TsError, match="élément illisible"):
        module.evaluate(node)
    assert module.evaluate(module.consts["K"]) == "k"


def test_lexer_errors_are_named():
    for source, fragment in [
        ("const a = 'ouverte\n", "chaîne non fermée"),
        ("const a = `ouvert", "gabarit non fermé"),
        ("const a = /* ouvert", "commentaire non fermé"),
        ("const a = '\\u12'", "échappement"),
    ]:
        with pytest.raises(tslite.TsError, match=fragment):
            tslite.Module(source)


# --- Conversion --------------------------------------------------------------------------------


def test_sample_items_are_valid_public_mit_with_prefixed_group(sample):
    info = ds.SOURCES["decisionbench-fr"]
    assert (info.license, info.private, info.cloud_ok, info.contamination) == (
        "MIT",
        False,
        True,
        "unknown",
    )
    assert [item["id"] for item in sample.items] == [
        f"decision/decisionbench-fr/{n:04d}" for n in range(1, 5)
    ]
    for position, entry in enumerate(sample.items, 1):
        row = di.finalize(di.normalize_entry(entry, info, position))
        di.validate_item(row)
        assert (row["license"], row["private"], row["cloud_ok"]) == ("MIT", False, True)
        assert row["group"].startswith("decisionbench-fr/")
        assert row["decision_type"] == "bench"
        assert row["source"] == "decisionbench-fr"
    assert sorted(by_group(sample)) == [
        "decisionbench-fr/accepted-list",
        "decisionbench-fr/json-state",
        "decisionbench-fr/mix-all-types",
        "decisionbench-fr/short-keep",
    ]


def test_mixed_case_answers_and_english_labels(sample):
    item = by_group(sample)["decisionbench-fr/mix-all-types"]
    assert item["state"] == "Le service est tombé ce matin."
    assert list(item["questions"]) == ["q1", "q2", "q3", "q4"]
    assert item["questions"]["q1"] == {
        "type": "noul",
        "instructions": "Est-ce urgent ?",
        "answer": True,
    }
    team = item["questions"]["q2"]
    assert team["options"] == [
        {
            "key": "A",
            "label": "billing",
            "label_en": "billing",
            "description": "Paiements",
            "description_en": "Payments",
        },
        {
            "key": "B",
            "label": "technical",
            "label_en": "technical",
            "description": "Pannes",
            "description_en": "Outages",
        },
        {
            "key": "C",
            "label": "sales",
            "label_en": "sales",
            "description": "Tarifs",
            "description_en": "Pricing",
        },
    ]
    assert team["answer"] == "B"  # « technical » : le libellé attendu
    mood = item["questions"]["q3"]
    assert [(lv["key"], lv["label"], lv["label_en"]) for lv in mood["levels"]] == [
        ("1", "Très bas", "Very low"),
        ("2", "Bas", "Low"),
        ("3", "Moyen", "Medium"),
        ("4", "Haut", "High"),
    ]
    assert mood["answer"] == "3"  # rang attendu 2, compté à partir de 0
    assert item["questions"]["q4"]["answer"] is False


def test_score_answer_by_level_label_and_json_state(sample):
    item = by_group(sample)["decisionbench-fr/json-state"]
    assert item["questions"]["q1"]["answer"] == "4"  # « Haut », dernier des quatre niveaux
    assert json.loads(item["state"]) == {
        "period": "février",
        "rows": [{"id": 1, "label": "café"}],
        "extra": True,
    }
    assert item["state"].startswith(
        '{\n  "extra": true,\n  "period": "février"'
    )  # indent=2, clés triées


def test_lists_and_intervals_are_skipped_and_counted(sample):
    item = by_group(sample)["decisionbench-fr/accepted-list"]
    assert list(item["questions"]) == ["q1"]
    assert item["questions"]["q1"]["answer"] == "B"  # « b » : seule question à réponse unique
    assert item["state"].startswith('Préfixe : Texte 7 Ligne un\nLigne "deux" avec `accent`')
    assert item["state"].endswith("long 2")
    assert sample.skipped["question_liste_de_reponses"] == 1
    assert (
        sample.skipped["question_intervalle"] == 3
    )  # noul [0.15, 0.85], score [1, 2], et `only-interval`


def test_whole_item_skips_are_counted(sample):
    assert sample.skipped == {
        "cas_a_executer": 1,
        "plus_de_6000_tokens": 1,
        "question_attendu_hors_options": 1,
        "question_intervalle": 3,  # + le cas `only-interval`, dont la seule question tombe
        "question_liste_de_reponses": 1,
        "question_plus_de_10_niveaux": 1,
        "question_plus_de_20_options": 1,
        "sans_question_restante": 2,  # `only-interval` et `too-many`
    }
    assert "decisionbench-fr/only-interval" not in by_group(sample)
    assert "decisionbench-fr/too-many" not in by_group(sample)
    assert "decisionbench-fr/long-state" not in by_group(sample)
    assert "decisionbench-fr/needs-code" not in by_group(sample)


def test_too_long_item_does_not_count_its_questions_twice():
    loaded = db.convert_sources({"logic": SAMPLE_TWO})
    assert loaded.skipped["plus_de_6000_tokens"] == 1
    assert [item["group"] for item in loaded.items] == ["decisionbench-fr/short-keep"]


def test_conversion_is_deterministic():
    assert load_sample() == load_sample()


def test_choice_without_english_side_has_no_english_labels():
    source = """
export const BASE: Pair[] = [{
  id: 'no-en', category: 'x', complexity: 'simple', length: 'court', expected: { c: 'a', s: 1 },
  fr: { name: 'n', description: 'd', state: 'Etat.', questions: {
    c: { type: 'choice', instructions: 'Choix ?', criteria: { a: 'Un', b: '' } },
    s: { type: 'score', instructions: 'Niveau ?', criteria: ['Bas', 'Haut'] },
  } },
  en: { name: 'n', description: 'd', state: synth('en'), questions: synth('en') },
}]
"""
    loaded = db.convert_sources({"base": source})
    questions = loaded.items[0]["questions"]
    assert questions["q1"]["options"] == [
        {"key": "A", "label": "a", "description": "Un"},
        {"key": "B", "label": "b"},
    ]
    assert questions["q2"]["levels"] == [
        {"key": "1", "label": "Bas"},
        {"key": "2", "label": "Haut"},
    ]
    assert questions["q2"]["answer"] == "2"
    assert loaded.skipped == {"garde_sans_cote_en": 1}


@pytest.mark.parametrize(
    ("question", "expected", "reason"),
    [
        ({"type": "noul", "instructions": "x"}, 1, "attendu_inattendu"),
        ({"type": "noul", "instructions": "x"}, "oui", "attendu_inattendu"),
        ({"type": "noul", "instructions": "x"}, [0.1, 0.9], "intervalle"),
        (
            {"type": "choice", "instructions": "x", "criteria": {"a": "A"}},
            "a",
            "moins_de_2_options",
        ),
        (
            {"type": "choice", "instructions": "x", "criteria": {"a": "A", "b": "B"}},
            ["a"],
            "liste_de_reponses",
        ),
        (
            {"type": "choice", "instructions": "x", "criteria": {"a": "A", "b": "B"}},
            "c",
            "attendu_hors_options",
        ),
        (
            {"type": "choice", "instructions": "x", "criteria": {"a" * 65: "A", "b": "B"}},
            "b",
            "libelle_invalide",
        ),
        (
            {"type": "choice", "instructions": "x", "criteria": ["a", "b"]},
            "a",
            "criteres_invalides",
        ),
        (
            {"type": "choice", "instructions": "x", "criteria": {"a": 1, "b": "B"}},
            "a",
            "criteres_invalides",
        ),
        ({"type": "score", "instructions": "x", "criteria": ["a", "a"]}, 0, "libelles_en_double"),
        ({"type": "score", "instructions": "x", "criteria": ["a", "b"]}, 2, "attendu_hors_niveaux"),
        (
            {"type": "score", "instructions": "x", "criteria": ["a", "b"]},
            -1,
            "attendu_hors_niveaux",
        ),
        (
            {"type": "score", "instructions": "x", "criteria": ["a", "b"]},
            "c",
            "attendu_hors_niveaux",
        ),
        ({"type": "score", "instructions": "x", "criteria": ["a", "b"]}, 0.5, "attendu_inattendu"),
        ({"type": "score", "instructions": "x", "criteria": ["a"]}, 0, "moins_de_2_niveaux"),
        ({"type": "noul", "instructions": {"k": 1}}, True, "consigne_non_texte"),
        ({"type": "noul", "instructions": " "}, True, "consigne_non_texte"),
        ({"type": "autre", "instructions": "x"}, True, "type_inconnu"),
        ("pas une question", True, "question_illisible"),
    ],
)
def test_question_limits_and_errors(question, expected, reason):
    with pytest.raises(db._SkipError) as skip:
        db.convert_question(question, expected, None)
    assert skip.value.reason == reason


def test_score_rank_bounds_map_to_first_and_last_keys():
    levels = [f"N{n}" for n in range(10)]
    first = db.convert_question({"type": "score", "instructions": "x", "criteria": levels}, 0, None)
    last = db.convert_question({"type": "score", "instructions": "x", "criteria": levels}, 9, None)
    assert (first["answer"], last["answer"]) == ("1", "X")
    assert last["levels"][-1]["key"] == "X"


def test_more_than_eight_questions_keeps_the_first_eight():
    questions = ", ".join(f"q{n}: {{ type: 'noul', instructions: 'Q{n} ?' }}" for n in range(10))
    expected = ", ".join(f"q{n}: true" for n in range(10))
    source = (
        "export const BASE: Pair[] = [{ id: 'many', category: 'x', complexity: 'simple', "
        f"length: 'court', expected: {{ {expected} }}, fr: {{ name: 'n', description: 'd', "
        f"state: 'Etat.', questions: {{ {questions} }} }}, en: {{ name: 'n' }} }}]"
    )
    loaded = db.convert_sources({"base": source})
    assert list(loaded.items[0]["questions"]) == [f"q{n}" for n in range(1, 9)]
    assert loaded.skipped == {"garde_sans_cote_en": 1, "question_plus_de_8_questions": 2}


def test_question_without_expected_answer_is_skipped():
    source = (
        "export const BASE: Pair[] = [{ id: 'x', category: 'c', complexity: 'simple', "
        "length: 'court', expected: { a: true }, fr: { name: 'n', description: 'd', state: 'E.', "
        "questions: { a: { type: 'noul', instructions: 'A ?' }, "
        "b: { type: 'noul', instructions: 'B ?' } } }, en: { name: 'n' } }]"
    )
    loaded = db.convert_sources({"base": source})
    assert list(loaded.items[0]["questions"]) == ["q1"]
    assert loaded.skipped == {"garde_sans_cote_en": 1, "question_sans_attendu": 1}


def test_unreadable_cases_are_counted():
    source = "export const BASE: Pair[] = [ ...OTHER, { id: 3, fr: { state: 'x', questions: {} } }, ###, ]"
    loaded = db.convert_sources({"base": source})
    assert loaded.items == []
    assert loaded.skipped == {"cas_illisible": 3}


def test_state_text_is_deterministic_and_normalised():
    assert db.state_text("  café\r\nfin  ") == "café\nfin"
    assert db.state_text({"b": [1, "é"], "a": None}) == (
        '{\n  "a": null,\n  "b": [\n    1,\n    "é"\n  ]\n}'
    )
    assert db.state_text(3) == "3"


# --- Épinglage et téléchargement ---------------------------------------------------------------


def test_pins_are_the_eleven_theme_files_at_the_commit():
    assert db.COMMIT == "6e3d94cc287d70f2076a26e73307ea1bfda02e10"
    assert [pin.name for pin in db.FILES] == [
        "base.ts",
        "language.ts",
        "operations.ts",
        "rules.ts",
        "numbers.ts",
        "documents.ts",
        "time.ts",
        "logic.ts",
        "abstention.ts",
        "robustness.ts",
        "technical.ts",
    ]
    for pin in db.FILES:
        assert pin.url == (
            f"https://raw.githubusercontent.com/TristanShz/decision-bench/{db.COMMIT}"
            f"/src/bench/core/{pin.name}"
        )
        assert re.fullmatch(r"[0-9a-f]{64}", pin.sha256)
    assert len({pin.sha256 for pin in db.FILES}) == 11
    assert db.FILES[0].sha256 == "9f2eb01c4c63447a9b1b30310d07e04ff8da74020e474d870e3ef4d8a3c7a6b8"
    assert commands.FILES["decisionbench-fr"] == db.FILES


@pytest.fixture
def fake_db_pins(monkeypatch):
    blobs = {"base": SAMPLE.encode("utf-8"), "logic": SAMPLE_TWO.encode("utf-8")}
    pins = tuple(
        PinnedUrl(f"https://x.test/{name}.ts", f"{name}.ts", sha256_bytes(blob), "2026-01-02")
        for name, blob in blobs.items()
    )
    monkeypatch.setattr(db, "FILES", pins)
    monkeypatch.setitem(commands.FILES, "decisionbench-fr", pins)
    calls: list[str] = []

    def downloader(remote, target):
        calls.append(remote.url)
        target.write_bytes(blobs[remote.name.removesuffix(".ts")])

    monkeypatch.setattr(commands, "default_downloader", downloader)
    return calls, pins


def test_fetch_pins_and_does_not_download_twice(fake_db_pins):
    calls, pins = fake_db_pins
    assert main(["fetch-decision", "--source", "decisionbench-fr"]) == 0
    assert calls == [pin.url for pin in pins]
    for pin in pins:
        assert pin.local_path(commands.raw_dir("decisionbench-fr")).is_file()
    assert main(["fetch-decision", "--source", "decisionbench-fr"]) == 0
    assert calls == [pin.url for pin in pins]  # second lancement : rien n'est retéléchargé
    log = (paths.data_root() / "decision-sources" / "log-fetch-decision.log").read_text("utf-8")
    assert f"sha256 {pins[0].sha256}" in log and "révision 2026-01-02" in log


def test_loader_reads_the_verified_files_and_lists_their_digests(fake_db_pins):
    _, pins = fake_db_pins
    with pytest.raises(SourceIntegrityError, match="fetch-decision --source decisionbench-fr"):
        db.load({"source": "decisionbench-fr", "count": 4, "seed": 1})
    assert main(["fetch-decision", "--source", "decisionbench-fr"]) == 0
    loaded = ds.LOADERS["decisionbench-fr"]({"source": "decisionbench-fr", "count": 4, "seed": 1})
    assert [item["group"] for item in loaded.items] == [
        "decisionbench-fr/mix-all-types",
        "decisionbench-fr/accepted-list",
        "decisionbench-fr/json-state",
        "decisionbench-fr/short-keep",
    ]
    assert loaded.public_inputs == [
        {"source": "decisionbench-fr", "kind": "raw", "path": pin.name, "sha256": pin.sha256}
        for pin in pins
    ]
    assert loaded.skipped == load_sample().skipped


def test_loader_rejects_a_tampered_file(fake_db_pins):
    _, pins = fake_db_pins
    assert main(["fetch-decision", "--source", "decisionbench-fr"]) == 0
    pins[0].local_path(commands.raw_dir("decisionbench-fr")).write_text("altéré", "utf-8")
    with pytest.raises(SourceIntegrityError):
        db.load({"source": "decisionbench-fr", "count": 1, "seed": 1})


def test_skip_reasons_are_stable_identifiers():
    reasons = Counter(load_sample().skipped)
    assert all(re.fullmatch(r"[a-z0-9_]+", reason) for reason in reasons)


# --- Revue, passe 1 : rien n'est lu à moitié ---------------------------------------------------


@pytest.mark.parametrize(
    "literal",
    ["0x10", "1n", "2 ** 3", "1 2", "'a' 'b'", "'a', b = 2", "{ a: 1 } { b: 2 }"],
)
def test_trailing_tokens_break_the_constant(literal):
    module = tslite.Module(f"const value = {literal}\nconst after = 'fin'\n")
    with pytest.raises(tslite.TsError, match="élément illisible"):
        module.evaluate(module.consts["value"])
    assert module.evaluate(module.consts["after"]) == "fin"


def test_statement_ends_at_semicolon_or_new_line():
    module = tslite.Module("const a = 1; const b = 'x'\nconst c = [2]\n")
    assert [module.evaluate(module.consts[n]) for n in "abc"] == [1, "x", [2]]


@pytest.mark.parametrize(
    "cond, expected",
    [
        ("[]", "vrai"),
        ("{}", "vrai"),
        ("''", "faux"),
        ("0", "faux"),
        ("null", "faux"),
        ("'0'", "vrai"),
    ],
)
def test_ternary_uses_javascript_truthiness(cond, expected):
    source = f"const c = {cond}\nconst value = c ? 'vrai' : 'faux'\n"
    assert evaluate(source, "value") == expected


@pytest.mark.parametrize("literal", ["`${1e21}`", "`${0.00001}`", "[1, 2][true]"])
def test_values_javascript_writes_differently_are_refused(literal):
    module = tslite.Module(f"const value = {literal}\n")
    with pytest.raises(tslite.TsUnsupportedError):
        module.evaluate(module.consts["value"])


@pytest.mark.parametrize(
    "source",
    ["const a = '\\u{zz}'", "const a = '\\u{110000}'", "const a = '\\u{41", "const a = '\\"],
)
def test_malformed_escapes_are_ts_errors(source):
    with pytest.raises(tslite.TsError):
        tslite.Module(source)


def test_deep_nesting_breaks_only_its_case():
    deep = "[" * 5000 + "]" * 5000
    source = (
        f"export const BASE: Pair[] = [{{ id: 'deep', fr: {{ state: {deep}, questions: {{}} }} }},"
        "{ id: 'ok', category: 'x', complexity: 'simple', length: 'court', expected: { q: true },"
        " fr: { name: 'n', description: 'd', state: 'Etat.',"
        " questions: { q: { type: 'noul', instructions: 'Oui ?' } } } }]\n"
    )
    loaded = db.convert_sources({"base": source})
    assert [item["group"] for item in loaded.items] == ["decisionbench-fr/ok"]
    assert loaded.skipped == {"cas_illisible": 1, "garde_sans_cote_en": 1}


def test_unreadable_pinned_file_names_the_theme():
    with pytest.raises(tslite.TsError, match=r"^base\.ts : .*BASE"):
        db.convert_sources({"base": "export const OTHER = []\n"})


def test_score_expected_is_a_zero_based_level_index():
    # Amont : src/bench/suites/validate.ts (« score expects a level index … within 0..n-1 ») ;
    # robustness.ts, rob-review-five-stars : stars: 0 = « 1 étoile », recommends: false.
    question = {"type": "score", "instructions": "Note ?", "criteria": ["1 étoile", "5 étoiles"]}
    assert db.convert_question(question, 0, None)["answer"] == "1"
    assert db.convert_question(question, 1, None)["answer"] == "2"


def test_tagged_template_is_code_and_broken_element_is_unreadable():
    module = tslite.Module("const raw = String.raw`a\\d`\nconst bad = { a: @@@ }\n")
    with pytest.raises(tslite.TsUnsupportedError, match="appel"):
        module.evaluate(module.consts["raw"])
    with pytest.raises(tslite.TsError, match="élément illisible") as caught:
        module.evaluate(module.consts["bad"])
    assert not isinstance(caught.value, tslite.TsUnsupportedError)
