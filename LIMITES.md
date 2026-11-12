# LIMITES — Desk V0

Ce qui n'est pas fait, ce qui est approximé, ce qui reste à valider. Les lignes qui commencent par « - » sont aussi affichées dans l'application (page Limites).

## Hors périmètre (non implémenté)

- Données en temps réel : aucune. Le fil est historique et ne contient que le cas SVB (février-mars 2023, avec le cycle FOMC 2022).
- Veille automatique, notifications, multi-utilisateur, authentification, version mobile : non implémentés.
- Gamification : rien au-delà de l'énigme du fil.
- Réimportation d'un fichier Excel modifié, avec réconciliation : non implémentée. L'export Excel est à sens unique.
- Cours des actions bancaires (SIVB, KBW Bank Index) : non affichés, faute de source primaire gratuite aux conditions claires (indice propriétaire, titre radié).
- Prospectus 424B2 et FWP du 9 mars 2023 : seul l'index EDGAR est intégré, les documents ne sont pas ingérés.
- Lecture de PDF : PDF.js n'est pas branché. Toutes les sources du cas sont en HTML (EDGAR, Fed, FDIC). La brique sera à ajouter au premier document PDF (par exemple le rapport Barr d'avril 2023, un instantané C possible).

## Approximations assumées

- Simulation du modèle : approximation de Taylor (duration, puis duration et convexité) pour un choc parallèle instantané. Ce n'est ni une revalorisation ligne à ligne ni une prévision, et elle ne déduit aucune réaction de marché.
- La convexité n'est pas publiée par SVB. Le modèle utilise une hypothèse nommée (zéro-coupon de même duration modifiée), qui ignore la convexité négative des MBS et surestime donc l'amortissement des pertes en cas de hausse.
- Les durations publiées par SVB sont des durations effectives estimées par le management. Le modèle les traite comme des durations modifiées.
- Les séries sont lues par l'API FRED/ALFRED, avec la date de première publication exacte de chaque observation. Sans FRED_API_KEY, l'ingestion se rabat sur le CSV public, et la date de publication n'est alors que bornée par le vintage.
- Les communiqués FDIC et Fed de mars 2023 sont lus dans leur version archivée par l'Internet Archive au moment de la publication. La page actuelle de la FDIC a été modifiée le 12 mars 2023.
- Précision des dates : les communiqués FDIC et la déclaration conjointe n'ont qu'une date, sans heure ; ils sont réputés publiés à midi, heure de New York. Les événements de données (H.4.1, 2 ans) sont datés par le vintage ALFRED qui les contient.
- Ratio « dépôts non assurés / dépôts totaux » : les deux périmètres ne coïncident pas exactement (bureaux US contre consolidé). Le ratio est signalé comme approché.
- Les titres d'événements et les textes des pages d'entités sont rédigés, donc de nature interprétation. Les citations du fil sont, elles, vérifiées mot pour mot par script dans la source.

## Contrôles et leurs limites

- Le vérificateur de chiffres du professeur compare chaque nombre de la réponse aux résultats d'outils du même tour, à l'arrondi affiché près et aux changements d'échelle près (M$/Md$, %/pb). Il peut valider à tort un nombre qui coïncide par hasard avec un résultat d'outil. Il ne contrôle pas les petits entiers sans unité (≤ 12), ni les dates et les références (10-K, Item 7A, CET1…).
- Le contrôle de fuite temporelle repose sur les dates citées et sur une liste de termes postérieurs à la coupure. Il est imparfait : une fuite paraphrasée sans date ni terme listé passe. En cas de détection, la réponse est réécrite une fois, puis signalée.
- La couche de preuves, les outils et le fil de conversation (un par instantané) empêchent le professeur de voir des données postérieures. Le modèle d'IA connaît toutefois la suite des événements par son entraînement : la consigne et le contrôle automatique réduisent ce risque, ils ne l'éliminent pas.
- Les faits « extrait automatiquement du document » n'ont pas de seconde source. Le script vérifie que la valeur figure mot pour mot dans la citation ancrée, mais pas qu'elle soit juste sur le fond. Sont recoupés avec XBRL : les postes du bilan, les dépôts, les capitaux propres et les titres HTM et AFS.
- L'état « compris » est accordé sur une preuve minimale : une explication écrite d'au moins 80 caractères, plus un exercice vérifié par calcul pour la duration, la convexité et HTM/AFS. Le contenu de l'explication n'est pas évalué.

## À valider

- Le professeur a été testé sur le vrai modèle avec 6 questions seulement (voir TESTS.md). Sa qualité pédagogique sur la durée et sa résistance à une fuite par paraphrase restent à éprouver à l'usage.
- Le rendu des réponses du professeur ne gère que le gras et les citations ; titres, listes et code s'affichent en texte brut.
- Les licences : HyperFormula est sous GPLv3 et Handsontable sous licence non commerciale, ce qui convient à un usage strictement personnel. Toute commercialisation imposerait des licences payantes ou une bascule vers Univer (Apache-2.0).
- La lisibilité du thème sombre de la grille Handsontable est à revoir.
- Le cas ne couvre que SVB : l'architecture (curation JSON, scripts d'ingestion) est prévue pour d'autres cas, mais aucun second cas n'a été construit.
