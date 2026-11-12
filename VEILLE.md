# Veille du Desk : architecture en une page

## 1. Pipeline, de l'ingestion à la publication

```
Collecte (toutes les 3 h)        Filtre déterministe          Tri léger               Vérification + analyse          Publication
EDGAR 8-K / FWP (watchlist)  →   dédoublonnage (id, titre,  → Haiku 5.5, par lots  →  source primaire lue en entier → carte d'événement
Fed, BCE, BLS, BEA, SEC (RSS)    même société même jour),     de 40 : garder ?          Sonnet 5.5 : pourquoi ça        + mécanisme
GDELT (détection presse)         types sans valeur (sanctions, importance 0-10,         compte, pour qui, pourquoi      + chiffres vérifiés
                                 nominations mineures),       catégorie, mécanisme      maintenant ; chiffres avec      + documents
                                 watchlist, mots-clés         probable                  citation exacte
```

- **Une détection presse (GDELT) n'est jamais publiée seule.** Elle doit remonter à une source primaire : dépôt EDGAR de la même société dans les 3 jours, ou communiqué officiel. Sinon elle reste « non vérifiée », invisible dans le fil.
- **Un chiffre n'est affiché que si sa citation figure mot pour mot dans la source** et contient la valeur. Les autres sont écartés et comptés.
- **Le modèle ne produit jamais de code.**
  - Il choisit un mécanisme dans un catalogue fermé, et ses paramètres sont validés côté serveur (schéma, renvoi à des chiffres vérifiés, séries FRED autorisées).
  - Mécanismes spécialisés : sensibilité obligataire (moteur des prototypes A/B), Treasury + spread, capex contre flux de trésorerie, dilution, taux réel, révisions de données.
  - Composants universels : courbes FRED, comparaison, chronologie, scénarios, documents.
- **Budget appliqué par le Desk.** Avant chaque appel de veille, le Desk réserve le coût maximal :
  - entrée exacte (comptage de tokens) + `max_tokens` en sortie ;
  - il refuse l'appel si dépenses du mois + réservations + cet appel dépassent 30 $ ;
  - il enregistre ensuite le coût réel (lecture et écriture de cache comprises).
- **Cache systématique.** Pages et dépôts téléchargés en cache disque ; réponses des modèles en cache par empreinte (modèle + consignes + contenu) ; consignes système en cache côté API.
- **Ordonnancement.**
  - Le serveur lance la veille toutes les 3 h tant qu'il tourne ; un bouton la lance à la main.
  - Un agent macOS (launchd) peut la lancer même serveur éteint ; il ne s'installe qu'avec l'accord d'Ali.

## 2. Schéma de données (SQLite `data/veille/veille.db`, non versionné)

| Table | Contenu |
|---|---|
| `items` | Élément brut collecté : source, url, titre, résumé, publié le, collecté le, société (CIK), statut (nouveau, écarté, trié, publié, non vérifié) et motif |
| `sources` | Document primaire lu : url, éditeur, publié le, texte, empreinte |
| `events` | Événement : titre, catégorie, importance, carte (une ligne, ce qui change, pour qui, pourquoi maintenant), chiffres, mécanisme, sources, statut, horodatages (publication source, détection, mise en ligne), coût |
| chiffre vérifié (dans `events.figures`) | id, libellé, valeur, unité, période, citation exacte, source, vérifié oui/non |
| mécanisme (dans `events.mechanism`) | type du catalogue + paramètres validés |
| `llm_calls` | Chaque appel : modèle, usage (veille-tri, veille-analyse, professeur), référence (événement, conversation), tokens, coût réservé, coût réel |
| `llm_cache` | Réponses de modèle par empreinte |
| `views`, `questions`, `saved` | Mémoire : événements consultés, questions posées, recherches sauvegardées (note + état du mécanisme) |
| `feedback` | Gestes d'Ali : intéressant, sans intérêt, doublon, faux signal, « Le Desk a raté ça » (texte + lien) |
| `runs` | Chaque passage : nombres collectés, écartés, triés, publiés, coût, durée, erreurs |

## 3. Mesure de la qualité (écran « Veille »)

