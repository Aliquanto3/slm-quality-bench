# Essai des modèles de décision de 2 à 5 B sur la tour (2026-12-15)

Suite de l'essai des modèles de moins de 1 B ([`decision-20261215`](../decision-20261215/README.md)), piste décision ([`fiche-piste-decision.md`](../../spec/fiche-piste-decision.md)). Trois modèles de décision de 2 à 4 B, chacun en Q4_K_M et en Q8_0, servis par `llama-server` b13097 sur `/v1/systemone` (story F : le juge `systemone` lance lui-même le serveur). Ils sont mesurés sur la tour puis passés comme juges sur les 100 étiquettes humaines du pilote. Aucune question du banc ni aucune réponse de modèle ne figure ici : seulement des agrégats.

## Conclusion

- **Aucun juge n'est admissible.** Les quatre juges notés (d1-3B et Kev-4B, en Q4 et en Q8) atteignent 85 à 89 % d'accord, pour un seuil de 95 %. Même avec un seuil de probabilité choisi après coup, l'accord plafonne à 88 % (d1-3B) et 92 % (Kev-4B). `opus` (100 %) et `mimo` (97 %) restent les seuls juges admissibles.
- **Ils séparent pourtant le vrai du faux bien mieux que les modèles de moins de 1 B.** AUC de 0,76 à 0,84, contre 0,41 à 0,61, et l'intervalle de confiance ne contient plus 0,5. Mais au seuil natif de 0,5, ils disent presque toujours « vrai » : d1-3B ne refuse aucune des 12 réponses fausses, Kev-4B en refuse 2. Le signal existe, le seuil ne convient pas à la tâche.
- **d1-3B échoue aussi au biais Qwen** (−6 et −8 pts, pour un maximum de 5). Kev-4B le tient (−2 pts).
- **d1-2B n'a pas pu être noté.** Son architecture (`lfm3-d1`) exige que toute l'entrée tienne dans un seul lot physique. Avec le lot par défaut de `llama-server` (512 tokens), le jugement du pilote échoue en statut 500 dès la 1re requête longue. `-b 8192 -ub 8192` règle le problème, mais la story F ne transmet pas ces options. **Écarté par Anaël le 2026-12-15 (option C)**, voir « Écarts ».
- **Tous tiennent dans le cadre bureautique sur GPU.** 1,2 à 5,1 Gio sur la carte, p50 de 21 à 69 ms pour 1 question et de 40 à 262 ms pour 4 questions. Le contrat est tenu sur les 540 requêtes de la mesure technique. Sur processeur seul (Q4), les p50 vont de 0,3 à 1,1 s pour 1 question et de 0,8 à 4,0 s pour 4 questions.
- **Q8 n'apporte rien comme juge.** Il apporte au plus 1 pt d'accord et 0,02 d'AUC, pour 1,1 à 1,4 Gio de plus sur la carte.

## Machine et protocole

- Tour : RTX 3050 8 Go, 32 Go de RAM, Windows 11. `llama-server` b13097 (`build_info` b13097-99cb21352), lancé avec les arguments du juge du banc : `-c 8192 -ngl 99 --parallel 1 --host 127.0.0.1`, et `-ngl 0 --device none` pour le processeur seul. Aucun autre processus n'occupait la carte au lancement (0 Mio utilisé).
- Modèles, GGUF publiés sur Hugging Face (empreintes sha256 dans `judges.yaml`, contrôlées avant chaque lancement) :

