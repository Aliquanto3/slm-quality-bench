# Fiche de cadrage — calibration du juge renforcée

Statut : **validée par Anaël le 2026-12-20** : les six recommandations sont retenues (1 A, 2 A, 3 A, 4 oui, 5 oui, 6 rejeux autorisés avec plafonds). Commande validée le 2026-12-20 : quatre ajouts, seuils inchangés.

## Pourquoi

La calibration du pilote `pilot-20261017` repose sur 100 étiquettes d'un seul annotateur : 88 vraies et 12 fausses. Elle utilise deux seuils : accord ≥ 0,95 et biais Qwen ≤ 5 pts. La reprise de l'idée EvalDojo y relève trois faiblesses :

- avec 88 % de réponses vraies, un juge qui répond toujours « vrai » obtient déjà 88 % d'accord ;
- le taux de faux bien reconnus d'Opus, 12 sur 12, n'a qu'une borne basse de 76 % (Wilson) ;
- Gemini Decision 2 a été écarté pour un biais de +6 pts, dont l'intervalle va d'environ −2 à +16 pts.

**Hors champ.** Les seuils `--min-agreement 0.95` et `--max-qwen-bias 0.05` ne changent pas, et le rapport n'en propose aucun nouveau. Anaël les revoit dans sa note de décision. Aucune étiquette n'est posée par un agent.

## Ce que donne le pilote aujourd'hui (relevé du 2026-12-20, hors dépôt)

