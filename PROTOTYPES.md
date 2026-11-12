# Deux prototypes cliquables — à comparer avant la refonte

Ouvrir http://127.0.0.1:8000. La page d'entrée propose les deux expériences. L'ancienne interface reste accessible à `#/feed`.

Les deux prototypes partagent le même moteur (couche de preuves, dates des données, professeur et ses outils, modèle HyperFormula, export Excel), la même identité visuelle et le même contenu d'analyse. **Seule l'expérience diffère.**

## A · Le Journal (`#/a`)

On lit une analyse qui se déplie, et on manipule à l'intérieur du texte.

- **Accueil** : une découverte en grand (94,7 % : la perte latente HTM rapportée aux capitaux propres) et quatre entrées : poser une question, explorer, reprendre mes recherches, ouvrir un modèle. Les parcours guidés sont proposés en une ligne, jamais imposés.
- **Analyse** : l'essentiel (4 grands chiffres), « à ton avis ? » (estimer avant de révéler), le curseur de taux, puis le mécanisme. Viennent ensuite la démonstration complète (formule du prix, duration, convexité, lecture inverse calculée en Python), le traitement HTM/AFS avec la citation du 10-K, le passif et les documents. Les parties longues s'ouvrent à la demande, sans limite de profondeur.
- **Professeur** : un bouton flottant (« / »), qui ouvre un panneau que l'on referme. Chaque section porte « Explique-moi », « Challenge-moi » et « Fais-le avec moi ».
- **Mode travail** : depuis l'en-tête de l'analyse ou depuis le curseur.

## B · La Conversation (`#/b`)

On part d'une question. Le Desk répond par blocs vivants, qu'on fait apparaître à la demande.

- **Accueil** : la découverte en carte compacte, puis « Que veux-tu comprendre ? », un champ de question et quatre suggestions.
- **Fil** : le Desk ouvre avec l'essentiel. On choisit la suite parmi trois pistes (« Laisse-moi estimer d'abord », « Fais bouger les taux », « Montre la démonstration »…) ou on écrit librement. Les réponses du professeur s'insèrent dans le même fil que les blocs interactifs.
- **Objets ouverts** : épinglés à droite (curseur, document), avec « Passer en mode travail » et « Garder ce fil ».

## Commun aux deux

- **Pas de frise, de sélecteur d'instantané, de bouton de disposition ni de mode visibles d'emblée.** L'instantané devient « Données connues au 27 févr. 2023 · changer de date », affiché là où il compte.
- **Signe de source discret** : un petit carré après chaque chiffre, dont la couleur indique la nature. Au clic, il donne la source, la définition, la période, la date de publication, le contrôle et le passage du document.
- **Aucun identifiant technique à l'écran.** Les citations du professeur deviennent des appels de note avec libellé lisible ; les codes de séries ont disparu des fiches et du modèle.
- **Toujours visibles quand ils comptent** : les hypothèses du curseur et du modèle, la mention « Simulation, pas une prévision », les chiffres refusés par le contrôle, les fuites temporelles.
- **Le professeur reçoit les objets ouverts** (position du curseur, blocs ouverts, document, modèle). Il a pour consigne de les consulter avant d'affirmer qu'une donnée manque. Par défaut, il déduit l'intention ; les trois actions directes reprennent la main sans réglage.
- **Mode travail** : document (passage précis surligné) + modèle lisible (libellé, valeur modifiable, unité, nature en couleur) + professeur. Une valeur modifiée devient une hypothèse, avec « rétablir la source ».
- **Graphiques** : une figure par unité (taux d'un côté, montants de l'autre).

## Correctif de fond (point 8), déjà actif

Le contrôle des chiffres rattache désormais chaque nombre à une **métrique**, et plus seulement à une valeur.

| Texte du professeur | Résultat |
|---|---|
| « coût amorti brut 91 327 M$ [x_htm_amortized_cost] » | vérifié |
| « coût amorti 91 321 M$ [x_htm_amortized_cost] » | refusé : la métrique citée ne vaut pas ce chiffre, qui est la valeur nette après provision |
| « le coût amorti atteint 91 321 M$ » (sans citation) | refusé : le texte décrit le coût amorti brut (91 327) |
| « la juste valeur vaut 91 327 M$ [coût amorti] » | refusé : la définition ne concorde pas |

La provision de 6 M$ est maintenant extraite du 10-K, et l'identité brut − provision = net est contrôlée à chaque construction. Testé : 27 tests réussis.

## Ce que j'ai vérifié (navigateur, vrai professeur, Claude Opus 5.5)

| Parcours | A | B |
|---|---|---|
| Ouvrir un sujet depuis l'accueil | carte découverte vers l'analyse | question tapée vers le fil, avec réponse du professeur |
| Manipuler une hypothèse | curseur à +150 pb : perte de 21,9 Md$, 137 % des capitaux propres, jauge en rouge | curseur à +200 pb : 23,9 Md$ |
| Interroger le professeur | « Explique-moi » sur le curseur : réponse longue, démonstrations, appels de note | « Challenge-moi » sur le curseur : il part de +200 pb et 149,5 %, objecte, signale ses propres faiblesses ; 0 chiffre refusé |
| Passer au mode travail | ligne du 10-K sur les durations surlignée | ligne du bilan HTM surlignée et visible, modèle et professeur à côté |

## Limites des prototypes

- **Un seul sujet d'analyse rédigé (SVB).** Explorer ouvre des fiches générées depuis les entités existantes.
- **« Mes recherches »** liste les dossiers, mais le comparatif « ce qui a changé » s'ouvre encore dans l'interface V0.
- **Précision des réponses** : le professeur écrit parfois trop de décimales. L'affichage arrondit à 2 décimales, et la valeur exacte reste au survol.
- **Rendu des réponses** : le Markdown est simplifié (pas de vrais titres ni de tableaux).
- **Tests** : aucun test sur mobile au-delà d'une mise en page de repli.

## Ma recommandation

**A, en reprenant l'accueil de B.**
- A tient mieux le critère des 3 secondes sur une analyse longue : on voit d'un coup d'œil où on en est, on revient en arrière en défilant, et la profondeur s'empile sans se perdre.
- Dans B, la démonstration et les documents arrivent par morceaux dans un fil : c'est vivant pour une question, mais pénible à relire ou à reprendre une semaine plus tard.
- Le champ « Que veux-tu comprendre ? » de B est en revanche la meilleure porte d'entrée pour poser une question. Je le placerais sous la découverte, dans l'accueil de A.
