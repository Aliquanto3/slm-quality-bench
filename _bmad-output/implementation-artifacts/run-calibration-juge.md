# Run — calibration du juge renforcée (epic 11)

Fichier compagnon de `run-autonome.md`, qui reste à la piste décision (epics 7 à 10) : les deux runs avancent en parallèle sans toucher les mêmes fichiers. Cadrage : [`docs/spec/fiche-calibration-renforcee.md`](../../docs/spec/fiche-calibration-renforcee.md), validé par Anaël le 2026-12-20.

## Périmètre

| Périmètre | Epics | Note |
|---|---|---|
| Dans le run | Epics 11 à 11 | calibration du juge : tirage stratifié, plusieurs annotateurs, rejeux, rapport enrichi |
| Hors run | Epics 7 à 10 | piste décision, dans `run-autonome.md` |

Au plus 2 stories en développement à la fois.

## Sprint 1 — Calibration renforcée

| Vague | Stories en parallèle | Après |
|---|---|---|
| V0 | 11.1 · 11.3 | — |
| V1 | 11.2 ★ | 11.2 ← 11.1 |
| V2 | 11.4 | 11.4 ← 11.2 |

## Règles du run

- Seuils inchangés (`--min-agreement 0.95`, `--max-qwen-bias 0.05`) ; aucun nouveau seuil proposé.
- Aucune étiquette posée par un agent ; fichiers d'étiquetage sous `data/`, jamais commités.
- Rejeux autorisés par Anaël le 2026-12-20 : `opus-replay` (`--max-cost-usd 10`, relevé par Anaël le 2026-12-20 : l'estimation d'un lot Opus de 100 vaut 8,36 $) et `gemini-decision-replay` (`--max-cost-usd 0.10`) sur `pilot-20261017`, en processus détaché.
- Annotateurs pseudonymes `A1` (Anaël), `A2`, `A3` ; correspondance tenue par Anaël hors des fichiers.

## Journal

