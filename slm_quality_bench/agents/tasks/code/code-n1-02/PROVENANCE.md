# Provenance de code-n1-02

- Dépôt : `Aliquanto3/pentest-scribe`, https://github.com/Aliquanto3/pentest-scribe
- Commit : `3c14cec354e0198ce074b64e9e510d5d047b6803` ; parent : `b23244ebdcc13427a3d98ee58a962bc865b9df24`
- Licence : Apache-2.0 (`LICENSE` du dépôt, copié à côté de ce fichier, hors `fixture/`)
- Niveau : N1

## Contenu

- `fixture/` : dépôt au parent, réduit aux fichiers utiles ; `pyproject.toml` minimal écrit pour
  la tâche (configuration de pytest seulement) ; `tests/unitaires/test_qualite_texte.py` à la version du commit (test qui échoue, fourni).
- `hidden/` : tests du commit, jamais copiés dans le dossier de travail (aucun : le test du commit est fourni dans `fixture/`).
- `reference/` : solution de référence (fichiers source du commit), hors du dossier de travail ;
  sert à la preuve « référence → reussi » de `tests/test_agents_tasks_code.py`.
- Modifications des fichiers repris : tests/unitaires/test_qualite_texte.py : imports de `CatalogueYaml` et `racine_projet` et test `test_aucun_faux_positif_sur_les_textes_francais_du_catalogue` retirés (ils lisent `donnees/catalogue/`, hors fixture).

## Taille

Fixture : 19357 octets (8 fichiers) ; consigne : 1001 octets ;
estimation ≈ 5817 tokens (octets / 3,5).

Fichiers de `fixture/` : `pyproject.toml`, `src/waveaudit/__init__.py`, `src/waveaudit/domaine/__init__.py`, `src/waveaudit/domaine/modeles.py`, `src/waveaudit/domaine/qualite_texte.py`, `tests/__init__.py`, `tests/unitaires/__init__.py`, `tests/unitaires/test_qualite_texte.py`.
