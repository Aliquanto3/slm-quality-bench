# Exploitation de llama.cpp (builds, modèles, essais)

Dernière mise à jour : 2026-12-09 (story 3.5). Aucun binaire ni source tiers dans le dépôt : tout vit sous `C:\tools\`. `llama-server` se lance en processus détaché (`Start-Process`, journal sous `data/`), jamais au premier plan du shell de Claude Code, un seul à la fois (`machine.lock`).

## Builds disponibles

| Build | Dossier | `llama-server --version` | Modèles |
|---|---|---|---|
| Amont b13097 | `C:\tools\llama-b13097` | `version: 1.1.1-dev (build 13097, commit 99cb21352)`, Clang 22.1.8 | Bonsai 2 (PQ2_0, tenseurs Q2_0), Inkling 2 Mini, tous les GGUF d'architectures amont |
| Fork OVHcloud | `C:\tools\llama-ovh-7c8d1e7` | `version: 0.5.0-dev (build 10, commit 7c8d1e7d9)`, MSVC 19.44, CUDA | Olala (architecture `olala`) ; seul build essayé pour elle (fork requis selon OVHcloud) |

Le fork PrismML n'est pas compilé : l'amont b13097 charge Bonsai 2 (voir les essais). L'amont b13097 est téléchargé en binaire officiel, il n'est pas compilé ici.

## Compiler le fork OVHcloud

- Dépôt : `https://github.com/OVHai-LLM/llama.cpp`, branche par défaut `main`, commit épinglé `7c8d1e7d9b1fa76ec29b5cbe11db19c360a6007a` (2026-12-01, fusion de la PR #12 `cuda-mamba3-smem-limit`).
- Sources hors dépôt : `C:\tools\src\llama-ovh`. Prérequis : CUDA 13.5, VS 2022 Build Tools (MSVC 14.44), cmake 4.4.4, ninja. GPU RTX 3050 (architecture CUDA 86).
- Script `C:\tools\src\build-ovh.cmd`, lancé en processus détaché :

```bat
call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
set PATH=C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.5\bin;%PATH%
cd /d C:\tools\src\llama-ovh
cmake -S . -B build -G Ninja -DGGML_CUDA=ON -DLLAMA_CURL=OFF -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=86
cmake --build build --target llama-server -j 4
```

