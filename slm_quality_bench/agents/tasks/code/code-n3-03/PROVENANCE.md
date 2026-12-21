# Provenance de code-n3-03

- Dépôt : `Aliquanto3/pentest-scribe`, https://github.com/Aliquanto3/pentest-scribe
- Commit : `e172280bf98d5f306f1a8ba3b8255ee3f6af47da` ; parent : `b51f412354f0c8b0b7ade656fe0a3a7be4fb30fd`
- Licence : Apache-2.0 (`LICENSE` du dépôt, copié à côté de ce fichier, hors `fixture/`)
- Niveau : N3

## Contenu

- `fixture/` : dépôt au parent, réduit aux fichiers utiles ; `pyproject.toml` minimal écrit pour
  la tâche (configuration de pytest seulement).
- `hidden/` : tests du commit, jamais copiés dans le dossier de travail.
- `reference/` : solution de référence (fichiers source du commit), hors du dossier de travail ;
  sert à la preuve « référence → reussi » de `tests/test_agents_tasks_code.py`.
- Modifications des fichiers repris : aucune

## Taille

Fixture : 18305 octets (8 fichiers) ; consigne : 3743 octets ;
estimation ≈ 6299 tokens (octets / 3,5).

Fichiers de `fixture/` : `pyproject.toml`, `src/waveaudit/__init__.py`, `src/waveaudit/domaine/__init__.py`, `src/waveaudit/domaine/incident.py`, `src/waveaudit/domaine/modeles.py`, `tests/__init__.py`, `tests/incident_outils.py`, `tests/unitaires/__init__.py`.
