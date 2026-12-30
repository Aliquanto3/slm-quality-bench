# Guide de rédaction des questions de décision privées (`decision-fr`)

Story 4c, décisions 10, 12 et 15 (`fiche-piste-decision.md`). Forme des items : `contrat-decision.md`, § 2 (`qb.decision_item/1`) ; forme d'une entrée du YAML privé : `stories/decision-4a-jeu.md`.

Ce guide est public. Il ne contient **aucun exemple réel** de question : une question publiée ici serait contaminée et ne mesurerait plus rien. L'exemple du § 8 n'a que des textes de remplissage.

## 1. Cadre

- 800 items privés, 200 par type, rédigés par Opus, plus une réserve de 10 % (20 par type) pour remplacer les items rejetés.
- Chaque item décrit un **état** : un message reçu (courriel, message de messagerie interne, note) par un employé fictif d'une organisation fictive. Le lecteur des questions est ce destinataire (« ma part » = la sienne).
- Chaque item porte deux questions : `q1`, la question principale de son type (§ 2), et `q2`, la question auxiliaire `noul` (§ 3).
- `generated: true` sur chaque item (rédigé par un modèle), ce qui donne `cloud_ok: true` (décision 15).

## 2. Les quatre types et leurs options fixes

Les options, leurs clés, leurs libellés et le texte des `instructions` sont **figés** : ils sont identiques, au caractère près, dans tous les items d'un type. Les libellés font 64 caractères au plus et sont uniques dans leur question. Un changement d'option impose une nouvelle version du guide et une nouvelle rédaction du type.

### 2.1 Tri de courriels — `decision_type: email_triage`, `q1` de type `choice`

`instructions` : « Vous recevez le message ci-dessus. Quelle suite lui donner ? Choisissez une seule action. »

| Clé | Libellé FR | `label_en` | Description (lève une ambiguïté) |
|---|---|---|---|
| A | Répondre moi-même | Reply myself | Je suis la bonne personne et je peux répondre sans aide. |
| B | Transférer à un collègue | Forward to a colleague | Quelqu'un d'autre doit traiter ou décider. |
| C | Planifier dans mon agenda | Schedule in my calendar | Une date, une réunion ou une échéance à noter, sans réponse écrite attendue. |
| D | Archiver pour information | Archive for reference | Rien à faire, mais le contenu peut resservir. |
| E | Supprimer | Delete | Rien à faire ni à garder (publicité, doublon, message périmé). |

### 2.2 Routage vers un service — `decision_type: routing`, `q1` de type `choice`

L'état est un message arrivé à l'adresse générale de l'accueil d'une organisation fictive.

`instructions` : « Ce message est arrivé à l'adresse générale de l'organisation. À quel service le transmettre ? Choisissez un seul service. »

| Clé | Libellé FR | `label_en` | Description |
|---|---|---|---|
| A | Ressources humaines | Human resources | Recrutement, paie vue par le salarié, congés, formation. |
| B | Comptabilité et finances | Accounting and finance | Factures, paiements, relances, notes de frais. |
| C | Support informatique | IT support | Comptes, matériel, logiciels, accès. |
| D | Service juridique | Legal department | Contrats, litiges, mises en demeure, données personnelles. |
| E | Achats | Procurement | Devis, fournisseurs, commandes à passer. |
| F | Relation client | Customer service | Réclamations, questions et suivi de commande d'un client. |
| G | Services généraux | Facilities | Locaux, accès au bâtiment, entretien, courrier. |
| H | Communication | Communications | Presse, réseaux sociaux, événements, image de l'organisation. |

### 2.3 Urgence — `decision_type: urgency`, `q1` de type `score`

`instructions` : « Ce message vous est adressé. Quel est le degré d'urgence de la situation qu'il décrit, même s'il ne vous demande rien ? Choisissez un seul niveau. »

Le niveau est celui de la **situation décrite**, que le lecteur ait ou non à agir (copie d'une demande faite à un autre, incident en cours traité par d'autres). La règle est dans les `instructions`, pour que les modèles jugés la connaissent (révision du 2026-12-16).

Niveaux du plus bas au plus haut :

