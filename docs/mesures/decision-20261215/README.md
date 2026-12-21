# Essai des modèles de décision sur la tour (2026-12-15)

Story 2 de la piste décision ([`fiche-piste-decision.md`](../../spec/fiche-piste-decision.md)). Trois modèles de décision de moins de 1 B paramètres, servis par Ollama sur `/v1/systemone`, sont mesurés sur la tour puis passés comme juges sur les 100 étiquettes humaines du pilote. Aucune question du banc ni aucune réponse de modèle ne figure ici : seulement des agrégats.

## Conclusion

- **Les trois modèles tiennent sans peine dans le cadre bureautique.** Ils occupent 0,7 à 2,6 Gio sur la carte, sans débordement, et répondent en 17 à 97 ms (p50) pour une requête de 1 à 4 questions. Sur processeur seul, carte masquée, ils restent sous 0,7 s (p50) et sous 2,8 Gio de RAM.
- **Le contrat est tenu.** 360 requêtes sur 360 sont conformes au contrat réel (`answers` indexé par nom, `noul` dans [0, 1], `usage.input_tokens` et `output_tokens`). Le juge corrigé à la story 1 a jugé le pilote entier (875 critères) sans aucune erreur.
- **Comme juges en français, ils font à peine mieux que le hasard.** Accord de 62 à 79 %, sous les 88 % d'un juge qui répondrait toujours « vrai », et loin du seuil de 95 %. Leur capacité à séparer le vrai du faux (AUC) va de 0,41 à 0,61, où 0,5 est le hasard ; avec 12 étiquettes fausses, l'intervalle de confiance de chaque AUC (environ ± 0,16) contient 0,5. Aucun des trois n'est admissible ; `opus` et `mimo` restent les seuls juges admissibles.
- **Les modèles de 3 et 4 B n'ont pas pu être essayés.** Voir « Ce qui n'a pas été mesuré ».

## Machine et protocole

- Tour : RTX 3050 8 Go, 32 Go de RAM, Windows 11, Ollama 0.40.21.
- Modèles, tous tirés de la bibliothèque d'Ollama (empreinte du GGUF dans `judges.yaml`) :