- **Pertinence** : part des événements publiés qu'Ali marque intéressants. Sur 7 jours, contre ceux qu'il marque sans intérêt et ceux qu'il ignore.
- **Manqués** : signalements « Le Desk a raté ça ». Pour chacun, le Desk indique si l'élément avait été collecté, puis écarté et à quelle étape. Cela sert à corriger les filtres.
- **Doublons et faux signaux** : gestes d'Ali, plus doublons détectés après coup (même société, même jour).
- **Délais** : médianes entre publication à la source et détection, puis entre détection et mise en ligne.
- **Coût** : dépense de veille du mois divisée par le nombre d'événements jugés intéressants. Coût réel par événement et par conversation.

## 4. Coût mensuel estimé (hypothèses explicites)

| Poste | Hypothèses | $/mois |
|---|---|---|
| Tri (Haiku 5.5 : 0,10 $ / 0,50 $ par million de tokens) | ~150 éléments/jour après filtre, ~25 k tokens en entrée et 6 k en sortie par jour | ≈ 0,2 |
| Analyse (Sonnet 5.5 : 2 $ / 10 $) | 8 événements/jour, ~10 k tokens en entrée (source tronquée), ~2,5 k en sortie (réflexion comprise) | ≈ 11 |
| **Veille, total** | plafond appliqué : 30 $ | **≈ 11 à 15** |
| Professeur (Opus 5.5 : 4 $ / 20 $) | ~0,10 à 0,25 $ par question selon les outils ; 8 questions/jour | ≈ 25 à 60 |
| Sources | EDGAR, RSS, GDELT, FRED : gratuits | 0 |

Le poste professeur est le plus incertain. Il est mesuré question par question. S'il dépasse ce que les 100 $ permettent, la première mesure est de baisser l'effort du professeur.

## Constats vérifiés le 12 novembre 2026

- **Clé API du Desk** : active, appels acceptés sur l'organisation `1c005222-8abd-44ee-bee0-5d834eb93a0e` (Haiku 5.5 testé). Le solde de crédits ne se lit pas avec une clé ordinaire (il faut une clé Admin ou la console). À confirmer dans la console : que les 100 $ sont bien sur cette organisation.
- **Finnhub** : non évaluable sans clé, et je ne peux pas créer de compte à la place d'Ali. Les sources publiques divergent : 60 appels/minute, actualités d'entreprise, usage non commercial. La page officielle ne détaille pas l'offre. Le connecteur reste prévu mais inactif. Si Ali crée une clé gratuite, je mesure ce qu'elle donne vraiment.
- **GDELT** : fonctionne sans clé, une requête toutes les 5 secondes au plus.
- **Flux RSS de la Fed** : fonctionne.

## État après le premier passage réel (12 novembre 2026, 18 h)

- **Ce qui tourne.**
  - Le serveur lance un passage toutes les 3 heures, et « Relancer la veille » en déclenche un à la main.
  - L'agent launchd est prêt, mais pas installé (`scripts/veille_launchd.sh install` pour l'activer).
- **Entonnoir.**
  - Collecte : 155 éléments, dont 147 dépôts EDGAR des 400 premières sociétés.
  - 129 écartés d'office, 26 triés par Haiku.
  - 20 retenus (les dépôts sont lus avant le tri).
  - 9 publiés après analyse et vérification.
- **Coût.**
  - Tri : 0,4 centime pour 26 éléments.
  - Analyse : 3 centimes par événement en moyenne, réécriture comprise.
  - Professeur : 7 centimes pour une question sur un événement.
  - Veille du mois : 0,43 $ sur 30 $.
- **Contrôle des chiffres.**
  - Chaque nombre écrit dans une carte doit être un chiffre dont la citation a été retrouvée telle quelle dans la source ; sinon, une passe de réécriture le retire, et la carte reste bloquée s'il en reste.
  - Prix à payer : une somme non écrite dans la source (le total de cinq tranches) devient « plusieurs milliards ».
- **Délai de détection.** La médiane de 43 h vient du rattrapage sur 72 h du premier passage ; elle doit tomber sous 3 h en régime normal.
- **Limites connues.**
  - GDELT renvoie « 429 » (trop de requêtes) depuis cette adresse ; le connecteur réessaie à chaque passage.
  - Le flux RSS du BLS refuse les robots (403) ; les données BLS passent par FRED.
  - Le choix du mécanisme reste perfectible : une émission obligataire n'aboutit pas toujours à la sensibilité de prix.
  - Pas encore de chiffres calculés (somme, ratio) à partir de chiffres vérifiés.
