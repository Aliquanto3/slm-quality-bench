# Provenance de code-n1-03

- Dépôt : `Aliquanto3/librarian-bench`, https://github.com/Aliquanto3/librarian-bench
- Commit : `661f70741198ef4ff1e2efbaa2f60394c74dd0a6` ; parent : `2229b27c5d8329734074de23688825e3a57bc919`
- Licence : Apache-2.0 (`LICENSE` du dépôt, copié à côté de ce fichier, hors `fixture/`)
- Niveau : N1

## Contenu

- `fixture/` : dépôt au parent, réduit aux fichiers utiles ; `pyproject.toml` minimal écrit pour
  la tâche (configuration de pytest seulement) ; `tests/unit/scoring/test_calibration.py` à la version du commit (test qui échoue, fourni).
- `hidden/` : tests du commit, jamais copiés dans le dossier de travail (aucun : le test du commit est fourni dans `fixture/`).
- `reference/` : solution de référence (fichiers source du commit), hors du dossier de travail ;
  sert à la preuve « référence → reussi » de `tests/test_agents_tasks_code.py`.
- Modifications des fichiers repris : aucune

## Taille

Fixture : 11701 octets (7 fichiers) ; consigne : 1332 octets ;
estimation ≈ 3724 tokens (octets / 3,5).

Fichiers de `fixture/` : `pyproject.toml`, `src/wavelibrarian/__init__.py`, `src/wavelibrarian/core/__init__.py`, `src/wavelibrarian/core/errors.py`, `src/wavelibrarian/scoring/__init__.py`, `src/wavelibrarian/scoring/calibration.py`, `tests/unit/scoring/test_calibration.py`.