| Juge | Tag Ollama | Taille | Licence | Français |
|---|---|---|---|---|
| `laya-ml` | `laya:322m-multilingual-bf16` | 322 M | Apache-2.0 | déclaré par la fiche Hugging Face, pas par la page Ollama |
| `d1-omni` | `d1-omni:600m` (Q8_0) | 587 M | LFM v1.0 : plutôt destinée à un **usage personnel** (usage commercial limité pour une entité de 10 M$ de chiffre d'affaires annuel ou plus) | déclaré |
| `kev-08b` | `kev:0.8b-q8_0` | 0,8 B | Apache-2.0 | non indiqué |

- **Mesures techniques** ([`essai_decision.py`](essai_decision.py), lancé par [`essai_tour.ps1`](essai_tour.ps1) en processus détaché) :
  - 6 états synthétiques inventés en français (courriel, hameçonnage, ticket, injection de consigne…), 4 questions `noul` chacun, réponses connues ;
  - 5 tours de 12 requêtes par modèle, à 1 question et à 4 questions (4 est la taille médiane d'une génération du pilote) ;
  - mémoire du modèle lue dans `/api/ps` (`size`, `size_vram`), pic de la carte par `nvidia-smi` toutes les 200 ms, RAM disponible du poste toutes les 200 ms ;
  - passe GPU sur l'Ollama du poste ; passe processeur seul sur un second serveur Ollama (port 11435) avec `CUDA_VISIBLE_DEVICES=-1`, `OLLAMA_VULKAN=false` et `GGML_VK_VISIBLE_DEVICES=-1`. Sans les deux derniers, Ollama 0.40.21 reprend la carte par Vulkan (son journal annonçait alors « inference compute … library=Vulkan … NVIDIA GeForce RTX 3050 », contre « inference compute id=cpu library=cpu » et `size_vram` 0 avec eux) : une première passe ainsi faussée a été écartée.
- **Note de juge** : `judge --campaign pilot-20261017 --judge <id>`, puis `calibrate --min-agreement 0.95 --max-qwen-bias 0.05`. Étiquettes : 100, dont 88 vraies et 12 fausses, moitié Qwen.

## Résultats techniques

Latences en millisecondes, p50 / p95. Mémoire en Mio.

| Modèle | Passe | Mémoire du modèle | Sur la carte | Contexte chargé | 1 question | 4 questions | Conformes |
|---|---|---|---|---|---|---|---|
| laya multilingue | GPU | 699 | 100 % | 8K | 33 / 37 | 43 / 46 | 60 / 60 |
| d1-omni 600M | GPU | 2 656 | 100 % | 16K | 17 / 36 | 30 / 48 | 60 / 60 |
| kev 0,8 B | GPU | 2 506 | 100 % | 72K | 41 / 51 | 97 / 116 | 60 / 60 |
| laya multilingue | processeur | 1 114 | 0 % | 8K | 45 / 62 | 135 / 159 | 60 / 60 |
| d1-omni 600M | processeur | 2 792 | 0 % | 16K | 152 / 211 | 528 / 724 | 60 / 60 |
| kev 0,8 B | processeur | 2 523 | 0 % | 72K | 272 / 369 | 696 / 830 | 60 / 60 |

- La mémoire de d1-omni et de kev vient surtout du contexte qu'Ollama choisit par défaut (16K et 72K) : leurs poids pèsent 0,85 et 0,81 Go. Un contexte réduit les ramènerait sous 1 Gio.
- RAM disponible la plus basse pendant l'essai : 9,4 Gio (passe GPU, applications de bureau ouvertes), au-dessus du seuil de 1 Gio libre.
- Pic de la carte : 4,4 Gio au plus. La passe GPU a partagé la carte avec deux petits modèles qu'une autre application du poste avait chargés (environ 1,1 Gio) : le pic de la carte les inclut, la mémoire du modèle (`/api/ps`) non.
- Chargement : 0,7 à 6,7 s. Le fichier était souvent déjà dans le cache disque de Windows, ce qui raccourcit les chiffres du processeur.
- Jugement du pilote entier (875 critères, 198 requêtes) sur GPU : 64 s (laya), 56 s (d1-omni), 46 s (kev).

## Note de juge sur les 100 étiquettes du pilote

| Juge | Accord [IC 95 %] | Biais Qwen | Vrais acceptés | Faux refusés | Justesse équilibrée | AUC | Brier |
|---|---|---|---|---|---|---|---|
| `laya-ml` | 77 % [67,8 ; 84,2] | −2 pts | 85 % | 17 % (2 / 12) | 0,51 | 0,41 | 0,19 |
| `d1-omni` | 62 % [52,2 ; 70,9] | +4 pts | 63 % | 58 % (7 / 12) | 0,60 | 0,58 | 0,24 |
| `kev-08b` | 79 % [70,0 ; 85,8] | −2 pts | 86 % | 25 % (3 / 12) | 0,56 | 0,61 | 0,15 |
| *repères* | | | | | | | |
| `opus` | 100 % | 0 pt | 100 % | 100 % | 1,00 | — | — |
| `mimo` | 97 % | +2 pts | 100 % | 75 % | 0,88 | — | — |
| `haiku` | 90 % | +4 pts | 97 % | 42 % | 0,69 | — | — |
| toujours « vrai » | 88 % | — | 100 % | 0 % | 0,50 | 0,50 | — |

- Verdict à probabilité ≥ 0,5. Même au meilleur seuil, choisi après coup, la justesse équilibrée ne dépasse pas 0,55 (laya), 0,65 (d1-omni) et 0,64 (kev).
- Avec 12 étiquettes fausses seulement, les parts de « faux refusés » sont très incertaines. L'écart avec les juges cloud reste net.
- Sur les 24 questions synthétiques de la mesure technique, plus simples, la justesse est de 54 % (laya), 71 % (d1-omni) et 67 % (kev).
- Le biais Qwen reste dans le seuil (≤ 5 pts), mais l'accord en est trop loin pour que cela compte.

## Ce qui n'a pas été mesuré

- **d1-2B et pplx-decider-flash (4 B)** : Ollama 0.40.21 sous Windows refuse de les tirer (« this model requires MLX support, but the MLX runtime is not available »). Ils se serviraient par `llama-server` b13097 depuis les GGUF publiés sur Hugging Face, mais `judge` exige un Ollama pour un juge local (version lue par `/api/version`, contrôle de `/api/ps`).
- **d1-3B (`d1:3b-q8_0`) et kev 4 B (`kev:4b-q4_K_M`)**, retenus pour les remplacer : téléchargements interrompus à plusieurs reprises par le réseau du poste le jour de l'essai.
- **ArseneLupin v1.1** (seul modèle avec une mesure publiée en français) : absent de la bibliothèque d'Ollama, servi par son propre serveur.
- **laya** : la page d'Ollama dit le tag `322m-multilingual` « anglais seulement » dans ses notes. Les résultats ci-dessus ne permettent pas de trancher.
- Rejeu de stabilité (`<id>-replay`) : non lancé, sans objet pour des juges non admissibles.

## Fichiers

- `gpu-*.json`, `cpu-*.json` : résumés par modèle (aucun contenu de réponse). Le champ `ram_mib.runner_peak_working_set` n'est pas fiable (il retombe sur tous les processus `ollama.exe` quand aucun nouveau n'apparaît, et le pic d'un processus qui projette son fichier compte mal) ; il n'est pas utilisé ci-dessus.
- `essai_decision.py`, `essai_tour.ps1` : script de mesure et lanceur détaché. Ils écrivent sous `data/quality_bench/decision-20261215/`.
