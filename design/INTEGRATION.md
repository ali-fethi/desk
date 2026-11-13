# Intégrer le design d'origine dans le Desk : note de faisabilité

## Ce que sont les sources

- **Le connecteur Claude Design de cette session** ne sait que synchroniser une bibliothèque de composants (`/design-sync`) : il ne lit pas un projet de design ordinaire.
- **Les vraies sources sont dans l'export, intactes** ; je les ai extraites dans `design/src/` :
  - `Desk v11.dc.html` : un composant « DC » ;
    - le gabarit `<x-dc>`, avec tout le HTML et les styles en ligne ;
    - le script `class Component extends DCLogic`, avec l'état, les interactions et les valeurs affichées ;
  - `support.js` : le moteur qui rend le composant avec React 18 ;
  - les polices (Geist, Newsreader, Geist Mono) et React, embarqués dans l'export.

## Réutilisable tel quel

- **Le gabarit complet :** mise en page, styles, composants, animations (bandeau, halos, bulles, graphique trimestriel, info-bulles), barre « Demander » et sa fenêtre de réponses.
- **`support.js`, les polices et React :** servis en local avec leurs noms d'origine, pour que le gabarit ne change pas. Je n'ajoute qu'une chose : React chargé en local plutôt que depuis le CDN.
- **Les interactions :** survol des bulles et des trimestres, raccourci `/`, Échap, progression de lecture.

## Demande une adaptation (le rendu ne change pas, seules les données changent)

| Élément | Pourquoi | Ce qui change |
|---|---|---|
| Bandeau | Chiffres écrits en dur dans le design | Chiffres vérifiés de la veille du Desk (`/api/veille/tape`) |
| Le fil (colonne de droite) | Deux cas « en préparation » écrits en dur | Événements publiés par la veille ; un clic ouvre la page de l'événement dans le Desk |
| Chiffres Oracle (bulles, graphique trimestriel, info-bulles) | Plusieurs valeurs du design diffèrent des faits vérifiés : T2 2026 en flux d'exploitation 1,94 contre 2,07 ; T4 16,56 / 14,70 contre 16,49 / 14,62 ; T1 2027 23,30 contre 23,10 ; « pire trimestre » −11,40 contre −11,48 ; trou −23,68 contre −23,69 | Lus dans les faits du Desk (`/api/facts`). Trois textes écrits en dur dans le gabarit deviennent des variables : le trou, le pire trimestre, le capex du T1 2027 |
| Parties du dossier Oracle | Le design ouvre sa propre vue « cas », dont les chiffres divergent (clôture du 2 novembre 119,59 $ contre 119,22 $ ; décote 3,0 % contre 2,7 %) | Chaque partie ouvre le chapitre correspondant du Desk (trésorerie, décotes, coupon, dilution, Fed). La vue « cas » du design n'est pas encore branchée |
| Professeur (barre « Demander ») | Le design appelle `window.claude.complete`, qui n'existe qu'à l'intérieur de claude.ai | Appel au professeur du Desk (outils, chiffres vérifiés, coût mesuré). La fenêtre sous la barre est celle du design ; le texte est débarrassé du Markdown et des appels de citation, que le design affiche en texte brut |
| Lexique, Révision éclair, exercices notés | Pas maintenant (décision d'Ali) | Masqués : une condition ajoutée autour de ces blocs dans le gabarit, rien d'autre |

## Ce qui reste hors du design pour l'instant

La page d'événement, la source, Mes recherches et Qualité restent dans l'habillage reconstruit à la main. Le design ne les prévoit pas ; je ne les invente pas.

## Méthode de contrôle

Pour l'accueil : captures côte à côte, à la même largeur (1440 px), de l'original (export) et de l'intégration. Les écarts attendus sont les données. Tout autre écart visible est corrigé.
