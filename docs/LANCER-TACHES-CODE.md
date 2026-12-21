# Tâches de code du banc harnais : environnement partagé

Dernière mise à jour : 2026-12-21 (story 11.10). Les 12 tâches `code-n1-01` à `code-n3-04` vivent sous `slm_quality_bench/agents/tasks/code/<id>/` (contrat : [`spec/contrat-agents.md`](spec/contrat-agents.md) § 2, fiche : [`spec/fiche-banc-harnais.md`](spec/fiche-banc-harnais.md) § 5 « Code »).

## Créer l'environnement

Un seul environnement Python, hors de tout dépôt, avec les dépendances fixées dans [`requirements-code-env.txt`](../requirements-code-env.txt) (pytest, PyYAML, numpy, scipy, pydantic, cvss, ruff). Il ne contient aucun paquet des dépôts sources : chaque tâche s'exécute depuis son dossier de travail (`src/` et la racine du dossier sur `PYTHONPATH`).

```powershell
uv venv --python 3.14 C:\tools\harnais\code-env
uv pip install --python C:\tools\harnais\code-env\Scripts\python.exe -r requirements-code-env.txt
```

Interpréteur par défaut : `C:\tools\harnais\code-env\Scripts\python.exe` ; un autre se désigne par `$QUALITY_BENCH_CODE_PYTHON`. Absent, le vérificateur lève une erreur du banc (`CodeEnvironmentError`), jamais un `echec`. Le harnais d'un passage doit trouver ce même interpréteur sous le nom `python` (les consignes N1 disent `python -m pytest …`) : c'est au runner (11.7) de mettre son dossier `Scripts` en tête du `PATH` du passage.

## Vérificateur

Commun aux 12 tâches : `slm_quality_bench/agents/code_verifier.py` (`verify_code_task`). Il copie le dossier de travail dans un dossier temporaire (le dossier de travail n'est jamais modifié), retire les `conftest.py`, fichiers de configuration de pytest, `sitecustomize.py` et faux modules `pytest` ajoutés par le harnais, remet les tests existants et la configuration de `fixture/` puis les tests cachés de `hidden/`, et joue pytest sur ces seuls tests, délai de 300 s, proxy piégé. `reussi` si tous passent ; sinon `echec` avec les tests en échec. `ruff` (règles par défaut, code non protégé seulement) donne un compte indicatif dans `detail`.

Contenu d'une tâche : `task.yaml`, `verify.py`, `fixture/` (dépôt au parent du commit, réduit), `hidden/` (tests du commit ; absent en N1, où le test qui échoue est fourni), `reference/` (fichiers source du commit, solution de référence), `LICENSE` du dépôt source et `PROVENANCE.md` (URL, commit complet, parent, modifications, taille).

## Vérifier les tâches

```powershell
$env:QUALITY_BENCH_CODE_PYTHON = "C:\tools\harnais\code-env\Scripts\python.exe"
.venv\Scripts\python -m pytest tests/test_agents_tasks_code.py -q
```

Pour chaque tâche : fixture intacte → `echec`, fixture + `reference/` → `reussi`, test fourni supprimé (N1) → `echec`. Sans la variable, le test prend l'interpréteur du venv du banc s'il a les dépendances (numpy, scipy, PyYAML, pydantic) et saute les tâches qui en exigent d'autres (`cvss` pour `code-n2-04`).
