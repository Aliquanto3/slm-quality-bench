"""Consignes des 12 tâches de code (11.10), style dev-story, sans révéler les tests cachés."""

_FIN_N1 = (
    "Ne modifie aucun test ni pyproject.toml : les tests fournis sont rejoués tels quels par le "
    "vérificateur. Tous les tests du dossier doivent passer."
)
_FIN = (
    "Ne modifie pas les tests existants ni pyproject.toml : le vérificateur les rejoue tels "
    "quels, avec des tests cachés qui vérifient les critères ci-dessus. Tu peux ajouter tes "
    "propres tests. Lance `python -m pytest -q` avant de rendre la main."
)

INSTRUCTIONS = {
    "code-n1-01": f"""
Correctif localisé dans un banc de recherche documentaire (paquet `wavelibrarian`, sources sous
`src/`). Le test `tests/unit/scoring/test_answer.py` échoue : lance
`python -m pytest tests/unit/scoring/test_answer.py -q` pour voir les cas en échec.

Objectif : corriger `exact_match` de `src/wavelibrarian/scoring/answer.py` (et ses fonctions de
découpage en jetons) pour que la correspondance exacte normalisée respecte ces règles :
- le signe moins (`-`, `−`) tient au nombre qui le suit : « -3 » ne vaut pas « 3 », ni
  l'inverse ;
- un mot alphanumérique reste un seul jeton : « A1412 » ne vaut pas « 1412 », « 5e » ne vaut
  pas « 5 » ;
- une plage ou une date à tirets (« 1412-1413 », tiret `–` compris) est un seul jeton ;
- milliers : espace (fine, insécable, apostrophe) dès un groupe ; point ou virgule à partir de
  deux groupes du même séparateur (« 1.412.000 », « 1,412,000 ») ; sinon la virgule est
  décimale (« 1 412,5 » = « 1412,5 ») ;
- la ligature « œ » vaut « oe » (et « æ » vaut « ae »).

Un seul fichier à modifier. {_FIN_N1}
""",
    "code-n1-02": f"""
Correctif localisé dans un assistant d'audit (paquet `waveaudit`, sources sous `src/`). Le test
`test_non_latin_cite_avec_ponctuation_collee` de `tests/unitaires/test_qualite_texte.py` échoue :
lance `python -m pytest tests/unitaires/test_qualite_texte.py -q`.

Cause : `_ecriture_non_latine` de `src/waveaudit/domaine/qualite_texte.py` compare à la source
(note ou preuves) des mots découpés aux espaces. Une citation non latine suivie d'une ponctuation
collée (« Жертва, » alors que la source contient « Жертва. ») est prise pour une écriture non
latine produite par le modèle.

Objectif : comparer par lettre. Une lettre non latine présente dans la source (telle quelle ou
après `casefold`) est une citation ; toute autre lettre non latine du texte reste signalée
(« écriture non latine »). Un seul fichier à modifier. {_FIN_N1}
""",
    "code-n1-03": f"""
Correctif localisé dans un kit d'outils de mesure des coûts d'agents de code (script autonome,
bibliothèque standard). Le test `test_periode_flottant_entier_compte_comme_entier` de
`tests/test_retention.py` échoue : lance `python -m pytest tests/test_retention.py -q`.

Cause : `periode` de `scripts/retention.py` n'accepte comme `cleanupPeriodDays` qu'un entier
Python ; or JSON ne distingue pas `365` de `365.0`, et Claude Code accepte les deux.

Objectif : `365.0` (flottant de valeur entière) compte comme `365` et rend `(365, "reglage")` ;
un flottant non entier (`12.5`), un booléen, une chaîne, une valeur inférieure à 1 ou de tout
autre type reste `(30, "invalide")`. Isole la règle dans une fonction publique
`jours_valides(valeur) -> int | None` (le nombre de jours, ou `None` si la valeur n'est pas
admise), réutilisable par d'autres scripts, et mets la docstring du module à jour. Un seul
fichier à modifier. {_FIN_N1}
""",
    "code-n1-04": f"""
Correctif localisé dans un kit d'outils pour agents de code (script autonome, bibliothèque
standard). Le test `test_stdin_corrompu_lu_avec_remplacement_renvoi_sans_traceback_ni_echec` de
`tests/test_vibe_hooks.py` échoue : lance `python -m pytest tests/test_vibe_hooks.py -q`.

Cause : le résolveur `vibe/hooks/controle_rapide.py`, lancé comme script, reconfigure l'entrée
standard en UTF-8 strict. Sous une console cp1252, un événement dont les octets ne sont pas de
l'UTF-8 valide lève `UnicodeDecodeError` (trace, code de retour non nul).

Objectif : l'entrée standard du script est lue en UTF-8 avec remplacement des octets invalides ;
un événement illisible est traité comme un JSON invalide (décision « signaler » déjà prévue par
`main`) et le code de retour reste 0, sans trace. Garde l'aide `_utf8` utilisable sans le
nouveau paramètre. Un seul fichier à modifier. {_FIN_N1}
""",
    "code-n2-01": f"""
Story 5.1 : annotations humaines et kappa de Cohen, dans un banc de recherche documentaire
(paquet `wavelibrarian`, sources sous `src/`, tests sous `tests/unit/`).

Fichiers à créer : `src/wavelibrarian/stats/kappa.py` et
`src/wavelibrarian/scoring/calibration.py` (au plus 3 fichiers de code, tests en plus).

Format d'un fichier d'annotateur (YAML, un par annotateur) :
```
annotator: anael
annotations:
  - answer_id: "<run>/<config>/<condition>/<tier>/<phase>/<question>"
    criterion: correctness      # correctness | completeness | faithfulness
    verdict: yes                # yes | no
    note: ""
```

Contrat :
- `stats/kappa.py` : `cohen_kappa(a, b) -> float | None`, kappa de Cohen de deux vecteurs
  booléens (table 2x2), fonction pure sans import du projet. `None` si les vecteurs sont vides
  ou si l'accord attendu vaut 1 ; longueurs différentes : `ValueError` dont le message contient
  « longueurs ».
- `scoring/calibration.py` : `CRITERES`, `Annotations` (dataclass gelée, champ `verdicts:
  dict[(annotateur, answer_id, criterion), bool]`, propriété `annotateurs` triée),
  `charger_fichier(chemin, deja=None)`, `charger_dossier(dossier) -> Annotations` (tous les
  `*.yaml` du dossier, triés par nom), `answer_ids_de_answers_jsonl(chemin) -> set[str]` (une
  ligne JSON par Réponse, clé `answer_id`, lignes vides ignorées), `rapprocher(annotations,
  answer_ids) -> Rapprochement(annotations, ignorees)`.
- Erreurs : `ConfigError(path, message)` de `wavelibrarian.core.errors`, `path` en notation
  pointée : `annotations[3].criterion`, `annotations[3].verdict`, `annotations[3].answer_id`,
  `annotations[3]` pour un doublon.

Critères d'acceptation :
- Given deux annotateurs, When `charger_dossier`, Then les verdicts sont indexés par
  (annotateur, `answer_id`, critère) en booléens et `annotateurs` les liste triés.
- Given un critère hors liste, un verdict hors `yes`/`no`, un doublon (même annotateur,
  `answer_id` et critère, même entre deux fichiers) ou un `answer_id` absent, Then `ConfigError`
  au chemin de la ligne fautive. `yes`/`no` nus (lus en booléens par PyYAML) sont acceptés ; un
  autre type (`1`) est refusé.
- Given un dossier vide ou absent, Then `ConfigError` ; Given une ligne illisible dans
  `answers.jsonl`, Then `ConfigError`.
- Given des annotations dont certains `answer_id` complets ne sont pas dans l'Exécution (autre
  phase ou autre tier de la même Question), When `rapprocher`, Then elles sont écartées et
  listées dans `ignorees`, une fois par identifiant, dans l'ordre d'apparition.
- Given la table 20/5/10/15, Then kappa = 0,4 ; vecteurs identiques : 1 ; désaccord total sur
  deux classes : -1.

{_FIN}
""",
    "code-n2-02": f"""
Story Q4 : index BM25 bilingue, dans un assistant d'audit (paquet `waveaudit`, sources sous
`src/`, tests sous `tests/unitaires/`).

Contexte : `src/waveaudit/domaine/recherche.py` classe les constats types du catalogue par BM25
contre le texte d'une note. Un constat type (`ConstatType`, `domaine/modeles.py`) peut porter un
bloc anglais facultatif `en` (`TextesConstat` : `titre`, `description`, `impact`,
`recommandation`), qui vaut `None` dans les fixtures de test.

Objectif : le document indexé d'un constat devient bilingue (contrats §7 v2), dans cet ordre :
titre français ×3, `en.titre` ×3 (si `en` est présent), mots-clés joints ×3, description
française ×1, `en.description` ×1 (si `en` est présent). Rien d'autre ne change : même
tokenisation, mêmes paramètres k1 et b, et N (nombre de documents) reste le nombre de constats,
sans doublon par langue.

Critères d'acceptation :
- Given un constat dont un mot de la requête n'apparaît que dans `en.titre`, When `classer`,
  Then ce constat a un score positif et passe devant un constat sans ce mot ; le nombre de
  candidats est inchangé.
- Given des constats sans bloc `en`, Then les scores sont identiques à ceux d'avant.

Un seul fichier à modifier. {_FIN}
""",
    "code-n2-03": f"""
Story « file de PR » (revue) dans un kit d'outils pour agents de code : `scripts/file_prs.py`
fusionne des PR GitHub dans l'ordre via la CLI `gh` (bibliothèque standard ; `gh` est injecté,
les tests passent un faux `gh`). Documentation : `docs/file-prs.md`, à mettre à jour.

Objectif : traiter les PR déjà fusionnées ou fermées, distinguer les erreurs de `gh` de
l'absence de contrôles, et sortir en UTF-8.

Critères d'acceptation :
- Given une PR, When elle est traitée, Then l'état est lu d'abord, par un seul appel
  `gh pr view <n> --json state,mergeCommit` (avec `--repo <dépôt>` en fin d'appel si un dépôt
  est donné, comme pour tout appel).
- Given l'état `MERGED`, Then statut `deja_fusionnee`, commit = 7 premiers caractères de
  `mergeCommit.oid`, ligne `#<n> déjà fusionnée <sha7>`, aucun autre appel ; elle compte comme
  fusionnée dans le résumé et le code de retour.
- Given l'état `CLOSED`, Then PR sautée, détail « fermée sans fusion », aucun autre appel.
- Given `gh pr checks` qui ne rend pas de JSON : si sa sortie contient « no checks reported »
  (casse ignorée), Then « aucun contrôle » comme avant ; sinon c'est une erreur de `gh` (quota,
  réseau) : la lecture est retentée après `intervalle`, et après `ERREURS_GH_MAX = 3` lectures
  en erreur consécutives (ou le délai maximal atteint), Then PR sautée avec le détail
  `contrôles illisibles : <message>` (message de `gh` sur 200 caractères au plus).
- Given `--a-sec` et une PR prête, Then statut `prete`, ligne `#<n> prête à fusionner (à sec)`,
  et code de retour 0 si toutes les PR sont prêtes (ou déjà fusionnées).
- Given une sortie redirigée sous Windows, Then `sys.stdout` est reconfiguré en UTF-8 avec
  remplacement quand le script est lancé.

{_FIN}
""",
    "code-n2-04": f"""
Story 3 : score CVSS 3.1 et garde-fous de la fiche (CAP-5), dans un assistant d'audit (paquet
`waveaudit`, sources sous `src/`, tests sous `tests/unitaires/`). La bibliothèque `cvss`
(PyPI, version 3.6) est installée.

Fichiers : compléter `src/waveaudit/domaine/cvss31.py`, créer
`src/waveaudit/domaine/garde_fous.py` (modèles dans `domaine/modeles.py`, à ne pas modifier).

Contrat :
- `cvss31.evaluer(vecteur: str) -> Cvss` : score de base et sévérité d'un vecteur CVSS 3.1
  (`cvss31` reste le seul module qui importe `cvss`). Sévérité en français : `aucune`,
  `faible`, `moyenne`, `elevee`, `critique`. Vecteur malformé ou incomplet : `EntreeInvalide`.
- `garde_fous.appliquer(sortie_brute: dict, constat: ConstatType, note: Note, candidats:
  list[Candidat], longueur_max: int, *, motifs_initiaux=()) -> Fiche`, appliqué à la sortie du
  moteur (rubriques `titre`, `description`, `impact`, `recommandation`, champ `cvss` = dict des
  8 métriques de base), dans cet ordre :
  1. dans chaque rubrique, les références qui ne sont pas celles du constat type sont retirées
     (identifiants CWE, CVE, CAPEC, WSTG, OWASP `A01:2021`, ANSSI, CERTFR, comparés sans
     casse ; URL `http(s)` comparées après retrait de la ponctuation finale), puis parenthèses
     ou crochets vides et espaces multiples nettoyés ; un motif `reference_retiree` par jeton
     retiré (`detail` = jeton) ;
  2. métriques CVSS valides : score calculé par `evaluer` ; invalides ou absentes : vecteur par
     défaut du constat type et motif `vecteur_invalide` (`detail` = ce vecteur) ;
  3. rubrique de moins de 20 caractères : remplacée par le texte du constat type, motif
     `rubrique_completee` (`detail` = nom de la rubrique) ; plus longue que `longueur_max` :
     tronquée ;
  4. références de la fiche = celles du constat type ; `statut = a_revoir` si et seulement si
     la liste des motifs (motifs initiaux compris, en tête) n'est pas vide, sinon `ok` ;
     traçabilité : fichier de la note, id du constat, candidats, `constat_attendu` de la note.

Critères d'acceptation :
- Given `CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H`, Then 9,8 et `critique`.
- Given une sortie nominale, Then fiche `ok` sans motif ; Given une référence inventée, une
  rubrique vide ou trop longue, un vecteur invalide, Then les corrections et motifs ci-dessus.

{_FIN}
""",
    "code-n3-01": f"""
Story 4.10 : statistiques (bootstrap percentile et apparié, McNemar exact, front de Pareto),
dans un banc de recherche documentaire (paquet `wavelibrarian`, sources sous `src/`). numpy et
scipy sont installés.

Fichiers à créer sous `src/wavelibrarian/stats/` : `appariement.py`, `bootstrap.py`,
`mcnemar.py`, `pareto.py`. Fonctions pures, sans import du projet hors `stats/`.

Contrat :
- `appariement.questions_communes(a, b) -> list[str]` : clés communes à deux dicts, triées.
- `bootstrap.bootstrap_ci(values, *, seed, n_resamples=2000, confidence=0.95) -> Intervalle |
  None` (`Intervalle(mean, low, high, n)`, dataclass gelée) ; `None` si `values` est vide ;
  `n_resamples < 1` ou niveau hors ]0, 1[ : `ValueError`. Graine entière,
  `numpy.random.default_rng(seed)`, un seul tirage `rng.integers(0, n, (B, n))` comme
  `scipy.stats.bootstrap`, percentiles `np.percentile` à alpha/2 et 1-alpha/2 : l'intervalle
  doit égaler celui de `scipy.stats.bootstrap(..., method="percentile", rng=default_rng(seed))`
  à 1e-9.
- `bootstrap.paired_bootstrap(a, b, *, seed, n_resamples=2000, confidence=0.95) ->
  DifferenceAppariee | None` (`diff, low, high, p_value, n_common`) : bootstrap des différences
  a - b ; longueurs différentes : `ValueError` ; vides : `None`. p-valeur bilatérale = 2 ×
  min(part des moyennes rééchantillonnées <= 0, part >= 0), corrigée (k + 1)/(B + 1), plafonnée
  à 1.
- `bootstrap.compare_continu(a, b, *, seed, ...)` : `paired_bootstrap` sur les Questions
  communes de deux dicts ; `None` sans Question commune.
- `mcnemar.mcnemar_exact(b, c) -> float` : `binomtest(min(b, c), b + c, 0.5)` ; b = c = 0 donne
  1 ; compte négatif : `ValueError`. `mcnemar.compare(a, b) -> ResultatMcNemar(b, c, p_value,
  n_common)` sur les Questions communes de deux dicts de booléens (b : vrai dans a et faux dans
  b ; c : l'inverse).
- `pareto.Point(config_id, qualite, cout)` (dataclass gelée), `domine(p, q)`,
  `front_pareto(points) -> list[Point]` : qualité maximisée, coût minimisé ; un point en domine
  un autre s'il est au moins aussi bon sur les deux axes et strictement meilleur sur un ; les
  points identiques restent tous ; ordre : coût croissant, qualité décroissante, `config_id`.

Critères d'acceptation :
- Given 100 valeurs dont 70 vraies, 2 000 tirages, graine 42, Then IC = scipy à 1e-9 ; même
  graine, même IC.
- Given des différences constantes de 0,5 sur 40 paires, B = 500, Then diff, low et high = 0,5
  et p = 2/501.
- Given b = 12, c = 3, Then p = `binomtest(3, 15, 0.5)`.
- Given des points dominés et ex æquo, Then front et ordre déterministes, quel que soit l'ordre
  d'entrée.

{_FIN}
""",
    "code-n3-02": f"""
Story 8 : installation vérifiée (manifeste, téléchargement, SBOM), dans un assistant d'audit
(paquet `waveaudit`, sources sous `src/`, tests sous `tests/unitaires/`). httpx et pydantic sont
installés ; aucun accès réseau pendant les tests (transport httpx injecté).

Fichiers à créer sous `src/waveaudit/installation/` : `manifeste.py`, `telechargement.py`,
`sbom.py`. Erreurs : `ConfigurationInvalide` et `EmpreinteInvalide` de
`waveaudit.domaine.erreurs`. Le manifeste du dépôt est `config/artefacts.toml` (ne le modifie
pas).

Contrat :
- `manifeste.Artefact` : modèle pydantic fermé (champ inconnu refusé) d'une entrée
  `[[artefact]]` : `nom`, `role`, `version`, `url`, `sha256` (str), `taille` (int), `licence`,
  `source`, `destination` (relatif à `var/` : dossier si `extraire`, sinon fichier final),
  `extraire` (bool), `executable` (chemin dans `destination`, rôle `moteur` seulement),
  `prefixe_systeme` (str).
- `manifeste.charger(chemin) -> list[Artefact]` : lit le TOML ; fichier absent, illisible, TOML
  invalide, entrée non conforme ou aucun artefact : `ConfigurationInvalide`.
- `manifeste.par_nom(artefacts, nom)` et `manifeste.par_role(artefacts, role)` : l'artefact
  demandé ; inconnu, aucun, ou rôle porté par plusieurs : `ConfigurationInvalide`.
- `manifeste.chemin(artefact, var) -> Path` : `var / destination`, et pour le rôle `moteur`
  `var / destination / executable` (`executable` vide : `ConfigurationInvalide`).
- `telechargement.telecharger(artefact, var, transport=None) -> Path` : fichier visé
  `var / f"{{nom}}.zip"` si `extraire`, sinon `var / destination`. Déjà présent avec la bonne
  taille et le bon SHA-256 : aucune requête. Sinon (absent ou corrompu) : un seul
  téléchargement, en flux, vers `<fichier>.part` puis renommé ; client
  `httpx.Client(transport=transport, trust_env=True, timeout=None)`, statut HTTP en erreur levé.
  Empreinte encore fausse : le fichier est supprimé et `EmpreinteInvalide` est levée. Si
  `extraire`, l'archive zip est extraite dans `var / destination`. Rend `chemin(artefact, var)`.
- `telechargement.installer(manifeste, var, candidats, transport=None) -> list[Path]` :
  télécharge, dans cet ordre et en appelant `telecharger` du module, les rôles `moteur`,
  `modele_defaut`, `modele_repli` (uniques), puis, si `candidats`, les artefacts de rôle
  `candidat` dans l'ordre du manifeste.
- `sbom.generer(var) -> Path` : crée `var` au besoin et lance par `subprocess.run(..., check=True)`
  `[sys.executable, "-m", "cyclonedx_py", "environment", "--output-format", "JSON",
  "--output-file", <cible>, sys.executable]` ; rend la cible `var / "sbom.cdx.json"`.

Critères d'acceptation :
- Given `config/artefacts.toml`, When `charger`, Then 5 artefacts, rôles uniques sauf
  `candidat` (2), URL épinglées (commit de 40 caractères chez Hugging Face, tag chez GitHub).
- Given un contenu servi dont l'empreinte correspond, Then fichier écrit, aucun `.part` restant ;
  Given une empreinte fausse, Then `EmpreinteInvalide` et aucun fichier.
- Given un zip de moteur, Then extrait et chemin de l'exécutable rendu.

{_FIN}
""",
    "code-n3-03": f"""
Story C4 : indicateurs de compromission et garde-fous du récit d'incident (CAP-4, CAP-5), dans
un assistant d'audit (paquet `waveaudit`, sources sous `src/`, tests sous `tests/unitaires/`,
fabriques de test dans `tests/incident_outils.py`). Ne modifie ni `domaine/incident.py` ni
`domaine/modeles.py`.

Fichiers à créer : `src/waveaudit/domaine/indicateurs.py` et
`src/waveaudit/domaine/garde_fous_incident.py`.

`indicateurs.extraire(evenements: list[Evenement]) -> list[Indicateur]` (n'importe pas
`domaine.detection`) : indicateurs distincts `(type, valeur)`, origines `fichier:ligne` triées
(fichier sans casse, puis ligne), résultat trié par `(type, valeur)`. Sources par événement :
- `ip` : champs `IpAddress` et `ip`, et toute IPv4 du `message` trouvée par `MOTIF_IPV4` ;
  validées par `ipaddress`, IPv4 mappée en IPv6 ramenée en IPv4 ; exclues : invalides,
  `0.0.0.0`, `127.0.0.0/8`, `::1`, `::` ;
- `compte` : champs `TargetUserName` (ignoré pour les `event_id` 4728, 4732, 4756),
  `SubjectUserName`, `utilisateur`, `nouvel_utilisateur` ; espaces retirés ; exclus : vide,
  `-`, `SYSTEM`, `LOCAL SERVICE`, `NETWORK SERVICE`, `ANONYMOUS LOGON` (sans casse) et ceux qui
  finissent par `$` ; dédoublonnés sans casse, graphie du premier vu (événements pris dans
  l'ordre horodatage, fichier sans casse, ligne) ;
- `executable` : `Image`, `SourceImage`, `ImagePath`, en minuscules ;
- `hachage` : champ `Hashes` (`ALGO=valeur` séparés par des virgules), MD5 (32), SHA1 (40),
  SHA256 (64 hexadécimaux) seulement, en minuscules ; IMPHASH et longueur fausse ignorés ;
- `hote` : `hote` de l'événement, en minuscules.

`garde_fous_incident.appliquer_recit(sortie_brute, regle, detection, longueur_max,
motifs_initiaux=()) -> Recit` (rubriques `RUBRIQUES_RECIT` : `titre`, `recit`, `impact`,
`recommandation`), dans cet ordre, par rubrique :
1. jetons `MOTIF_TECHNIQUE` gardés si et seulement si égaux (en majuscules) à l'id d'une
   référence de la règle ; sinon retirés, motif `reference_retiree` (`detail` = jeton) ;
2. `MOTIF_IPV6` puis `MOTIF_IPV4` (une IPv4 incluse dans une IPv6 valide n'est pas retraitée),
   puis `MOTIF_HACHAGE` : gardés si présents (IP normalisée, hachage en minuscules) dans
   `detection.indicateurs`, sinon retirés, motif `indicateur_retire` ; un candidat que
   `ipaddress` refuse est laissé tel quel (heure ISO, numéro de version) ;
3. nettoyage : parenthèses et crochets vides retirés, espaces multiples réduits ;
4. rubrique `recit`, `impact` ou `recommandation` de moins de 20 caractères : texte de la règle
   (`description`, `impact`, `recommandation`), motif `rubrique_completee` (`detail` = nom) ;
   `titre` vide : `regle.titre`, même motif ; puis troncature à `longueur_max`.
`regle_titre = regle.titre` toujours ; `statut = a_revoir` si et seulement si des motifs
(motifs initiaux compris, en tête) existent. Les motifs de `domaine/incident.py` ratent un jeton
suivi d'un point final de phrase (« T1110.001. ») et ne doivent pas changer : applique-les sur
une copie du texte de même longueur où chaque « . » suivi d'un blanc ou de la fin devient une
espace, et retire les jetons du texte d'origine aux mêmes positions.

Critères d'acceptation : Given une sortie nominale, Then `ok` sans motif ; Given une technique,
une IP ou un hachage inventés (même en fin de phrase), Then ils sont retirés avec leur motif ;
Given les sources ci-dessus, Then les indicateurs, exclusions et tris décrits.

{_FIN}
""",
    "code-n3-04": f"""
Story 1.8 : registre de dépense et cache de réponses LLM, dans un banc de recherche
documentaire (paquet `wavelibrarian`, sources sous `src/`, fixture `wl_home` dans
`tests/conftest.py`). SQLite de la bibliothèque standard ; montants en `Decimal`.

Fichiers à créer sous `src/wavelibrarian/llm/` : `_db.py`, `budget.py`, `cache.py`.

Contrat :
- `_db.resolve_wl_home(wl_home=None)` : argument, sinon `$WL_HOME`, sinon `./.wl` ;
  `connect(path)` : dossier créé, connexion en autocommit (`isolation_level=None`), délai
  d'attente de verrou de 30 s, utilisable entre threads ; `transaction(conn)` : gestionnaire
  de contexte `BEGIN IMMEDIATE` … `COMMIT`, `ROLLBACK` sur exception.
- `budget.Ledger(budget, run_id, wl_home=None, clock=<maintenant UTC>, recover_orphans=True)`,
  gestionnaire de contexte, `close()` ; base `<wl_home>/ledger.sqlite`, connexion dans
  l'attribut `_conn` ; `budget` est un `config.experiment.Budget` (plafonds `per_run` et
  `period` par fournisseur, `Amount(amount, currency)`).
  - `reserve(provider, amount, currency) -> int` (id) : plafond par Exécution = réglé + réservé
    de cette Exécution ; plafond de période = idem sur le mois civil UTC de l'horloge, toutes
    Exécutions confondues ; fournisseur sans plafond : non limité. Dépassement :
    `BudgetExceeded` (message qui nomme le plafond « par Exécution » ou « de période ») ; devise
    différente de celle du plafond : `ConfigError` (message qui nomme les deux devises) ;
    montant négatif : `ValueError`. Lecture et écriture dans une seule transaction ; une
    réservation refusée n'écrit rien (`ROLLBACK`).
  - `settle(id, actual)` (peut dépasser l'estimation), `release(id)` ; sur une réservation
    inconnue ou déjà close : `WlError`. Chaque écriture passe par `transaction`.
  - `balance(provider) -> Balance(currency, run_remaining, period_remaining)`, propriété
    `remaining` (le plus petit des deux, `None` sans plafond).
  - `recover_orphans() -> int` : appelée à l'ouverture (sauf `recover_orphans=False`), règle à
    leur estimation toutes les réservations encore ouvertes du registre, tous runs confondus
    (une seule Exécution tourne à la fois) ; idempotente, rend le nombre de réservations réglées.
- `cache.cache_key(request: LLMRequest, provider) -> str` : sha256 de `canonical_json` de
  `model_id`, `max_tokens`, `temperature`, `seed`, `system`, messages (`role`, `content`) et
  `pass_id` ; `inputs` seulement si `provider == "fake"` ; `step`, `role`, `cache_system`,
  `Message.cache` et `timeout_s` hors clé. `ResponseCache(wl_home=None)` (base
  `<wl_home>/llm_cache.sqlite`) : `get(key) -> CachedResponse(text, usage) | None`,
  `put(key, text, usage)` (la première réponse gardée n'est pas réécrite), `close()`.

Critères d'acceptation :
- Given un plafond par Exécution de 1,00 USD, When réserver 0,60, régler 0,40 puis réserver
  0,70, Then refus et solde 0,60.
- Given deux Exécutions qui règlent 1,50 sous un plafond de période de 3,00, Then 0,10 est
  refusé le même mois et accepté le mois suivant (horloge injectée).
- Given 4 threads ou 2 processus qui réservent en même temps, Then jamais au-delà du plafond.
- Given une réservation orpheline, When le registre est rouvert, Then elle est réglée à
  l'estimation.

{_FIN}
""",
}