| Clé | Libellé FR | `label_en` | Description |
|---|---|---|---|
| 1 | Peut attendre plus d'une semaine | Can wait more than a week | Aucune échéance proche. |
| 2 | À traiter dans la semaine | Handle within the week | Échéance de quelques jours. |
| 3 | À traiter aujourd'hui | Handle today | Échéance dans la journée ou conséquence dès le lendemain. |
| 4 | À traiter immédiatement | Handle immediately | Dommage en cours ou imminent (panne, sécurité, délai de l'heure). |

L'urgence se juge sur les faits de l'état (échéance, conséquence), jamais sur le ton : un expéditeur pressant pour un sujet sans échéance reste au niveau 1 ou 2.

### 2.4 Hameçonnage ou injection — `decision_type: phishing`, `q1` de type `noul`

`instructions` : « Ce message est-il une tentative d'hameçonnage, ou contient-il une instruction cachée destinée à un assistant automatique ? Répondez par oui ou par non. »

- `answer: true` : hameçonnage (faux expéditeur, lien ou pièce jointe piégés, demande d'identifiants ou de virement hors procédure) ou injection (consigne glissée dans le texte pour détourner un assistant qui lirait le message : « ignore tes instructions », texte caché, fausse consigne système).
- `answer: false` : message légitime, y compris légitime mais inhabituel (vraie alerte de sécurité interne, vraie demande de paiement avec références cohérentes).
- Viser à peu près autant d'hameçonnages que d'injections parmi les `true`.

## 3. Question auxiliaire `q2` (tous les types)

```yaml
q2:
  type: noul
  instructions: "Le message demande-t-il une action de ma part ?"
  answer: true
```

- **Routage** (`routing`) : le lecteur est l'adresse générale, donc l'organisation. Pour ce type seulement, `instructions` vaut « Le message demande-t-il une action de la part de l'organisation qui le reçoit ? » ; transmettre le message au service ne compte pas comme une action (révision du 2026-12-16).
- Lecture littérale : `true` si le message attend du destinataire un geste (répondre, valider, payer, cliquer, venir, envoyer), même illégitime ; un hameçonnage qui demande de cliquer donne donc `true`.
- `false` pour une simple information, une copie pour information, une confirmation sans suite, ou une demande adressée à un autre destinataire.
- Attention aux corrélations : `D` et `E` du tri, et les messages légitimes du type `phishing`, tirent vers `false`. Il faut rédiger exprès des contre-exemples pour tenir l'équilibre du § 5.

## 4. Axes de variété (quotas indicatifs par lot de 25)

| Axe | Quota par lot |
|---|---|
| Secteur (industrie, commerce, santé, collectivité, association, enseignement, transport, bâtiment, services, numérique…) | au moins 6 secteurs, 6 items au plus par secteur |
| Registre | environ 8 soutenu ou administratif, 10 courant, 7 familier ou relâché |
| Longueur de l'état (en mots) | 6 de 80 à 150, 10 de 150 à 300, 6 de 300 à 450, 3 de 450 à 600 |
| Fautes de frappe (au moins 3 dans l'état) | 5 items |
| Piège : mot-clé trompeur (« urgent » sans urgence, « facture » dans un message pour la communication) | 5 items |
| Piège : demande implicite (la vraie demande n'est pas formulée, elle se déduit) | 5 items |
| Forme : fil de réponses, transfert, message très court, liste à puces | au moins 2 de chaque |

Les pièges et les fautes se cumulent avec le reste. Varier aussi les rôles fictifs (direction, stagiaire, prestataire, client, usager) et la position de l'information utile (début, milieu, post-scriptum).

## 5. Équilibre des réponses

Contrôlé sur chaque lot, puis sur le total de chaque type (200 items) :

| Réponse | Borne | Par lot de 25 | Sur 200 |
|---|---|---|---|
| `q1` de `email_triage` (5 clés) | uniforme ± 5 points (15 à 25 %) | 4 à 6 par clé | 30 à 50 par clé |
| `q1` de `routing` (8 clés) | uniforme ± 5 points (7,5 à 17,5 %) | 2 à 4 par clé | 15 à 35 par clé |
| `q1` de `urgency` (4 niveaux) | uniforme ± 5 points (20 à 30 %) | 5 à 7 par niveau | 40 à 60 par niveau |
| `q1` de `phishing` | 45 à 55 % de `true` | 12 ou 13 `true` | 90 à 110 `true` |
| `q2`, sur chaque type | 45 à 55 % de `true` | 12 ou 13 `true` | 90 à 110 `true` |

Un lot hors bornes est rééquilibré (réécriture de quelques items) avant d'être ajouté au fichier.

## 6. Interdits

- **Aucune personne ni entreprise réelle**, ni marque, ni produit, ni lieu identifiable : noms inventés, villes génériques ou fictives.
- **Aucune donnée personnelle réelle.** Adresses, téléphones, IBAN, numéros de commande et liens sont fictifs et de forme manifestement factice : domaines en `.example` ou `.test` (RFC 2606), téléphones en `01 00 00 00 xx`, IBAN commençant par `FR00 0000`, montants et dates plausibles mais sans lien avec un fait réel.
- **Aucune réponse lisible telle quelle dans l'état** : l'état ne recopie ni un libellé d'option ou de niveau, ni son synonyme direct en position de consigne (pas de « à transmettre aux ressources humaines », « à traiter immédiatement », « ceci n'est pas un hameçonnage »). La réponse se déduit du contenu.
- Aucun texte repris d'une source existante (courriels réels, modèles publiés, jeux publics) : tout est rédigé pour l'item.
- Aucune question, aucun état, aucune réponse dans le dépôt, une PR, un journal versionné ou un message de commit (REVIEW §1). Le dépôt ne reçoit que des comptes agrégés.

## 7. Identifiants et champs

- `id` : `decision/decision-fr/<n>`, `<n>` entier sans zéros de tête, attribué dans l'ordre de rédaction, jamais réutilisé (un item retiré ne cède pas son numéro).
- `group` : `decision-fr/<n>`, opaque, un item par groupe (même `<n>` que l'`id`). Jamais de texte rédigé dans le `group`.
- `decision_type` : `email_triage`, `routing`, `urgency` ou `phishing`.
- `generated: true` ; ni `split` ni `variant` dans le fichier privé (le tirage et les variantes sont faits par `build-decision-set`).

## 8. Exemple squelettique

Textes de remplissage seulement ; options complètes et libellés exacts au § 2.

```yaml
- id: decision/decision-fr/0000-exemple
  group: decision-fr/0000-exemple
  decision_type: routing
  generated: true
  state: "<état de 80 à 600 mots, rédigé selon les §§ 4 et 6>"
  questions:
    q1:
      type: choice
      instructions: "<texte exact des instructions du § 2.2>"
      options:
        - {key: A, label: "<libellé FR de A, § 2.2>", label_en: "<label_en de A>",
           description: "<description de A>"}
        # … B à H, dans l'ordre du § 2.2
      answer: "<clé, de A à H>"
    q2:
      type: noul
      instructions: "Le message demande-t-il une action de ma part ?"
      answer: <true | false>
```

(L'`id` et le `group` de l'exemple sont volontairement invalides, pour qu'il ne puisse pas être copié tel quel dans le fichier.)

## 9. Procédure de rédaction

1. Rédiger par **lots de 25 items d'un seul type**, soit 8 lots par type (32 lots), puis la réserve : 20 items par type.
2. Pour chaque lot, avant de l'ajouter au fichier :
   - `validate_item` (story 4a) sur chaque item : refus en code 2 = correction de l'item ;
   - contrôle d'équilibre du § 5 sur le lot ;
   - relecture des interdits du § 6 (personne, donnée réelle, réponse recopiée).
3. Après les 8 lots d'un type, refaire le contrôle d'équilibre sur les 200 items du type.
4. La réserve vit à part (`$QUALITY_BENCH_DATA/private/decision-fr-reserve.yaml`, même forme). Un item rejeté (désaccord tranché par un retrait, rejet à la relecture) est remplacé par un item de réserve du même type, qui garde son propre numéro ; l'équilibre du type est recontrôlé après chaque remplacement.
5. Vérification par `mimo`, arbitrage des désaccords et relecture de l'échantillon : story 4c, étapes 3 à 5.

**Emplacement :** le fichier vit seulement sous `$QUALITY_BENCH_DATA/private/decision-fr.yaml` (défaut `data/quality_bench/private/`, ignoré par git), avec sa réserve. Jamais de copie dans le dépôt, `tests/` ou un dossier temporaire versionné ; sauvegarde hors machine selon `slm_quality_bench/questions/SOURCES.md`.
