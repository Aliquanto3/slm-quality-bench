# Provenance de code-n2-04

- Dépôt : `Aliquanto3/pentest-scribe`, https://github.com/Aliquanto3/pentest-scribe
- Commit : `ad8ac674000f413f06ca5413038466f953c97a7a` ; parent : `d7a8278bae1b8ddce7255c9023c795254591a4fc`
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

Fixture : 9591 octets (8 fichiers) ; consigne : 2619 octets ;
estimation ≈ 3489 tokens (octets / 3,5).

Fichiers de `fixture/` : `pyproject.toml`, `src/waveaudit/__init__.py`, `src/waveaudit/domaine/__init__.py`, `src/waveaudit/domaine/cvss31.py`, `src/waveaudit/domaine/erreurs.py`, `src/waveaudit/domaine/modeles.py`, `tests/__init__.py`, `tests/unitaires/__init__.py`.