- 2026-12-20 10:41 · — · décision · Anaël valide la fiche et les six recommandations (tirage unique de 60, majorité humaine, mesures pondérées par strate, pseudonymes, page HTML, rejeux plafonnés) · —
- 2026-12-20 10:46 · 11.3 · dev · gemini-decision-replay (alias YAML) commité, tests ciblés verts (268) · 432704f
- 2026-12-20 10:46 · 11.1 · dev · lancé (Sonnet, worktree slm-qb-11-1) · —
- 2026-12-20 10:46 · — · blocked · opus-replay arrêté avant tout envoi : plafond 4 $ < estimation d'un lot de 100 (8,36 $, sorties comptées au plafond de 8192 tokens) ; 0 $ dépensés ; plafond ~10 $ (dépense réelle attendue ~2,80 $) à faire valider par Anaël · —
- 2026-12-20 10:54 · 11.3 · second-avis · 2 low (1 corrigé : test sur le gabarit gemini) · eecff0c
- 2026-12-20 10:54 · 11.3 · review · Sonnet, aucun constat Important ; note sur le plafond d'un lot Opus dans SOURCES.md ; PR #100 · 5dd4366
- 2026-12-20 10:54 · — · décision · Anaël : « Oui, plafond 10 $ » ; opus-replay relancé à 10:53 (--max-cost-usd 10), 1er lot soumis · —
- 2026-12-20 10:54 · 11.1 · dev · fini, 34 tests nouveaux, tests ciblés verts · 2b624cf
- 2026-12-20 10:54 · 11.1 · second-avis · 1 medium (tailles de strate après exclusion seulement, pondération 11.4 impossible), 4 low ; revue Opus lancée · 2b624cf
- 2026-12-20 11:00 · — · fusion · PR #99 cadrage fusionnée (CI verte), MERGED vérifié · 5bc96f3
- 2026-12-20 11:00 · 11.1 · review · Opus passe 1 : medium (population de strate avant exclusion) et low (juges qui restreignent) corrigés, vérifiés par l'orchestrateur ; 1 low reporté à 11.2, 1 rejeté ; PR #101 · ae4fa4e
- 2026-12-20 11:00 · 11.2 · dev · lancé (Sonnet), empilé sur 11.1 · —
- 2026-12-20 11:02 · 11.3 · fusion · PR #100 fusionnée (CI verte), MERGED vérifié · 41629d7
- 2026-12-20 11:02 · 11.3 · dev · gemini-decision-replay lancé sur pilot-20261017 (plafond 0,10 $) : 875 lignes, 0 erreur, 0,0189 $ ; manifeste comparable ; 0 verdict inversé sur 875 · —
- 2026-12-20 11:26 · 11.1 · fusion · PR #101 fusionnée après fusion de main dans la branche (conflit de doc résolu, CI verte), MERGED vérifié · 9538b7c
- 2026-12-20 11:26 · 11.2 · dev · fini, tests ciblés verts (363) · 6f6111c
- 2026-12-20 11:26 · 11.2 · second-avis · 2 medium (consigne qui fait remettre le .jsonl et ses clés = fuite du modèle ; export sans identité), 3 low ; revue Opus lancée · 6f6111c
- 2026-12-20 11:26 · — · report · opus-replay arrêté au plafond par lancement après 500/875 (1,78 $ réels, lots 0,27 à 0,52 $) ; repris avec le même plafond, total attendu ~3,3 $ · —
- 2026-12-20 11:43 · — · décision · opus-replay terminé : 875 lignes, 0 erreur, 2,77 $ au total (1,78 + 0,99) ; 9 verdicts inversés sur 875 (7 vrai→faux, 2 faux→vrai) ; haiku 3/875, gemini 0/875 · —
- 2026-12-20 11:43 · 11.2 · review · Opus passe 1 : 2 medium (fuite par le .jsonl remis, export sans identité) et 2 low corrigés ; passe 2 sans constat ; PR #102 · f6a27c4
- 2026-12-20 11:43 · 11.2 · dev · essai manuel de la page sur une copie du pilote (hors data/) : tirage 30/30 (Qwen 15/15 par strate), étiquetage de 2 items d'essai, rechargement conservé, export avec en-tête, import refusé sous un autre annotateur, réimport sans effet, labels.jsonl intact ; fichiers d'essai supprimés · —
- 2026-12-20 11:43 · 11.4 · dev · lancé (Sonnet), empilé sur 11.2 · —
- 2026-12-20 12:07 · 11.2 · fusion · PR #102 fusionnée par erreur avec la CI rouge (test_json_dumps_only_in_canonical : json.dumps dans labeling_page.py) ; la commande de fusion n'était pas conditionnée au résultat de la CI · 54cc6e6
- 2026-12-20 12:07 · 11.2 · CI · rouge sur main ; correctif PR #103 (canonical_bytes, 2 tests réalignés), test_package vert en local · —
- 2026-12-20 12:07 · 11.4 · dev · fini, tests ciblés verts (387) ; répartition des critères : contenu 227, comptage 84, forme 55, interdit 50, registre 2 · 33cdc6f
- 2026-12-20 12:07 · 11.4 · second-avis · 1 high hérité (le json.dumps de la 11.2), 1 medium (W_s recalculés sans contrôle face au manifeste), 2 low ; revue Opus lancée · 33cdc6f
- 2026-12-20 12:21 · 11.2 · fusion · PR #103 (correctif json canonique) fusionnée après CI verte vérifiée, main réparée · 3853f0a
- 2026-12-20 12:21 · 11.2 · attente humaine · fichiers d'étiquetage prêts sur pilot-20261017 : lot-a, graine 20261220, 60 critères (faux 30 dont Qwen 15, vrais 30 dont Qwen 15), pages A1, A2, A3 contrôlées (aucune clé, aucun juge, aucun autre annotateur) ; à remettre par Anaël · —
- 2026-12-20 12:24 · 11.4 · review · Opus passe 1 : medium (tailles de strate comparées aux manifestes) et 3 low corrigés · cab3f66
- 2026-12-20 12:24 · 11.4 · review · essai sur le vrai pilote (rapport régénéré sous data/) : IC pondérés par percentiles bootstrap de largeur nulle si strate unanime (opus TNR 100 % [100 ; 100]) ; passe 2 demandée (Wilson à n efficace) · cab3f66
- 2026-12-20 12:45 · 11.4 · review · Opus passe 2 : IC pondérés en Wilson à effectif efficace ; vérifié sur le vrai pilote (TNR pondéré opus [75,8 ; 100]) ; proposition inchangée (admissibles mimo, opus) · 8476aa5
- 2026-12-20 12:45 · 11.4 · fusion · PR #104 fusionnée après CI verte vérifiée, MERGED vérifié · 630b02c
- 2026-12-20 12:45 · — · décision · epic 11 terminé : 4 stories fusionnées (PR #100, #101, #102 + correctif #103, #104) ; reste l'étiquetage humain de lot-a (A1, A2, A3), puis l'ajout à labels.jsonl et la régénération du rapport · —
