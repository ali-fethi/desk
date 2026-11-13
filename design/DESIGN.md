# Système de design du Desk

**Référence :** `design/Desk_v11.html`, export Claude Design d'Ali du 12 novembre 2026 (une copie se trouve aussi dans `~/Downloads/Desk.html`).

**Fichiers :**
- `web/src/design/design.css` : jetons et composants ;
- `web/src/design/fonts/` : polices extraites de l'export ;
- `web/src/design/Home.tsx` et `EventDz.tsx` : les écrans.

## Jetons

| Rôle | Valeur |
|---|---|
| Papier de la page | `#FBF4EE` |
| Cartes | `#FFFFFF`, filet `#EADFD4`, rayon de 10 px, ombre très légère |
| Séparateurs | `#F3EAE1`, `#F6EFE8` ; grilles de graphiques `#F1E8DF` |
| Encre | `#1A1410` ; texte secondaire `#5C524A` ; discret `#8C8077` |
| Accent (action, élément manipulable, élément vivant) | `#F06A2A` ; survol `#D9561C` ; foncé `#B4440F` ; teintes `#FFEBDD`, `#FFE4D2`, `#FFF6EF` |
| Perte | `#C2361D` ; teinte `#FFE4DC` |

**Typographie :**
- Geist pour l'interface (14 px).
- Newsreader pour les titres et le texte éditorial :
  - titres en 400, approche de −0,02 à −0,04 em ;
  - texte courant 16,5 px, interligne 1,55.
- Geist Mono pour le bandeau de chiffres.

**Composants :**
- en-tête collant flouté, avec la barre « Demander » ;
- pastille de thème (orange pâle) ;
- bouton principal en pilule orange, pilules en contour ;
- bandeau défilant ;
- carte « page cas » : titre de partie avec tiret orange, puces éditoriales, encadré de calcul ;
- rangées de parties avec flèche ↗ ;
- halos radiaux sur le fond.

**Moteurs existants :** les variables desk3 (`--ink`, `--cobalt`, `--serif`…) sont redéfinies dans `.dz`. Les mécanismes, le professeur, le dossier Oracle et les prototypes A/B prennent l'identité du design sans réécriture.

## Écrans migrés

- Accueil
- Événement et source
- Mes recherches
- Qualité de la veille
- Dossier Oracle (chapitre pilote)
- Prototypes A et B

## Écrans restés dans l'ancienne identité

Analyses Fed et Oracle (`#/s/fed`, `#/s/oracle`), mode travail, fiches, ancienne Une (`#/une`), écrans V0. Ils ne sont plus dans la navigation.

## Prévu par le design, absent du Desk (non inventé)

- Lexique et « Notions comprises » : compteur, anneau de progression, fiches de notions.
- Révision éclair : cartes à retourner, « Je savais » / « À revoir ».
- Exercices et prédictions notés (« Ta prédiction », questionnaire), progression des parties lues avec barre de lecture.
- Professeur en fenêtre sous la barre « Demander » : le Desk ouvre encore son panneau latéral, avec les jetons du design.
- Notification de confirmation (toast).
- Thème sombre : le design n'en prévoit pas.
