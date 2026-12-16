# Story 4d (suivi 8.4) — Importeur DecisionBench core-fr

Piste décision. Reprend le point 3 de `decision-4b-sources.md`, reporté par la revue de 4b. Contrats : `docs/spec/contrat-decision.md`, § 2 et § 3.

## Ce qui ne bouge pas

- `fetch`, `questions/` et set-v3 : rien n'est modifié. Un seul module réseau (AD-15) : le téléchargeur de `questions/importers/remote.py`, par `PinnedUrl`.
- Schéma `qb.decision_item/1` et contrat § 2 : aucun champ ajouté.
- Aucun texte DecisionBench dans le dépôt : les tests utilisent un échantillon inventé.

## Ce qui change

1. **Source** : dépôt `TristanShz/decision-bench`, commit `6e3d94cc287d70f2076a26e73307ea1bfda02e10` (11 oct. 2026), MIT du dépôt entier (fichier `LICENSE`, README sans réserve sur les données). Les onze fichiers `src/bench/core/*.ts` sont épinglés un par un par leur URL brute au commit et leur sha256 (les octets d'une URL brute sont stables, ceux d'une archive régénérée par GitHub non). `fetch-decision --source decisionbench-fr` les télécharge et les vérifie ; un second lancement ne retélécharge rien.
2. **Méthode d'extraction : lecteur Python de littéraux TypeScript, sans Node** (`decision/importers/tslite.py`). Le dépôt ne publie aucun export JSON des cas : ses `reports/*.json` ne portent que les métadonnées (`CaseMeta`), pas les états ni les critères. Le lecteur lit les constantes de premier niveau, les objets, tableaux, gabarits `${}`, `...`, accès `.x` et `[x]`, `+`, `as const`, sans rien exécuter. Un appel de fonction ou une flèche (générateurs de données à graine : `syntheticLogs('fr')`) est un `TsUnsupportedError` : le cas est sauté et compté (`cas_a_executer`), jamais deviné. Un élément qui ne s'analyse pas devient un nœud « cassé » qui ne touche que ce qui l'utilise.
3. **Conversion** (`decision/importers/decisionbench_fr.py`), côté `fr` seulement, une paire = un item :
   - état : le texte, ou le JSON sérialisé par `pretty_bytes` (`indent=2`, clés triées : seul `canonical.py` sérialise, test d'AD-4) ;
   - `noul` : l'attendu booléen donne la réponse ;
   - `choice` : `criteria` = objet clé → description. La clé est le libellé (identique en français et en anglais, donc `label_en` = la clé du côté `en`), la valeur est la description (`description_en` du côté `en`). L'attendu est une clé ;
   - `score` : `criteria` = niveaux du plus bas au plus haut (clés `1`-`9`, `X`) ; l'attendu est le **rang compté à partir de 0** (le banc d'origine compare `score` à `[min, max]` ± 0,5 ; un cas écrit `support_level: 0`) ou le libellé du niveau ; `label_en` vient du côté `en` ;
   - sautés et comptés : liste de réponses acceptées, intervalle `[min, max]` (cas de calibration), attendu hors options ou hors niveaux, plus de 20 options, plus de 10 niveaux, libellé de plus de 64 caractères, consigne qui n'est pas un texte, au-delà de 8 questions, question sans attendu ; item sans question restante ; item de plus de 6 000 tokens estimés.
4. **`decision_type: bench`** pour tous les items. Les seize catégories d'origine (Reasoning, Extraction, Support…) donneraient des tranches de 4 à plus de 40 cas, dont certaines (Routing, Sentiment : 4 cas ; Calibration, en grande partie sautée pour ses intervalles) ne se lisent pas. La catégorie reste lisible dans le `group` (`decisionbench-fr/<id du cas>`, préfixe de source obligatoire pour une source publique).
5. **Registre** : licence `MIT`, publique, `cloud_ok: true`, `contamination: unknown` (suite publiée en octobre 2026, après la coupure de la plupart des modèles du banc ; non écarté pour les plus récents).
6. **`sets/decision-fr-v1.yaml`** : entrée `decisionbench-fr`, `count: 259` (tous les items admissibles au commit épinglé ; chaque cas est son propre groupe). Mentions « importeur prévu en story 4d » retirées de `SOURCES.md`, `importers/__init__.py`, `sources.py` et du YAML.

## Critères d'acceptation

- Étant donné un échantillon inventé au format DecisionBench, les items passent `validate_item`, licence `MIT`, `private: false`, `cloud_ok: true`, `group` préfixé.
- Étant donné une liste de réponses ou un intervalle, la question est sautée et comptée ; un item sans question restante est sauté et compté.
- Étant donné un `choice`, la bonne clé correspond au libellé attendu ; un `score`, au rang attendu ; `label_en` vient du côté `en`.
- `fetch-decision --source decisionbench-fr` épingle commit et sha256 ; un second lancement ne retélécharge rien (téléchargeur simulé en test, réseau réel vérifié à la main).

## Réalisation (2026-12-16, `status: review`)

Comptes sur les données réelles au commit épinglé (téléchargées hors dépôt, empreintes vérifiées) :

| Mesure | Valeur |
|---|---|
| Cas lus (paires de `core/`) | 280 |
| Items gardés | 259 |
| Items sautés | 19 `cas_a_executer`, 2 `sans_question_restante`, 0 `plus_de_6000_tokens` |
| Questions gardées | 890 : 465 `noul`, 395 `choice`, 30 `score` |
| Questions sautées | 17 `intervalle`, 9 `libelle_invalide` (libellé de plus de 64 caractères), 2 `consigne_non_texte`, 2 `plus_de_8_questions`, 0 `liste_de_reponses` |
| Items par types de questions | 187 `choice`+`noul`, 25 `noul`, 23 `choice`+`noul`+`score`, 19 `choice`, 5 `noul`+`score` |
| Réponses `noul` | 248 « non », 217 « oui » |

Les 19 cas à exécuter (états produits par des fonctions à graine) pèsent sur `documents` (8), `numbers` (7), `time` (2), `base` (1) et `technical` (1) : ce sont les états les plus longs, donc les plus utiles pour la tranche « long contexte ». Les lire demandera un évaluateur de ces fonctions ou un export JSON de l'amont.

- **Décisions hors consigne :** onze URL brutes plutôt que l'archive du dépôt (octets stables) ; `decision_type: bench` seul (voir 4) ; JSON d'état par `pretty_bytes` (clés triées) et non l'ordre de la source, `json.dumps` étant réservé à `canonical.py` ; choix `label_en` = clé identique, ce qui rend `en_labels` utile par ses seules descriptions anglaises.
- **Reports :**
  - 19 cas à état calculé, sautés (voir ci-dessus) ;
  - le `count` 259 est écrit en dur : à rouvrir si le commit épinglé change ;
  - un score dont l'attendu est un intervalle `[min, max]` (17 questions) pourrait se noter avec une plage de réponses acceptées : demande une extension du contrat `qb.decision/1`, hors périmètre ;
  - `contamination: unknown` est une hypothèse : à rouvrir si un modèle de la campagne a vu DecisionBench.