- 875 unités jugeables publiques, 100 étiquetées, donc 775 libres.
- Parmi les 775, nombre de juges qui disent « faux » parmi `opus`, `mimo` et `gemini-decision` (les trois à 97 % d'accord ou plus) : 0 pour 677 unités, 1 pour 20, 2 pour 20, 3 pour 58. La majorité dit donc faux sur **78 unités, dont 16 Qwen**.
- Jugements déjà présents : `haiku-replay` ; `opus-replay` et `gemini-decision-replay` sont absents.

## Ce qui change

1. **Tirage stratifié** (`calibrate-sample --strata`). Deux strates selon la majorité d'un jury de juges, `opus,mimo,gemini-decision` par défaut, avec une part de « faux » réglable. Chaque strate reste à moitié Qwen tant que c'est possible. Un **manifeste d'échantillon** `calibration/sample-<c>-<nom>.json` consigne la graine, le jury, la taille de chaque strate dans le réservoir et les clés tirées : le rapport en a besoin pour pondérer.
2. **Plusieurs annotateurs** :
   - `qb.label/1` ne change pas : `author` distingue les annotateurs. La lecture refuse désormais une paire (clé, auteur) en double, et non plus une clé en double.
   - `calibrate-sample --annotators A,B,C` écrit un jeu de fichiers par annotateur : `labels-todo-<c>-<nom>-<A>.{jsonl,md,html}`. Chaque jeu présente les items dans son propre ordre, avec `author` déjà rempli. Il ne montre ni modèle, ni clé, ni verdict de juge, ni l'étiquette d'un autre annotateur.
   - La page HTML est autonome (sans réseau) et exporte un `.jsonl` à renvoyer.
3. **Rejeux** :
   - entrée `gemini-decision-replay`, alias YAML de `gemini-decision` (`opus-replay` existe déjà) ;
   - le rapport donne le **taux de verdicts inversés** de chaque paire, avec l'intervalle de Wilson et le sens de l'inversion.
4. **Rapport enrichi** (`calibration-report.{md,json}`). Par configuration :
   - matrice de confusion ;
   - taux de vrais bien reconnus (TPR) et de faux bien reconnus (TNR), avec l'intervalle de Wilson ;
   - accord brut et π de Scott ;
   - biais Qwen avec son intervalle de Newcombe ;
   - les mêmes mesures par type de critère.

   Sur le jeu multi-annotateurs : α de Krippendorff (nominal) entre humains, avec un intervalle par bootstrap à graine fixe, et l'accord de chaque paire d'annotateurs. Tout est en lecture seule, sans réseau.

**Choix techniques consignés (non soumis).**
- Les critères n'ont pas de champ « type ». La typologie est donc tirée du texte, par une heuristique codée comme `is_counting` : comptage, forme et longueur, interdit (« exempt de », « sans »), registre et ton, contenu. Elle est testée, et chaque type affiche son effectif. Avec peu d'unités, l'intervalle est large et le rapport le dit.
- Une étiquette `undecidable` compte comme une valeur manquante dans α.
- L'état du run tient dans un fichier compagnon, `_bmad-output/implementation-artifacts/run-calibration-juge.md`. `run-autonome.md` reste à la piste décision en cours.

## Stories (epic 11)

| Story | Contenu | Fichiers principaux | Après |
|---|---|---|---|
| 11.1 | tirage stratifié et manifeste d'échantillon | `report/calibration.py`, `report/calibration_measures.py` (`draw_sample`), tests | — |
| 11.2 | plusieurs annotateurs : lecture (clé, auteur), fichiers à l'aveugle par annotateur, page HTML d'étiquetage, référence humaine (décision 2) | `report/calibration.py`, `report/calibration_markdown.py`, nouveau `report/labeling_page.py`, tests | 11.1 |
| 11.3 | entrée `gemini-decision-replay`, test de chargement, guide | `judges.yaml`, `questions/SOURCES.md`, tests | — |
| 11.4 | rapport enrichi : confusion, TPR et TNR, π, Newcombe, types de critère, α, inversions, pondération par strate (décision 3) | nouveau `stats/agreement.py` (fonctions pures), `report/calibration_measures.py`, `report/calibration_markdown.py`, tests | 11.2 |

Chaque story met à jour `docs/spec/juge-et-calibration.md` et la section « Calibration du juge » de `SOURCES.md`. Chaîne de chaque story : `dev-story` (Sonnet), `second-avis` (Haiku), `reviewer` (Opus). 11.3 part en parallèle de 11.1. Après la fusion de 11.2 : génération des fichiers d'étiquetage sur le pilote (sous `data/`, jamais commités), puis message à Anaël.

**Critères de fin** :
- les quatre stories sont fusionnées avec la CI verte ;
- la spec est à jour ;
- trois jeux de fichiers d'étiquetage sont prêts ;
- les rejeux sont lancés seulement après l'accord d'Anaël (décision 6) ;
- le rapport du pilote est régénéré dès que les nouvelles étiquettes sont ajoutées à `labels.jsonl`.

## Décisions (validées par Anaël le 2026-12-20 : toutes les recommandations)

1. **Un seul tirage pour les points 1 et 2.**
   - Problème : la commande prévoyait deux tirages, l'un pour atteindre 30 faux, l'autre de 60 critères pour plusieurs annotateurs. Les 60 critères du second (30 jugés vrais, 30 jugés faux) apportent déjà environ 30 faux, puisque le jury se trompe peu.
   - Option A : un seul tirage de 60, étiqueté par les trois annotateurs. Si l'étiquetage donne moins de 30 faux au total, un petit tirage de la seule strate « faux » s'ajoute, étiqueté par toi seul.
   - Option B : deux tirages séparés, soit environ 40 étiquettes de plus pour toi.
   - **Recommandation : A.** Ta charge passe à 60 étiquettes.
2. **Étiquette de référence pour l'accord des juges sur les 60.**
   - Option A : la majorité des trois humains. Une égalité, possible avec un « indécidable », retire l'item de l'accord et est comptée.
   - Option B : ton étiquette seule ; les deux autres servent seulement à α.
   - **Recommandation : A.** Elle réduit la dépendance à un seul annotateur, ce qui est le but. Les 100 étiquettes déjà posées gardent ta seule étiquette.
3. **Corriger l'effet du tirage stratifié.**
   - Problème : les faux sont choisis là où Opus, MiMo et Gemini disent déjà « faux ». Mesuré tel quel, leur TNR est donc flatté. Les faux qu'ils ratent, eux, sont presque tous dans la strate « vrai », sous-représentée.
   - Option A : le rapport donne les mesures pondérées par strate, qui retrouvent les proportions du pilote, et les mesures brutes à côté, chacune nommée.
   - Option B : seulement les mesures brutes, avec un avertissement.
   - **Recommandation : A.**
4. **Pseudonymes des annotateurs.** Les fichiers et `labels.jsonl` porteraient `A1`, `A2` et `A3`. Tu gardes la correspondance avec les noms hors des fichiers. Ce jeu servira à EvalDojo, et un nom de collègue est une donnée personnelle. **Recommandation : oui.**
5. **Support remis aux deux autres annotateurs.** Une page HTML autonome par annotateur, comme `etiqueter-pilot-20261017.html`, qui exporte un fichier à te renvoyer.
   - Ces pages contiennent les consignes publiques et les réponses des modèles.
   - Les questions privées sont exclues dès le tirage.
   - La page ne sort pas du dépôt public, mais elle quitte ta machine.
   - **Recommandation : oui, par un canal privé.**
6. **Rejeux payants**, sur les 875 unités du pilote : `opus-replay` d'environ 2,80 $ (plafond `--max-cost-usd 4`) et `gemini-decision-replay` d'environ 0,02 $ (plafond `0.10`). Ils seraient lancés après la fusion de 11.3, en processus détaché. **Les autorises-tu ?**

Points à noter, hors de cette fiche :
- la réutilisation des 60 items dans EvalDojo (copie de textes de réponses dans un autre dépôt) se décidera du côté d'EvalDojo ;
- ici, rien ne sort de `data/`.

## Revue

### Story 11.2 — Passe 1 (2026-12-20, SHA revu 032b243, CI absente : branche non poussée, consigne de l'orchestrateur)

Base : fusion de `origin/feat/calibration-11-1-tirage-stratifie` (conflit de `juge-et-calibration.md` résolu en gardant les deux contenus).

- Important · medium · second avis 1 · corrigé · consigne `.md` et journal faisaient remettre le `.jsonl` (clés, donc modèles) à l'annotateur : seule la page `.html` est remise, le `.md` renvoie à la page, le `.jsonl` reste chez qui coordonne ; test de cécité étendu (le `.md` ne cite plus de `.jsonl`, journal vérifié).
- Important · medium · second avis 2 · corrigé · export sans identité : en-tête `annotator`, `campaign`, `keys_sha256` (empreinte de la liste ordonnée des clés), `name` écrit par la page ; `calibrate-import` refuse toute discordance et vérifie `author` ligne par ligne (tests : autre annotateur, autre nom, autre campagne, autre empreinte, export d'A1 présenté comme A2, en-tête absent).
- Nit · low · second avis 3 · corrigé · `--name t --annotators x` pouvait réécrire les fichiers non remplis de l'échantillon `t-x` : refus si `sample-<c>-<nom>-<A>.json` existe (l'autre sens était déjà bloqué par l'auteur prérempli) ; noms de fichiers de la spec inchangés.
- Nit · low · second avis 4 · corrigé · import répétable sur export cumulatif (item déjà importé : même `label`, `labeled_at`, `note` exigés, sinon refus) ; le tirage stratifié écarte les clés de tout `labels-todo-<c>*.jsonl`, rempli ou non.
- Nit · low · second avis 5 · rejeté · `"annotators": null` toujours écrit : schéma non publié, aucun manifeste existant, champ facultatif au schéma.
- Reporté · vérification manuelle : ouvrir une page `.html` générée dans un navigateur, étiqueter deux items, exporter, puis `calibrate-import` sur l'export (le JS n'est pas exécuté par les tests).
- Complexité : aucun constat (structures bornées par la taille de l'échantillon).

### Story 11.2 — Passe 2 (2026-12-20, SHA revu 2765dab, CI absente : branche non poussée, consigne de l'orchestrateur)

Base : fusion de `origin/main` (11.1 en 9538b7c), sans conflit. Relu : `0a971e7` seul.

- Aucun constat Important. Empreinte : calculée sur les `Unit` dans l'ordre même du `.jsonl` écrit (`_label_bytes(ordered, …)`), recomputée à l'import sur les clés du `.jsonl` ; l'en-tête lie annotateur, nom et campagne, l'ordre propre à chaque annotateur distingue A1 de A2 (test dédié). Import : tout est validé avant l'unique écriture atomique, aucune écriture si rien de nouveau, valeur modifiée refusée sur chacun des trois champs (test paramétré). Cécité : le `.md` ne cite plus que la page, la page ne reçoit que l'empreinte (une liste ordonnée complète, non inversible). Sens inverse de la collision (`--name t-a2` après `--name t --annotators …,a2`) : bloqué par l'auteur prérempli, vérifié dans `_filled_lines`.
- Complexité : aucun constat.

### Story 11.4 — Passe 1 (2026-12-20, SHA revu 2e1e1a2, CI absente : branche non poussée, consigne de l'orchestrateur)

Base : fusion de `origin/main` (11.2 en 54cc6e6) et de `origin/fix/page-etiquetage-json-canonique` (PR #103), sans conflit.

- Important · high · second avis 1 · corrigé hors story · `json.dumps` hors de `canonical` dans `labeling_page.py` (hérité de 11.2) : réglé par la fusion de la PR #103 ; `tests/test_package.py` passe.
- Important · medium · second avis 2 · corrigé · W_s recalculés sans comparaison aux tailles consignées : le recalcul reste (il couvre les 100 étiquettes anciennes), mais `stratified.recorded_sizes` et `sizes_match` comparent chaque manifeste du jury retenu (un manifeste d'un autre jury n'est pas comparé), avertissement au journal et encadré « Attention » dans le `.md` ; tests d'écart et d'autre jury. Note : au tirage, le réservoir est restreint par tous les juges complets, au rapport par le seul jury ; un juge complet hors jury qui rend `null` crée donc un écart, désormais visible.
- Nit · low · second avis 3 · corrigé · « ton » possessif classé en registre : « ton » ne compte plus qu'après un déterminant (le, un, du, au, ce, son, leur, quel, même) ; « sans » et « ni » hors contrainte : rejeté, la typologie est descriptive et ces mots signalent presque toujours un interdit dans les critères.
- Nit · low · second avis 4 · corrigé · `bootstrap_strata` lève `ValueError` sur un vecteur de longueur variable (test).
- Nit · low · relecteur · corrigé · `.md` : TPR et TNR dits en clair (« part des critères vrais que le juge reconnaît vrais »).
- Vérifié sans constat : formules pondérées (`TPR_w = Σ W_s·P̂_s(H=V,J=V) / Σ W_s·P̂_s(H=V)`, recalculées à la main sur le test : 0,990085 et 0,082677) ; seuils, admissibilité et proposition inchangés, aucun seuil chiffré nouveau dans le `.md` ; `stats/` n'importe rien du paquet.
- Complexité : aucun constat (bootstrap en O(B·n) borné par l'échantillon étiqueté, 1 000 tirages).

### Story 11.4 — Passe 2 (2026-12-20, SHA revu cab3f66, CI absente : branche non poussée, consigne de l'orchestrateur)

Constat de l'orchestrateur sur le vrai pilote (`calibrate --campaign pilot-20261017`, données réelles) ; relu : le correctif seul.

- Important · high · orchestrateur · corrigé · intervalle des mesures pondérées de largeur nulle dès qu'une strate est unanime (`opus` : TNR pondéré 100,0 % [100,0 % ; 100,0 %] avec 10 faux étiquetés, Wilson brut [75,8 % ; 100 %]) : l'intervalle publié est maintenant un Wilson à effectif efficace (Korn et Graubard), `n_eff = p(1−p)/Var` borné à `n`, `n_eff = n` si `Var = 0` ou `p ∈ {0, 1}` ; `stats.agreement.wilson` accepte un `n` non entier ; percentiles bootstrap gardés sous `bootstrap_ci_low` / `bootstrap_ci_high`, avec `n` et `n_eff` ; `.md` dit l'intervalle en une phrase ; tests à valeurs écrites en dur (strate unanime seule notée = Wilson(10, 10), cas `n_eff` ≈ 10,9 < 20, cas bornés) ; `SOURCES.md` et `juge-et-calibration.md` réalignés.
- Reporté · vérification sur données réelles : relancer `calibrate --campaign pilot-20261017` et vérifier que le TNR pondéré d'`opus` n'a plus un intervalle de largeur nulle.
