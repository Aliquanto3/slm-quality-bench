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

### Passe 2 (2026-12-21, SHA revu a498389, CI rouge après rebase : 10 tests CRLF de 11.3, corrigés par la passe ; CI verte sur c04ff12)

Rebase sur `origin/main` d419b8a (11.2 relais, 11.3 fichiers et tableurs) : 4 commits gardés sur 4. Conflits résolus : `.gitignore` (une seule règle d'exception, celle de 11.3 pour `fixture/**`, étendue à `jeu2/**` et `hidden/**` ; la règle `**/*.log` de 11.4 retirée ; `git check-ignore` vérifié sur les 8 `.log` des deux stories) et `tests/test_agents_tasks.py` (même retouche `kind="code"`, version de main gardée). Relu `git diff de8597e 1ed9947` ; sondes exécutées hors pytest (interpréteur neuf, venv Windows) ; `test_scripts_02` joué 5 fois de suite, 5 succès.

- **Important**, medium, réalignement de l'amendement — `tests/test_agents_tasks_bureau_a.py` (11.3) attendait `presque fin_de_ligne` sur une sortie CRLF des 9 tâches à sortie texte et de `a_commander.txt` (10 échecs après rebase). Aucune consigne de `fichiers-*` ni `tableurs-*` n'impose LF, et tous leurs `verify.py` passent par `compare_text` (les autres comparent des fichiers déplacés octet pour octet) : un seul comportement dans le banc. Corrigé : CRLF `reussi`, et tests du CR isolé, qui reste `presque fin_de_ligne`. Aucun `verify.py` changé : empreintes inchangées. Le critère de la spec 11.3 (« CRLF : `presque` ») est caduc par l'amendement.
- **Important**, high, relecture passe 1 — l'objet de tâche Windows ne contenait pas l'arbre hors pytest : le script était affecté à l'objet après son lancement, et l'import de `ctypes` dans `_windows_job` (première fois) laissait au lanceur du venv le temps de lancer l'interpréteur hors de l'objet. Mesuré hors pytest : petit-enfant vivant après le délai à chaque essai, et dossier du bac à sable impossible à supprimer (`PermissionError` WinError 32 levée par `sandbox()`, donc une erreur du banc au lieu d'un verdict). Sous pytest, `ctypes` déjà importé fermait la fenêtre : le test de la passe 1 passait. Corrigé : processus lancé suspendu (`CREATE_SUSPENDED`), affecté à l'objet puis repris (`NtResumeProcess`, dans tous les cas) ; attente de la fin effective des processus de l'objet (`ActiveProcesses` à 0, 5 s au plus) ; suppression du bac à sable retentée 10 s puis abandonnée sans lever (un dossier laissé dans `%TEMP%` plutôt qu'une erreur). Test dans un interpréteur neuf (échouait avant, sur le `PermissionError`). Sonde de 30 bacs à sable avec 4 petits-enfants qui tiennent un fichier : 0 erreur, nettoyage 0,1 s au plus.
- **Nit**, low, relecture — `NtResumeProcess` est une fonction non documentée de `ntdll` (stable depuis XP, employée par les outils Sysinternals). Gardé : `subprocess` ferme le descripteur du fil principal, seule autre voie de reprise.
- **Nit**, low, relecture — l'objet de tâche n'a pas `KILL_ON_JOB_CLOSE` : si le vérificateur meurt pendant le script, l'arbre survit. Reporté : sans effet tant que le vérificateur ne meurt pas ; à reprendre avec le runner (11.7).
- **Nit**, low, relecture — repli `taskkill /T` (objet de tâche refusé) sans effet sur les descendants après la fin normale du fils. Rejeté : repli seulement, l'affectation n'échoue pas sous Windows 8 et plus (objets imbriqués).
- Relu sans constat : sorties en fichiers temporaires (supprimées à la fermeture, descendants tués avant), délai (`wait(timeout)` puis arbre tué), proxy piège, `exact_case` (dernier segment du chemin, y compris sous `list_key`), `CRLF_OK` en un seul endroit, `decode_text`.
- Complexité : aucun constat.

### Passe 3 (2026-12-21, SHA revu c04ff12, CI verte)

Base à jour (`origin/main` d419b8a) : pas de rebase. Relu `git diff a498389 c04ff12` (bac à sable Windows). Sondes hors pytest, interpréteur neuf, sur ce poste Windows.

- **Important**, medium, relecture — fuite d'un processus suspendu : une exception dans `_windows_job` avant la reprise (chargement de `ntdll`, signatures `ctypes`) sortait de `Sandbox.run` sans `_kill_tree`, le script restait suspendu à vie et tenait le bac à sable (10 s de suppression retentée). Mesuré en rendant `ntdll` introuvable : processus vivant après l'exception. Corrigé : `_windows_job` appelé dans le `try` dont le `finally` tue l'arbre ; dans `_windows_job`, une exception ferme l'objet de tâche (qui tue l'arbre déjà affecté) et remonte ; un échec de `NtResumeProcess` (statut non nul, auparavant ignoré : le script aurait fini en faux délai dépassé) lève une erreur du banc. Test : `test_sandbox_mise_en_place_echouee_tue_le_script`.
- Ajout demandé (Nit de la passe 2, reporté) — `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` posé sur l'objet avant l'affectation : le vérificateur tué brutalement, le système ferme l'objet et tue l'arbre. Test `test_sandbox_arbre_tue_si_le_verificateur_meurt` (`os._exit` pendant le script) : échoue sans la limite (marque du petit-enfant écrite), passe avec. Si la limite ne peut être posée, l'objet sert quand même.
- **Nit**, low, relecture — objet de tâche impossible à créer ou à affecter : repli silencieux sur `taskkill /T` (plus faible pour les descendants d'un fils déjà fini), sans message. Gardé : ne se produit pas sous Windows 8 et plus ; `taskkill` sans délai propre dans ce repli, noté.
- Vérifié sans constat : script lancé suspendu sans effet avant la reprise (marque absente 2 s après le lancement suspendu, présente après la reprise), donc pas de fin avant l'affectation ; descripteurs de l'objet fermés dans `_kill_tree` et sur exception, celui du processus par `Popen` ; hors Windows, `creationflags=0` et `_windows_job` rend `None` : comportement inchangé ; délai d'un vérificateur borné par délai du script + 5 s (`_wait_job_empty`) + 10 s (`CLEANUP_RETRY_S`).
- Tests : petits-enfants (deux tests), `test_sandbox_arbre_tue_si_le_verificateur_meurt` et `test_scripts_02` joués 5 fois de suite, 5 succès ; `tests/test_agents*.py` et `test_package` : 531 réussis ; ruff, black, isort propres.
- Complexité : aucun constat.

## Correctif de CI (run 50805999979, `test_scripts_02` : « premier jeu : délai de 30 s dépassé »)

Hypothèse du cache d'analyse des modules (`PSModuleAnalysisCachePath`) **non confirmée** sur ce poste, mesures de 4 lancements chacune de `compter.ps1` (commande réelle, `-NoProfile -NonInteractive`) : environnement du bac à sable 0,24 s ; environnement complet 0,24 à 0,27 s ; `-NonInteractive` sans effet (déjà posé) ; `PSModuleAnalysisCachePath` vers un dossier du bac à sable 0,37 s (plus lent, et une écriture hors du dossier de travail) ; `PSModulePath` réduit aux modules système 0,24 s. Le bac à sable n'écrit rien (pas de `LOCALAPPDATA`). Le délai n'est donc pas reproductible ici : la cause sur le runner (lancement à froid, antivirus, centaines de modules du runner dans `PSModulePath`) n'a pas pu être mesurée.

Correctif : (1) `PSModulePath` du bac à sable limité aux modules système de Windows PowerShell (n'a pas besoin des modules du poste ; retire l'analyse de ceux du runner) ; (2) `POWERSHELL_TIMEOUT_S = 60` (borne demandée) pour les seuls scripts PowerShell, `SCRIPT_TIMEOUT_S` restant à 30 s ; (3) le détail d'un délai dépassé donne le délai et la durée mesurée (`délai de 60 s dépassé (mesuré 60.1 s)`), pour que le prochain échec de CI dise la durée réelle. Tests : démarrage de PowerShell sous l'environnement du bac à sable sous 10 s (mesuré 0,2 s ; saute hors Windows) et détail du délai ; `test_scripts_02` et `scripts-05` joués 5 fois de suite, 5 succès.

## Correctif de CI, suite

CI de 5ad5f97 : `test_scripts_02` passe avec le délai PowerShell de 60 s, mais le démarrage de PowerShell sous le bac à sable est mesuré à 19,3 s sur le runner de CI, contre 0,24 s sur la tour. Le test de démarrage rapide saute en CI (`CI=true`) et reste joué sur le poste du banc.
