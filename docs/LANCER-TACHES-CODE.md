# Tâches de code du banc harnais : environnement partagé

Dernière mise à jour : 2026-12-21 (story 11.10). Les 12 tâches `code-n1-01` à `code-n3-04` vivent sous `slm_quality_bench/agents/tasks/code/<id>/` (contrat : [`spec/contrat-agents.md`](spec/contrat-agents.md) § 2, fiche : [`spec/fiche-banc-harnais.md`](spec/fiche-banc-harnais.md) § 5 « Code »).

## Créer l'environnement

Un seul environnement Python, hors de tout dépôt, avec les dépendances fixées dans [`requirements-code-env.txt`](../requirements-code-env.txt) (pytest, PyYAML, numpy, scipy, pydantic, cvss, httpx, ruff). Il ne contient aucun paquet des dépôts sources : chaque tâche s'exécute depuis son dossier de travail (`src/` et la racine du dossier sur `PYTHONPATH`).

```powershell
uv venv --python 3.14 C:\tools\harnais\code-env
uv pip install --python C:\tools\harnais\code-env\Scripts\python.exe -r requirements-code-env.txt
```

Interpréteur par défaut : `C:\tools\harnais\code-env\Scripts\python.exe` ; un autre se désigne par `$QUALITY_BENCH_CODE_PYTHON`. Absent, le vérificateur lève une erreur du banc (`CodeEnvironmentError`), jamais un `echec`. Le harnais d'un passage doit trouver ce même interpréteur sous le nom `python` (les consignes N1 disent `python -m pytest …`) : c'est au runner (11.7) de mettre son dossier `Scripts` en tête du `PATH` du passage.

## Vérificateur

Commun aux 12 tâches : `slm_quality_bench/agents/code_verifier.py` (`verify_code_task`). Il copie le dossier de travail dans un dossier temporaire (le dossier de travail n'est jamais modifié), retire les `conftest.py` et fichiers de configuration de pytest ajoutés par le harnais (à toute profondeur), les `sitecustomize.py`, tout fichier ajouté dans une zone protégée (dossier `tests/`, `test_*.py` : un module posé dans `tests/` masquerait celui du projet), et, à la racine et dans `src/`, les modules qui portent le nom d'un module de la bibliothèque standard ou d'un paquet de l'environnement et de ses dépendances (`numpy/`, `yaml.py`, `httpx.py`, `pytest.py`…), remet les tests existants et la configuration de `fixture/` puis les tests cachés de `hidden/`, et joue pytest sur ces seuls tests avec la configuration de la tâche (`-c`), délai de 300 s, proxy piégé. `reussi` si pytest sort à 0 et que son rapport JUnit compte au moins un test, tous passés (un test sauté ou en xfail, ou une sortie sans rapport, donne `echec`) ; sinon `echec` avec les tests en échec. Un paquet de l'environnement introuvable (« No module named » d'un paquet de `requirements-code-env.txt` que `python -I` ne sait pas importer) est une erreur du banc (`CodeEnvironmentError`), jamais un `echec`. `ruff` (règles par défaut, code non protégé seulement) donne un compte indicatif dans `detail`.

Contenu d'une tâche : `task.yaml`, `verify.py`, `fixture/` (dépôt au parent du commit, réduit), `hidden/` (tests du commit ; absent en N1, où le test qui échoue est fourni), `reference/` (fichiers source du commit, solution de référence), `LICENSE` du dépôt source et `PROVENANCE.md` (URL, commit complet, parent, modifications, taille).

## Vérifier les tâches

```powershell
$env:QUALITY_BENCH_CODE_PYTHON = "C:\tools\harnais\code-env\Scripts\python.exe"
.venv\Scripts\python -m pytest tests/test_agents_tasks_code.py -q
```

Pour chaque tâche : fixture intacte → `echec`, fixture + `reference/` → `reussi`, test fourni supprimé (N1) → `echec`. Sans la variable, le test prend l'interpréteur du venv du banc s'il a les dépendances (numpy, scipy, PyYAML, pydantic) et saute les tâches qui en exigent d'autres (`cvss` pour `code-n2-04`, `httpx` pour `code-n3-02`) ; l'extra `dev` les installe (la CI joue les 24 preuves).

Règle des tâches : deux tâches tirées du même dépôt ne partagent aucun fichier source touché (un fichier de `reference/` n'apparaît, ni par son chemin ni par son contenu, dans `fixture/` ou `reference/` d'une autre tâche du même dépôt) ; `tests/test_agents_tasks_code.py` le vérifie.

## Reconstruire les tâches

Les tâches sont construites par [`scripts/build_code_tasks.py`](../scripts/build_code_tasks.py) (consignes : [`scripts/code_task_instructions.py`](../scripts/code_task_instructions.py)), outil de mainteneur hors paquet, jamais lancé par le banc ni par les tests. Il lit les clones locaux des dépôts sources (`librarian-bench`, `pentest-scribe`, `agent-cost-kit`) par `git show`, sans les modifier, et réécrit le dossier de chaque tâche demandée (`fixture/`, `hidden/`, `reference/`, `LICENSE`, `task.yaml`, `verify.py`, `PROVENANCE.md`).

```powershell
.venv\Scripts\python scripts\build_code_tasks.py --sources C:\chemin\des\clones             # les 12
.venv\Scripts\python scripts\build_code_tasks.py --sources C:\chemin\des\clones code-n3-02  # une seule
```

`--sources` : défaut `$QUALITY_BENCH_CODE_SOURCES`, sinon le dossier parent du dépôt ; `--out` : défaut `slm_quality_bench/agents/tasks/code`. Sur les clones du 2026-12-21, la sortie est identique octet pour octet aux tâches versionnées. Une reconstruction change `tasks_hash` : rejouer ensuite `tests/test_agents_tasks_code.py` avec l'environnement partagé.
