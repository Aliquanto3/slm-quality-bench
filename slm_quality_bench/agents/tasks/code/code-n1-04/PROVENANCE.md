# Provenance de code-n1-04

- Dépôt : `Aliquanto3/agent-cost-kit`, https://github.com/Aliquanto3/agent-cost-kit
- Commit : `6051062c5a3f570648dc4fe0bbb8b7b6ead782e2` ; parent : `952daaa9a18f6571afd4e9f1256542ccf232a27c`
- Licence : MIT (`LICENSE` du dépôt, copié à côté de ce fichier, hors `fixture/`)
- Niveau : N1

## Contenu

- `fixture/` : dépôt au parent, réduit aux fichiers utiles ; `pyproject.toml` minimal écrit pour
  la tâche (configuration de pytest seulement) ; `tests/test_vibe_hooks.py` à la version du commit (test qui échoue, fourni).
- `hidden/` : tests du commit, jamais copiés dans le dossier de travail (aucun : le test du commit est fourni dans `fixture/`).
- `reference/` : solution de référence (fichiers source du commit), hors du dossier de travail ;
  sert à la preuve « référence → reussi » de `tests/test_agents_tasks_code.py`.
- Modifications des fichiers repris : aucune

## Taille

Fixture : 16220 octets (4 fichiers) ; consigne : 1042 octets ;
estimation ≈ 4932 tokens (octets / 3,5).

Fichiers de `fixture/` : `pyproject.toml`, `tests/test_vibe_hooks.py`, `vibe/ai.mistral.vibe/hooks.toml`, `vibe/hooks/controle_rapide.py`.
