# Provenance de code-n1-01

- Dépôt : `Aliquanto3/librarian-bench`, https://github.com/Aliquanto3/librarian-bench
- Commit : `7b56ebc2da6502263b7da8e06c6dc878db7384e4` ; parent : `d57f60c4fb9695a57215e16c16240a1440c34297`
- Licence : Apache-2.0 (`LICENSE` du dépôt, copié à côté de ce fichier, hors `fixture/`)
- Niveau : N1

## Contenu

- `fixture/` : dépôt au parent, réduit aux fichiers utiles ; `pyproject.toml` minimal écrit pour
  la tâche (configuration de pytest seulement) ; `tests/unit/scoring/test_answer.py` à la version du commit (test qui échoue, fourni).
- `hidden/` : tests du commit, jamais copiés dans le dossier de travail (aucun : le test du commit est fourni dans `fixture/`).
- `reference/` : solution de référence (fichiers source du commit), hors du dossier de travail ;
  sert à la preuve « référence → reussi » de `tests/test_agents_tasks_code.py`.
- Modifications des fichiers repris : aucune

## Taille

Fixture : 4369 octets (5 fichiers) ; consigne : 1236 octets ;
estimation ≈ 1601 tokens (octets / 3,5).

Fichiers de `fixture/` : `pyproject.toml`, `src/wavelibrarian/__init__.py`, `src/wavelibrarian/scoring/__init__.py`, `src/wavelibrarian/scoring/answer.py`, `tests/unit/scoring/test_answer.py`.
