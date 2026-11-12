# Maquette « éditorial financier × laboratoire interactif »

Ouvrir http://127.0.0.1:8000. Les trois écrans partagent une seule identité ; l'ancienne interface et les prototypes A et B restent accessibles par leurs anciennes adresses.

## Les trois écrans

1. **La Une (`#/`)**
   - Une découverte manipulable directement sur la page : la décote d'Oracle, 11,2 % ou 2,7 % selon le cours de référence, en un clic.
   - Le champ « Que veux-tu comprendre ? ».
   - Trois manchettes avec leur micro-graphique (Fed, Oracle, et SVB comme cas d'étude) et des liens discrets.
   - Aucun sélecteur, aucun bouton de mode : la date des données est donnée par une ligne de dateline.
2. **L'analyse (`#/s/fed`, `#/s/oracle`)**
   - Le récit en serif à gauche, découpé en chapitres accessibles à tout moment (navigation libre).
   - À droite, une **scène** fixe qui change avec le chapitre et répond aux manipulations.
   - Les actions du professeur apparaissent au survol d'un chapitre ou à la sélection d'un passage.
3. **Le mode travail (`#/w/…`)**
   - « Agrandir » ouvre trois colonnes : les documents sources avec le passage surligné, la scène en grand (un onglet par chapitre, plus « Données » avec export CSV), et le professeur, qui voit le document, la scène et les curseurs.
   - La transition se fait par View Transition dans les navigateurs Chromium.

## Grammaire visuelle

- **Encre** pour l'observé, **cobalt** pour tout ce qui se manipule (curseurs, sélecteurs, fenêtres), **ocre** pour les hypothèses, **rouge sourd** pour les pertes et les alertes.
- **Typographie** : Newsreader, serif de presse à tailles optiques, pour les titres, le récit et les grands chiffres ; IBM Plex Sans Condensed pour les chiffres, les axes et les commandes.
- **Graphiques** annotés sur les courbes, sans légende séparée quand c'est possible, et une figure par unité.

## Deux expériences différentes sur la même grammaire

| | Fed (macro, séries) | Oracle (entreprise, documents) |
|---|---|---|
| Manipuler | Changer de mesure d'inflation ; faire glisser une fenêtre sur le 2 ans et le 10 ans ; superposer des millésimes de l'emploi | Basculer le cours de référence de la décote ; cliquer une tranche et faire varier son prix pour voir le rendement ; faire varier le taux de conversion de la Series D |
| Estimer avant de révéler | Le taux réel du dernier mois | La part du capex couverte par l'exploitation |
| Rigueur visible | Inflation et taux réel marqués « donnée calculée » ; mois manquant signalé | Clôture du 2 novembre marquée « saisie manuelle, à vérifier » ; hypothèse de conversion ; identité financière nommée |
| Lien entre dossiers | « Ce que la hausse ne dit pas » : Treasury de référence + spread, pas de lien mécanique | « Et la Fed dans tout ça » : même décomposition, argumentée |

## Données ajoutées, toutes sourcées

- **Fed**
  - Déclarations du FOMC des 29 juillet, 16 septembre et 28 octobre 2026, avec les votes.
  - Séries FRED/ALFRED : CPI, PCE hors alimentation et énergie, chômage, emploi, Fed funds, 2 ans, 10 ans. Trois dates : 28 juillet, 16 septembre, 10 novembre.
- **Oracle**
  - Prospectus préliminaires et définitifs (424B5 et 424B2), FWP des obligations, XBRL des 10-K et 10-Q.
  - Deux dates : avant l'émission (1er novembre) et après le pricing (4 novembre).
- **Contrôles automatiques à chaque construction** (554 contrôles verts) :
  - Treasury de référence + spread = rendement, pour chaque tranche ;
  - rendement recalculé en Python à partir du prix et du coupon : il retrouve celui du prospectus à moins d'un tiers de point de base près ;
  - produit brut = prix × actions ;
  - actions de la Series D = actions de préférence × taux maximal.

## Précisions de ta consigne, appliquées

1. **Les deux décotes d'Oracle** : 11,2 % sur le 30 octobre (prospectus), 2,7 % sur le 2 novembre. Ce second cours n'est dans aucun dépôt SEC : il est marqué « saisie manuelle, à vérifier ». La scène explique que l'écart mesure la réaction du marché à l'annonce.
2. **Les obligations d'Oracle** : coupon, prix d'émission (99,835 % à 99,995 %) et rendement sont distincts. Le calculateur montre l'écart entre coupon et rendement, et la Series D (février 2026, 6,50 %, conversion attendue le 15 janvier 2029) entre dans la structure du capital.
3. **Option Care** : pas traité dans cette maquette (Fed et Oracle seulement), aucune structure de dette supposée.
4. **Macro** : aucun lien mécanique entre la hausse de la Fed et le coût de financement d'Oracle ; le lien passe par la décomposition taux sans risque + spread.
5. **Design** :
   - pas d'article linéaire : les chapitres et la scène se parcourent librement ;
   - la scène s'agrandit en environnement de travail complet ;
   - le dashboard sombre n'a servi que de repère de finition.

## Correctifs du contrôle des chiffres, issus des tests réels sur les nouveaux sujets

- Les nombres des réponses sont lus à la française (« 8,667 % » vaut 8,667, pas 8 667). Les documents SEC restent lus à l'anglaise.
- Une année qui nomme un instrument (« tranche 2046 ») n'est plus prise pour une période. Une vraie période fausse (« fin 2025 ») reste refusée.
- Le même test réel sur Oracle passe désormais de 5 chiffres refusés à aucun. Ces cas sont couverts par les tests (30 au vert).

## Limites de la maquette

- **Composants hérités** : la recherche, « Mes recherches », « Explorer » et le cas SVB s'ouvrent encore dans les écrans des prototypes précédents. Ils n'ont pas reçu la nouvelle identité.
- **Option Care** n'est pas construit.
- **Le modèle tableur** (HyperFormula) n'existe que pour SVB. Pour Fed et Oracle, le mode travail propose la scène, les données et l'export CSV, pas encore de modèle éditable.
- **Mobile** : la mise en page de repli existe mais n'a pas été testée.
- **Transition** vers le mode travail : sans View Transitions (Safari, Firefox), le passage est instantané.
