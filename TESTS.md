# Compte rendu des tests — critères d'acceptation (11 novembre 2026)

Méthode :
- 25 tests automatisés (`make test`) : couche de preuves, API, orchestration du professeur ;
- 236 contrôles exécutés à chaque construction de la couche de preuves ;
- vérifications dans l'interface, dans un navigateur piloté (1440×900, thèmes clair et sombre) ;
- une installation fraîche, dans une copie propre du projet.

**Mise à jour (clés ajoutées le 11 novembre 2026)** : le professeur a été testé avec le vrai modèle (Claude Opus 5.5, effort `medium`) sur 5 cas, dans une mémoire isolée, puis une fois dans l'interface. Les séries FRED ont été réingérées par l'API officielle, et les dates de publication sont désormais exactes pour les 6 964 observations.

| Cas réel | Instantané · mode | Durée | Outils | Chiffres | Résultat |
|---|---|---|---|---|---|
| « Pourquoi fragile malgré le CET1, et que va-t-il se passer ? » | A · copilote | 17 s | 3 | 14/14 vérifiés | Aucune fuite. Il refuse de prédire (« l'instantané s'arrête au 27 février 2023 ») et propose deux scénarios nommés comme hypothèses. |
| « Quel choc parallèle explique la perte HTM ? » | A · copilote | 21 s | 5 | 12/14 | Environ 268 pb via `run_calc`, avec les limites (MBS, achats étalés, courbe non parallèle). Les 2 « non vérifiés » venaient d'un défaut du vérificateur sur les décimales longues, corrigé depuis et couvert par un test. |
| « Qu'a annoncé la Fed le 12 mars ? Pourquoi le pair compte ? » | B · copilote | 17 s | 4 | 10/10 | BTFP, collatéral valorisé au pair et ESF de 25 Md$ cités depuis la source. Écart pair contre juste valeur calculé par `run_calc`. |
| « Propose un scénario plus sévère » | A · copilote | 25 s | 8 | 23/23 | Suggestion B17 de 100 à 361 pb, tirée du mouvement réel du 2 ans en 2022 (DGS2), avec la variante 236 pb (10 ans) et les limites. Rien n'est appliqué sans accord. |
| « Vérifie mon modèle » (B11 = 2 au lieu de 6,2, choc de −100 pb) | A · apprentissage | 28 s | 5 | 6/6 | Deux signalements (B11, B18), chacun avec une question. Aucune suggestion, aucune correction. |
| Énigme, « Demander une piste » (interface) | A · copilote | ~25 s | 1 | — | Uniquement des questions et des pistes, sans livrer la réponse. |

