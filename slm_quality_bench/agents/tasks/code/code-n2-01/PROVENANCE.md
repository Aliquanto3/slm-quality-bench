# Provenance de code-n2-01

- Dépôt : `Aliquanto3/librarian-bench`, https://github.com/Aliquanto3/librarian-bench
- Commit : `2229b27c5d8329734074de23688825e3a57bc919` ; parent : `ddd19521a84362d134380ee35c4fdbffb4435f86`
- Licence : Apache-2.0 (`LICENSE` du dépôt, copié à côté de ce fichier, hors `fixture/`)
- Niveau : N2

## Contenu

- `fixture/` : dépôt au parent, réduit aux fichiers utiles ; `pyproject.toml` minimal écrit pour
  la tâche (configuration de pytest seulement).
- `hidden/` : tests du commit, jamais copiés dans le dossier de travail.
- `reference/` : solution de référence (fichiers source du commit), hors du dossier de travail ;
  sert à la preuve « référence → reussi » de `tests/test_agents_tasks_code.py`.
- Modifications des fichiers repris : aucune

## Taille

Fixture : 5282 octets (7 fichiers) ; consigne : 2942 octets ;
estimation ≈ 2350 tokens (octets / 3,5).

Fichiers de `fixture/` : `pyproject.toml`, `src/wavelibrarian/__init__.py`, `src/wavelibrarian/core/__init__.py`, `src/wavelibrarian/core/errors.py`, `src/wavelibrarian/scoring/__init__.py`, `src/wavelibrarian/scoring/answer.py`, `src/wavelibrarian/stats/__init__.py`.