| Juges | Modèle | Architecture lue par llama-server | Licence | Français |
|---|---|---|---|---|
| `d1-2b-q4`, `d1-2b-q8` | LiquidAI d1 2B | `lfm3-d1` | LFM v1.0 : plutôt destinée à un **usage personnel** (usage commercial limité pour une entité de 10 M$ de chiffre d'affaires annuel ou plus) | comme d1-omni |
| `d1-3b-q4`, `d1-3b-q8` | LiquidAI d1 3B | `lfm2-d1` | LFM v1.0, mêmes réserves | comme d1-omni |
| `kev-4b-q4`, `kev-4b-q8` | Kev 4B | — | Apache-2.0 | **anglais seulement** d'après sa fiche |

- **Mesures techniques** : même méthode que l'essai précédent ([`essai_decision.py`](essai_decision.py), copié et adapté), lancées par [`essai_llamacpp.py`](essai_llamacpp.py) dans un processus détaché, sous `machine.lock`. Il y a 6 états synthétiques inventés en français, avec 4 questions `noul` chacun et des réponses connues. Chaque modèle reçoit 5 tours de 12 requêtes, à 1 et à 4 questions. La mémoire de la carte est relevée par `nvidia-smi` avant le lancement et après le chargement, et la RAM de pointe par le `PeakWorkingSetSize` du processus `llama-server` de l'essai. Écarts du script avec Ollama :
  - `llama-server` n'a pas `/api/ps` : le script lit `/props` (build, contexte, créneaux) à sa place ;
  - la RAM de pointe est celle du seul serveur lancé (`--pid`), plus fiable que le relevé sur tous les `ollama.exe` de l'essai précédent ;
  - le serveur charge le modèle avant de répondre à `/health` : le chargement est mesuré par le lanceur.
- **Note de juge** : `judge --campaign pilot-20261017 --judge <id>` en processus détaché ([`juger.py`](juger.py)), puis `calibrate --min-agreement 0.95 --max-qwen-bias 0.05`. Les étiquettes sont les mêmes : 100, dont 88 vraies et 12 fausses, moitié Qwen. La justesse équilibrée, l'AUC et le score de Brier viennent de [`note_juge.py`](note_juge.py). Il redonne à l'identique les chiffres des modèles de moins de 1 B de l'essai précédent.

## Résultats techniques

Latences en millisecondes, p50 / p95. Mémoire en Mio. « Sur la carte » : mémoire de la carte après chargement, la carte étant vide avant le lancement. « RAM serveur » : pic du processus `llama-server`. Contexte : 8K pour tous.

| Modèle | Passe | Sur la carte | RAM serveur | Chargement | 1 question | 4 questions | Conformes | Justesse synthétique |
|---|---|---|---|---|---|---|---|---|
| d1-2B Q4_K_M | GPU | 1 191 | 1 577 | 1,5 s | 21 / 45 | 40 / 57 | 60 / 60 | 96 % |
| d1-2B Q8_0 | GPU | 1 903 | 2 270 | 1,5 s | 38 / 45 | 57 / 66 | 60 / 60 | 100 % |
| d1-3B Q4_K_M | GPU | 1 901 | 2 128 | 1,5 s | 42 / 52 | 125 / 130 | 60 / 60 | 100 % |
| d1-3B Q8_0 | GPU | 3 045 | 3 260 | 2,0 s | 43 / 55 | 132 / 138 | 60 / 60 | 100 % |
| Kev-4B Q4_K_M | GPU | 3 797 | 3 513 | 2,5 s | 53 / 76 | 209 / 228 | 60 / 60 | 88 % |
| Kev-4B Q8_0 | GPU | 5 179 | 4 886 | 3,5 s | 69 / 120 | 262 / 475 | 60 / 60 | 88 % |
| d1-2B Q4_K_M | processeur | 0 | 2 074 | 1,5 s | 317 / 358 | 759 / 839 | 60 / 60 | 96 % |
| d1-3B Q4_K_M | processeur | 0 | 3 193 | 2,0 s | 496 / 549 | 1 996 / 2 121 | 60 / 60 | 100 % |
| Kev-4B Q4_K_M | processeur | 0 | 5 225 | 3,0 s | 1 054 / 1 129 | 4 043 / 4 484 | 60 / 60 | 88 % |

- Passe processeur seul : 34 s, 77 s et 157 s par modèle, bien sous la limite de 15 minutes. Aucune mémoire de la carte n'est prise (0 Mio avant et après le chargement). Les Q8_0 n'ont pas été mesurés sur processeur : la mesure était facultative au-delà de 1 B.
- RAM disponible la plus basse pendant l'essai : 8,1 Gio, au-dessus du seuil de 1 Gio libre.
- **Kev-4B Q8_0, passe GPU :** une application du poste a rechargé `qwen2.5:1.5b` dans Ollama pendant la mesure (1,1 Gio sur la carte). Le pic de la carte (6 402 Mio) l'inclut, la mesure après chargement (5 179 Mio) non. Le p95 (120 et 475 ms) en est sans doute gonflé. Même chose pendant la passe processeur de Kev-4B, sans effet sur la carte du modèle.
- La justesse synthétique porte sur 24 questions simples : 96 à 100 % pour d1, 88 % pour Kev, contre 54 à 71 % pour les modèles de moins de 1 B. Ces questions tiennent toutes sous 512 tokens d'entrée.
- Jugement du pilote entier (875 critères, 198 requêtes) sur GPU, lancement et contrôle du sha256 compris : 147 et 142 s (d1-3B Q4 et Q8), 319 et 301 s (Kev-4B Q4 et Q8).

## Note de juge sur les 100 étiquettes du pilote

| Juge | Accord [IC 95 %] | Biais Qwen | Vrais acceptés | Faux refusés | Justesse équilibrée | AUC [IC 95 %] | Brier | Admissible |
|---|---|---|---|---|---|---|---|---|
| `d1-3b-q4` | 85 % [76,7 ; 90,7] | −6 pts | 97 % | 0 % (0 / 12) | 0,48 | 0,76 [0,64 ; 0,88] | 0,12 | non (accord, biais) |
| `d1-3b-q8` | 86 % [77,9 ; 91,5] | −8 pts | 98 % | 0 % (0 / 12) | 0,49 | 0,78 [0,66 ; 0,90] | 0,11 | non (accord, biais) |
| `kev-4b-q4` | 89 % [81,4 ; 93,7] | −2 pts | 99 % | 17 % (2 / 12) | 0,58 | 0,84 [0,74 ; 0,93] | 0,08 | non (accord) |
| `kev-4b-q8` | 89 % [81,4 ; 93,7] | −2 pts | 99 % | 17 % (2 / 12) | 0,58 | 0,83 [0,73 ; 0,93] | 0,08 | non (accord) |
| `d1-2b-q4`, `d1-2b-q8` | non mesuré (statut 500, voir « Écarts ») | | | | | | | — |
| *moins de 1 B (essai précédent)* | | | | | | | | |
| `laya-ml` | 77 % [67,8 ; 84,2] | −2 pts | 85 % | 17 % (2 / 12) | 0,51 | 0,41 | 0,19 | non |
| `d1-omni` | 62 % [52,2 ; 70,9] | +4 pts | 63 % | 58 % (7 / 12) | 0,60 | 0,58 | 0,24 | non |
| `kev-08b` | 79 % [70,0 ; 85,8] | −2 pts | 86 % | 25 % (3 / 12) | 0,56 | 0,61 | 0,15 | non |
| *repères* | | | | | | | | |
| `opus` | 100 % | 0 pt | 100 % | 100 % | 1,00 | — | — | oui |
| `mimo` | 97 % | +2 pts | 100 % | 75 % | 0,88 | — | — | oui |
| `haiku` | 90 % | +4 pts | 97 % | 42 % | 0,69 | — | — | non |
| toujours « vrai » | 88 % | — | 100 % | 0 % | 0,50 | 0,50 | — | — |

- Le verdict est donné à probabilité ≥ 0,5. L'intervalle de l'AUC est celui de Hanley et McNeil (88 vraies, 12 fausses). Le jugement n'a eu aucune erreur sur les 875 critères de chaque juge.
- **Au meilleur seuil, choisi après coup** (optimiste avec 12 étiquettes fausses), la justesse équilibrée monte à 0,77 et 0,81 (d1-3B Q4 et Q8), et à 0,78 et 0,77 (Kev-4B Q4 et Q8). L'accord ne dépasse pas 88 % (d1-3B) et 91 à 92 % (Kev-4B), sous le seuil de 95 % même dans ce cas favorable.
- Les probabilités sont tassées vers le haut. Leur médiane sur les réponses fausses vaut 0,90 pour d1-3B et 0,73 à 0,75 pour Kev-4B, contre 0,98 et 0,93 sur les vraies.
- Le biais Qwen de d1-3B vient de ce qu'il accepte toutes les réponses fausses. 8 des 12 sont de Qwen : son accord baisse donc côté Qwen (41 / 50, contre 44 et 45 / 50 ailleurs). Ce n'est pas une préférence pour un modèle.

## Q4_K_M ou Q8_0

| Modèle | Carte Q4 → Q8 | p50 à 4 questions Q4 → Q8 | Accord Q4 → Q8 | AUC Q4 → Q8 |
|---|---|---|---|---|
| d1-2B | 1 191 → 1 903 Mio | 40 → 57 ms | non mesuré | non mesuré |
| d1-3B | 1 901 → 3 045 Mio | 125 → 132 ms | 85 → 86 % | 0,76 → 0,78 |
| Kev-4B | 3 797 → 5 179 Mio | 209 → 262 ms | 89 → 89 % | 0,84 → 0,83 |

La quantification ne change rien d'utile au jugement. Les écarts restent bien dans le bruit de 100 étiquettes. Pour ces modèles, Q4_K_M suffit.

## La remarque d'Anaël sur Laya : zéro-shot ou affinage

La fiche de Laya annonce un usage zéro-shot, mais aussi un gain par affinage de 0,36 à 0,77 sur son jeu typé. Les résultats des 2 à 5 B **vont dans ce sens, en partie** :

- **La taille seule donne un signal.** En zéro-shot, l'AUC passe de 0,41 à 0,61 (moins de 1 B) à 0,76 à 0,84 (3 à 4 B). Les modèles de 3 à 4 B classent les réponses vraies au-dessus des fausses bien mieux que le hasard.
- **Le zéro-shot ne suffit pas pour décider.** Au seuil natif, ils ne font pas mieux qu'un juge qui dirait toujours « vrai » : la justesse équilibrée reste de 0,48 à 0,58. C'est le genre d'écart qu'une adaptation à la tâche comble d'habitude, par un affinage ou au moins un seuil appris sur des étiquettes. Le meilleur seuil choisi après coup donne 0,77 à 0,81 de justesse équilibrée, du même ordre que le 0,77 de Laya après affinage.
- **Mais rien ne montre qu'une adaptation les rendrait admissibles.** Même au meilleur seuil, l'accord plafonne à 92 %, sous 95 %. Avec 12 étiquettes fausses, on ne peut ni apprendre un seuil fiable ni prouver un gain : il faudrait plusieurs dizaines d'étiquettes fausses de plus, et l'affinage sort du périmètre de la piste. Enfin, le 0,36 → 0,77 de la fiche porte sur un autre jeu, avec une mesure qui n'est peut-être pas la nôtre. La comparaison n'indique qu'une tendance.

## Écarts rencontrés

- **d1-2B : entrée limitée à 512 tokens par défaut (écarté, option C).** Au premier appel long, `llama-server` répond 500 : « input (653 tokens) is too large to process. increase the physical batch size (current batch size: 512) ». Le jugement s'arrête après 3 essais, sans rien écrire. Des sondes synthétiques le confirment :
  - avec les arguments par défaut, d1-2B passe à 333 tokens, puis échoue à 777, 1 702 et 4 477 ;
  - avec `-b 8192 -ub 8192`, il passe partout, jusqu'à 0,8 s à 4 477 tokens, mais prend 1,2 Gio de plus sur la carte (Q4 : 2 361 Mio au lieu de 1 191 ; Q8 : 3 073 au lieu de 1 903) ;
  - d1-3B (`lfm2-d1`) et Kev-4B passent toutes les sondes avec les arguments par défaut ;
  - les requêtes du pilote montent jusqu'à environ 2 700 tokens d'entrée.

  La story F ne transmet ni `-b` ni `-ub`, et `judges.yaml` n'a pas de clé pour le faire. **Options :**
  - **A** : ajouter à la story F une clé de juge (par exemple `ubatch`, entrée dans `config_hash`), qui donnerait `-b` et `-ub`, puis noter d1-2B ;
  - **B** : passer toujours `-b <ctx> -ub <ctx>`. C'est plus simple, mais la mémoire de tous les juges `llamacpp` augmente ;
  - **C** : écarter d1-2B. d1-3B, de la même famille, n'est pas admissible.

  **Décision d'Anaël (2026-12-15) : C**, d1-2B écarté. Recommandation d'origine : **C** pour la piste. Les autres modèles montrent qu'un modèle de cette taille ne passera pas le seuil. **A** si l'on veut tout de même la note de d1-2B, pour une petite story. Les dossiers de jugement vides de cet échec ont été mis de côté hors de la campagne, sous `review/essai-decision-2-5b/judgment-echec-ubatch/` (sous `data/`), pour ne pas bloquer une reprise après une correction.
- **Modèles rechargés dans Ollama par une autre application.** Avant chaque mesure et chaque jugement, `qwen2.5:1.5b`, `granite4:350m`, `nomic-embed-text` ou `lfm3:1.7b-q4_K_M` étaient chargés : ils ont été déchargés par `keep_alive: 0` : une fois avant les mesures retenues, 20 fois pendant les jugements. Ils revenaient en 1 à 2 s. Le contrôle de `/api/ps` du banc a donc refusé `judge` 13 fois pour `kev-4b-q8` avant un lancement réussi au 14e essai, d'où la boucle de relance de `juger.py`. Le jugement lui-même n'en dépend pas, mais un modèle rechargé pendant un jugement partage la carte.
- **Première passe technique écartée.** Le premier lanceur lisait la mémoire de la carte après le chargement du modèle : la différence avec le pic ne disait rien. Il a été arrêté et relancé avec un relevé avant le lancement. Les latences de la passe écartée étaient du même ordre.
- Rejeu de stabilité (`<id>-replay`) : non lancé, sans objet pour des juges non admissibles.

## Fichiers

- `gpu-*.json`, `cpu-*.json` : résumés par modèle et par passe, sans contenu de réponse (`ollama_ps` porte ici la lecture de `/props`).
- `lanceur.json` : pour chaque passe et chaque sonde, chargement, mémoire de la carte avant et après, sonde `/v1/systemone`, sondes longues et modèles qu'Ollama avait rechargés en fin de passe.
- `note-juges.json` : justesse équilibrée, AUC et Brier des quatre juges notés.
- `essai_decision.py`, `essai_llamacpp.py`, `juger.py`, `note_juge.py` : scripts de mesure, lanceur détaché, boucle de jugement et mesures de séparation. Ils écrivent sous `data/quality_bench/review/essai-decision-2-5b/`.