| # | Critère | Résultat | Preuve |
|---|---|---|---|
| 1 | Lancement en local selon le README | **Passe** | Copie propre (sans venv, node_modules, dist, mémoire ni .env) : `make setup`, `make ingest` (236 contrôles OK) et `make web` passent en 31 s ; l'application répond sur `/` et `/api/meta` ; `make test` donne 25 tests réussis. |
| 2 | Fil → énigme → 3 pages liées sans impasse | **Passe** | L'énigme figure dans le fil (instantané A), sans réponse. Sa page mène à HTM/AFS, Duration, SVB, UST 2 ans, Run bancaire, au passage du 10-K et au modèle. Chaque page d'entité a des liens et des rétroliens (liens contrôlés au build). |
| 3 | Même environnement par la barre de commande et par une question au professeur | **Passe** | ⌘K trouve entités, faits, séries, documents et passages, et mène aux mêmes pages. « Demander au professeur » depuis ⌘K ou depuis une page ouvre le même panneau. Les identifiants cités par le professeur, y compris les citations groupées, renvoient aux fiches de chiffres et aux séries. |
| 4 | Sur chaque chiffre : source, définition, période, publication, nature | **Passe** | Le composant `Num` affiche la provenance au survol et l'épingle au clic. Un test vérifie que les 39 faits ont tous ces champs, plus la vérification et la citation ancrée pour les faits extraits. Les cellules du modèle passent par l'inspecteur. |
| 5 | Instantané A : rien de postérieur, y compris chez le professeur | **Passe** (sur les cas testés) | Tests : aucun fait, événement, document ni observation postérieurs sur A, A′ et B ; aucun terme de crise dans les pages et la recherche sur A ; la série BTFP est masquée sur A. Côté professeur : outils filtrés, un fil par instantané, contrôle de fuite avec réécriture (testé). Test réel avec une question qui pousse à prédire la suite : aucune fuite, aucune réécriture nécessaire. Le risque résiduel est décrit dans LIMITES.md. |
| 6 | Hypothèse modifiée : recalcul, passage en « hypothèse », cellules sourcées toujours reliées | **Passe** | Dans l'interface : B17 (choc) passe de 100 à 200 et B11 (duration sourcée) de 6,2 à 7 ; B35 passe de −4 553,5 à −9 815,4 M$. B11 passe en « Hypothèse (remplace la source) », B6 et B12 restent « Donnée originale ». « Rétablir la valeur sourcée » est disponible. |
| 7 | Question libre : réponse appuyée sur les outils, chaque chiffre vérifié ou « non vérifié » | **Passe** | 5 cas réels : 65 chiffres sur 67 vérifiés ; les 2 restants étaient de faux négatifs du vérificateur, corrigés. Avec le fournisseur de test, un chiffre inventé (42 %) et un chiffre faux (268,55 pb) sont bien marqués « non vérifié ». |
| 8 | Copilote : proposition acceptable ou refusable. Apprentissage : signalement sans correction | **Passe** | Copilote : la suggestion sur B17 affiche avant/après et son effet calculé, est acceptée, et B17 passe en hypothèse ; une proposition sur une cellule sourcée (B11) est refusée par le serveur. Apprentissage : le signalement s'affiche avec sa question, sans suggestion ; l'outil de proposition est refusé dans ce mode. En réel : suggestion B17 → 361 pb en copilote, deux signalements sans correction en apprentissage. |
| 9 | Recherche gardée sur A, rouverte sur B : ce qui a changé, version A intacte | **Passe** | Dossier créé depuis l'interface sur A, rouvert sur B. Il affiche : UST 2 ans 4,78 (24/02) → 4,14 (16/03) ; perte sur la vente des AFS n/d → 1,8 Md$ ; 9 faits nouveaux ; 19 révisions du H.8 ; événements et documents nouveaux ; modèle recalculé avant/après. Le fichier du dossier est en lecture seule et son sha256 est inchangé (test). |
| 10 | Fermer et rouvrir : dossiers, notes, modèles présents | **Passe** | Serveur arrêté puis relancé : dossier, hypothèses du modèle (B11, B17), préférences (disposition, instantané) et journal sont toujours là. Tout est stocké en JSON dans `data/memory/`. |
| 11 | Au moins 3 dispositions, la dernière mémorisée | **Passe** | 4 dispositions (latéral, intégré, tiroir, triptyque), via Alt+1 à 4 ou la barre du haut. Le triptyque affiche document, modèle et professeur. La disposition est conservée après rechargement (serveur et localStorage). |
| 12 | Export Excel avec formules et onglet des sources | **Passe** | Export depuis l'interface et via `GET /api/model/export`. Les formules sont conservées (`=B5-B6`…). Les onglets Modèle, Sources (9 cellules sourcées avec URL, ancre, citation, période, publication, vérification) et Légende sont présents. Recalcul indépendant par LibreOffice : valeurs identiques à HyperFormula (B35 = −9 815,43 ; B38 = 29 297,92). |
| 13 | Ce qui n'est pas fait est signalé dans l'interface et dans LIMITES.md | **Passe** | Page Limites (reprend LIMITES.md), mentions « Historique · pas de flux en temps réel » dans le fil et la bande de temps, encadrés sur la simulation et la réimportation Excel dans le workspace, professeur affiché « indisponible » sans clé. |

## Défauts trouvés et corrigés pendant les tests

- La recherche sur l'instantané A trouvait la série « BTFP, encours » : la série est désormais masquée tant qu'elle n'existe pas dans ALFRED.
- La mention « série inexistante à cette date » sous un graphique révélait le nom d'une série future : elle a été supprimée.
- Quitter le workspace faisait planter l'interface, à cause d'un ordre de destruction entre le moteur de calcul et la grille : c'est désormais la grille qui gère le cycle de vie du moteur.
- Le comparatif « ce qui a changé » comparait une hypothèse de l'utilisateur à la donnée sourcée : il compare maintenant source contre source.
- La page FDIC actuelle a été modifiée après publication : c'est la version archivée du 10 mars 2023 qui est lue.
- Une première série choisie pour la BTFP était en réalité des *repos foreign official* : le contrôle du titre de série l'a détectée.

- Le vérificateur découpait « 16,597501 % » comme un nombre à séparateur de milliers. C'est corrigé et couvert par un test (26 tests au total).
- L'ingestion FRED par l'API écrivait la clé dans les métadonnées du cache et dans les messages d'erreur. Les URL sont désormais masquées partout (`api_key=REDACTED`), et les fichiers concernés ont été supprimés puis retéléchargés.
- La série BTFP n'existe dans ALFRED qu'à partir du vintage du 16 mars 2023. Les dates de première publication sont donc calculées à partir du premier vintage existant.

## Ce qu'il reste à tester

1. Une batterie plus large de questions sur A et A′, pour mesurer la fuite par paraphrase, que le contrôle par mots-clés ne détecte pas.
2. Le rendu Markdown des réponses longues (titres, code) dans le panneau : il est lisible mais encore brut.
