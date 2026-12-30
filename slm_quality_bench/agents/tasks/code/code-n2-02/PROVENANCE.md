# Provenance de code-n2-02

- Dépôt : `Aliquanto3/pentest-scribe`, https://github.com/Aliquanto3/pentest-scribe
- Commit : `1a02a6a80395bbe2460a13380d893fa11ff4c897` ; parent : `4eb9592065b3a8c335a024c1c47468ceacd6980f`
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

Fixture : 18001 octets (8 fichiers) ; consigne : 1479 octets ;
estimation ≈ 5566 tokens (octets / 3,5).

Fichiers de `fixture/` : `pyproject.toml`, `src/waveaudit/__init__.py`, `src/waveaudit/domaine/__init__.py`, `src/waveaudit/domaine/modeles.py`, `src/waveaudit/domaine/recherche.py`, `tests/__init__.py`, `tests/unitaires/__init__.py`, `tests/unitaires/test_recherche.py`.