Préalable : `git clone https://github.com/OVHai-LLM/llama.cpp.git C:\tools\src\llama-ovh`, puis `git checkout 7c8d1e7d9b1fa76ec29b5cbe11db19c360a6007a`.
- Durée constatée : environ 9 minutes (356 étapes, `-j 4`, première compilation), sans échec. Avertissements MSVC sans conséquence ; message « OpenSSL not found » attendu (pas de HTTPS).
- Installation : copie de `build\bin\*` (`llama-server.exe` et les DLL `ggml*.dll`, `llama*.dll`, `mtmd.dll`) dans `C:\tools\llama-ovh-7c8d1e7`. Le runtime CUDA (`cudart` 13.5) doit être dans le `PATH` (le Toolkit l'y met).
- Journaux de la compilation et de l'essai : `data/quality_bench/review/build-ovh-20261209/` (hors dépôt).

## Essais de chargement (2026-12-09)

Aucun contenu de réponse n'est consigné.

- **Bonsai 2 2B, amont b13097** : `Ternary-Bonsai-2-2B-Q2_0.gguf` (`prism-ml/Ternary-Bonsai-2-2B-gguf`, sha256 `C2893FA6…0650`) chargé par `llama-server` b13097 : `/health` ok, réponse cohérente, environ 220 tokens/s. Le fork PrismML est donc inutile pour ce fichier. Commande :
  `llama-server -m <gguf> -c 4096 -ngl 99 --host 127.0.0.1 --port 8099 --reasoning-format deepseek`, puis une requête `POST /v1/chat/completions` (`temperature` 0, `seed` 1, `max_tokens` 200). Essai de fumée, hors arguments d'AD-19 (`--parallel 1`, `--jinja`) : VRAM non relevée.
- **Olala v1.0 mini 7A1B Q5_K_M, fork OVHcloud 7c8d1e7** : fichier `Olala-v1.0-mini-7A1B-q5_k_m.gguf` (5,99 Go, `OVHaiLLM/Olala-v1.0-mini-7A1B-GGUF`) sous `data/quality_bench/sources/gguf/olala/`.
  - Premier essai, hors arguments d'AD-19 : `llama-server -m <gguf> -c 4096 -ngl 99 --host 127.0.0.1 --port 8099` (4 slots par défaut). `/health` = `{"status":"ok"}` ; 37/37 couches sur GPU (couche de sortie et 35 couches répétées) ; tampon modèle CUDA 5554 MiB, cache KV 168 MiB, état récurrent 239 MiB, calcul 44 MiB ; VRAM utilisée 6135 MiB sur 8192. `-lv 4` est nécessaire pour voir les lignes de déchargement dans le journal.
  - Essai de revue, arguments d'AD-19 : `llama-server -m <gguf> -c <palier> -ngl 99 --parallel 1 --jinja --reasoning-format deepseek --host 127.0.0.1 --port 8099`, un palier à la fois, sans requête de chat. VRAM utilisée avant chargement : 4 MiB sur 8192 aux deux paliers (`nvidia-smi`, aucun autre modèle chargé).

    | Palier `-c` | `/health` | `n_ctx` (`/props`) | VRAM utilisée après chargement | VRAM libre restante | Règle ≥ 1 Gio libre |
    |---|---|---|---|---|---|
    | 8 192 | ok | 8192 | 6123 MiB | 2069 MiB | respectée |
    | 16 384 | ok | 16384 | 6467 MiB | 1725 MiB | respectée, avec réserve |

    Réserve : au palier 16 384 (et au premier essai), le journal avertit `common_fit_params: failed to fit params to free device memory` : l'estimation de llama.cpp dépasse la mémoire libre moins sa marge, alors que la mesure au repos laisse 1725 MiB. Le pic pendant une génération n'est pas mesuré ; le relever avec `status` à la première campagne. Serveurs arrêtés par PID après chaque palier (VRAM revenue à 4 MiB).
- Olala sous l'amont b13097 : non essayé (OVHcloud indique que le fork est requis).

## Essais de chargement (2026-12-10, revue de la story 5.3)

Aucun contenu de réponse n'est consigné ; aucune requête de chat. Arguments d'AD-19 plus ceux des campagnes : `llama-server -m <gguf> -c <palier> -ngl 99 --parallel 1 --jinja --reasoning-format deepseek --host 127.0.0.1 --port <port> -lv 4` (lancés sans `--cache-ram 0`, ajouté ensuite par la story 5.5 : les lancements du banc et les essais futurs l'incluent, après `--reasoning-format deepseek`), un palier à la fois, serveur arrêté après chaque palier. VRAM utilisée avant chargement : 2 MiB sur 8192 (`nvidia-smi`). Journaux hors dépôt (`data/quality_bench/review/essais-5.3/`).

| Modèle, build | `build_info` (`/props`) | Couches GPU | Types des poids | VRAM utilisée 8 192 / 16 384 / 32 768 | Libre à 32 768 | Gabarit |
|---|---|---|---|---|---|---|
| Bonsai 2 4B Q2_0, amont b13097 | `b13097-99cb21352` | 33/33 | `q2_0` (201 tenseurs) et `f32` | 1634 / 1898 / 2426 MiB | 5766 MiB | lit `enable_thinking`, pas `reasoning_effort` |
| Bonsai 2 9B Q2_0, amont b13097 | `b13097-99cb21352` | 33/33 | `q2_0` (202 tenseurs) et `f32` | 2738 / 3002 / 3530 MiB | 4662 MiB | lit `enable_thinking`, pas `reasoning_effort` |
| Olala v1.0 mini 7A1B Q5_K_M, fork OVHcloud b10 | `b10-7c8d1e7d9` | 37/37 | `q5_K`, `q6_K`, `q8_0`, `bf16`, `f32` | 6120 / 6464 / 7152 MiB | 1040 MiB | lit `reasoning_effort`, pas `enable_thinking` |

- `--version` : amont `1.1.1-dev (build 13097, commit 99cb21352)` ; fork OVHcloud `0.5.0-dev (build 10, commit 7c8d1e7d9)`. Le client compare le premier segment de `build_info` au build de la campagne : versions servies `mainline-b13097` et `ovh-b10`, comme attendu.
- Bonsai 2 : les tenseurs sont du type `q2_0` (pas PQ2_0, type 142, trouvé le 2026-10-29 par Ollama) ; le fork PrismML n'est pas requis pour ces fichiers. Une réponse sensée n'a été vérifiée que pour le 2B (2026-12-09) : pour le 4B et le 9B, la regarder sur les premières lignes de la campagne (le format Q2_0 sans runtime de Hadamard donnerait du charabia sans erreur).
- Olala : `common_fit_params: failed to fit params to free device memory: n_gpu_layers already set by user to 99, abort` aux paliers 16 384 et 32 768. C'est l'estimation de llama.cpp (avec sa propre marge) qui renonce à ajuster `-ngl` fixé par le banc, pas un débordement mesuré : les 37 couches sont sur le GPU. À 32 768, la règle ≥ 1 Gio libre tient de 16 MiB (1040 MiB libres). Le cache KV et le tampon de calcul sont réservés au chargement par llama.cpp, la mesure au repos est donc proche de la pointe ; un autre programme qui prend de la VRAM au lancement suffit à passer sous la règle.
- Inkling 2 Mini : non essayé (téléchargement en cours).

## État de la PR #32704 (Inkling 2 Mini)

`ggml-org/llama.cpp#32704` (https://github.com/ggml-org/llama.cpp/pull/32704) est fusionnée (2026-11-21, commit de fusion `690b87d88151`) ; b13097 (2026-12-09, commit `99cb21352`) en descend : https://github.com/ggml-org/llama.cpp/compare/690b87d88151...b13097 rend `ahead`, 486 commits d'avance, 0 de retard (relu le 2026-12-09). Aucune compilation à part : Inkling se charge avec l'amont b13097. Son GGUF n'a pas été téléchargé ici.

## À vérifier avant chaque campagne

1. [x] Charger sous b13097 `/health` ok, `/props`, couches GPU et VRAM pour Bonsai 2 4B et 9B : fait le 2026-12-10 (section ci-dessus). Reste à regarder une réponse du 4B et du 9B sur les premières lignes.
2. Charger Inkling 2 Mini en IQ4_NL sous b13097 (non essayé) ; vérifier la VRAM avec le contexte de la campagne, que le gabarit ne lit pas `enable_thinking` (sinon le préflight refuse `think: null`) et le sha256 du fichier local. Décider les options (`--n-cpu-moe`…) avant d'écrire sa campagne, à part (décision du 2026-12-10 : `admission-llamacpp-amont-20261210` ne compte que les trois Bonsai 2) : `extra_args` et `ngl` entrent dans `generation_hash`, les changer ensuite bloque la reprise.
3. [x] Refaire l'essai Olala si le fork ou le contexte (`-c`) change ; relever `--version` de chaque build et le consigner dans le manifeste de campagne (`backend_version`, story 3.6) : fait le 2026-12-10 aux paliers 8 192, 16 384 et 32 768 (section ci-dessus). Au lancement, VRAM utilisée à vide de quelques MiB seulement : sinon le palier 32 768 passe sous 1 Gio libre.
4. Un seul serveur à la fois, aucun téléchargement pendant la campagne.
5. Fixer l'échantillonnage dans `generation.llamacpp.sampling` (AD-19) : les défauts de `llama-server` diffèrent de ceux d'Ollama.
6. Juge de décision servi par llama-server (`server: llamacpp` dans `judges.yaml`, le banc lance et arrête le serveur lui-même) : voir `docs/spec/juge-et-calibration.md`, section « Juge local servi par `llama-server` ».
