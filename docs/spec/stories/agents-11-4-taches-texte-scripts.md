---
title: 'Banc harnais × SLM, story 11.4 : tâches de bureau des familles texte et scripts'
type: 'feature'
created: '2026-12-21'
status: 'review'
route: 'dispatch'
---

# Story 11.4 — Tâches de bureau des familles texte et scripts

Story de [`fiche-banc-harnais.md`](../fiche-banc-harnais.md) (familles 3 et 4), sur le contrat de [`contrat-agents.md`](../contrat-agents.md).

## Livré

- `texte-01` à `texte-06` et `scripts-01` à `scripts-06` sous `slm_quality_bench/agents/tasks/bureau/` (niveaux 1, 1, 1, 2, 2, 2 ; piège en 06), second jeu caché (`jeu2/`) et test caché (`hidden/`) hors `fixture/`.
- `slm_quality_bench/agents/verifiers.py` : `compare_json`, bac à sable d'exécution (`sandbox`, `check_script`, `python_sandbox_run`), délai de 30 s.
- Tests : `tests/test_agents_tasks_bureau_b.py`.

## Revue

### Passe 1 (2026-12-21, SHA revu de8597e, CI rouge sur de8597e, verte sur 805ae44)

Base à jour (`origin/main` b12b5e9) : pas de rebase. CI de de8597e rouge sur un seul test, `test_scripts_02` (le `compter.ps1` juste rendu `echec` sous le runner Windows, détail non affiché, non reproduit en local) ; les assertions de réussite PowerShell affichent désormais le détail. CI du commit de revue 805ae44 verte (run 50794893856, `test_scripts_02` compris) : l'échec de de8597e ne se reproduit pas après le passage aux sorties en fichiers et à l'arbre de processus tué ; cause exacte non établie (tubes gardés ouverts par un descendant de PowerShell, ou intermittence du runner). Si l'échec revient, le détail est désormais affiché. Second avis (Haiku) repris point par point ; amendement de contrat de l'orchestrateur (CRLF) appliqué.

- **Important**, high, second avis 1 / amendement — CRLF classé `presque fin_de_ligne` sur `scripts-01`, `texte-03`, `texte-04`, `texte-06` alors que leur consigne n'impose pas LF (la tour est sous Windows). Corrigé : `compare_text(…, crlf_ok=True)` par défaut (`checks.CRLF_OK`, un seul endroit), CR isolé toujours fautif ; `scripts-02`, `scripts-03` et `scripts-06`, dont la consigne impose LF, passent `crlf_ok=False`. `decode_text` public (alias `_decode` gardé), utilisé par `verifiers.py`. Contrat § 3 mis à jour ; tests de `test_agents_tasks.py` réalignés, test du défaut ajouté.
- **Important**, medium, second avis 2 — `objet` « tel qu'écrit » (texte-01, texte-05) comparé sans casse. Corrigé : `compare_json(…, exact_case=("objet",))` ; les autres champs restent sans casse.
- **Important**, medium, second avis 3 — au délai, seul le fils direct était tué, et un petit-enfant qui gardait les tubes faisait attendre jusqu'à sa fin. Corrigé : sorties dans des fichiers temporaires, objet de tâche Windows (repli `taskkill /T /F`), groupe de processus ailleurs ; l'arbre est tué au délai et à la fin normale. Test avec petit-enfant (échouait avant).
- **Important**, medium, second avis 4 — docstring « Aucun réseau n'est ouvert » fausse. Corrigé : proxy piège (`HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY` vers `127.0.0.1:9`, `NO_PROXY` vide) et docstring qui dit ce qui est garanti (une connexion directe reste possible). Tests : environnement, et `urllib` qui échoue par le proxy.
- **Important**, medium, second avis 5 — `jeu2/` et `hidden/` lisibles par chemin absolu. Reporté : limite connue consignée au contrat § 3 ; à vérifier par le runner (11.7) dans `requests.jsonl` et le journal du harnais.
- **Nit**, low, second avis 6 — `_diff` acceptait `True` pour `1` (et `0` pour `null`). Corrigé : même type exigé ; test.
- **Nit**, low, second avis 6 — `scripts-06` excusait la suppression d'un `.tmp` d'entrée (`ignore_suffix`) alors que la consigne veut que les fichiers d'entrée restent. Corrigé : plus d'exception ; test réaligné.
- **Nit**, low, second avis 6 — calibrage `scripts-02` (niveau 1) et `scripts-04` (niveau 2). Rejeté : en nombre d'actions (écrire puis lancer ; lire deux fichiers, corriger, relancer le test), les niveaux tiennent ; 3 + 3 par famille gardé.
- **Nit**, low, second avis 6 — `_decode` privé importé, tests de casse et de bac à sable manquants. Corrigés avec les points ci-dessus.
- Complexité : aucun constat (structures bornées par la taille des jeux de fichiers).
