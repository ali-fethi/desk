# Trois sujets récents, à valider avant construction

Recherche du 11 novembre 2026. Les trois sujets sont postérieurs à la date d'entraînement du modèle (juin 2026) : le professeur ne peut donc rien « savoir » d'eux en dehors des sources du Desk.

Sens des statuts :
- **vérifié** : la source primaire a été ouverte et le chiffre lu dedans ;
- **calcul** : chiffre dérivé de chiffres vérifiés ;
- **à vérifier** : pas encore lu dans la source.

Chiffres revérifiés une seconde fois, indépendamment de la recherche :
- la décision de la Fed du 16 septembre, avec son vote ;
- la borne haute des Fed funds le 17 septembre (FRED) ;
- les termes d'Option Care : prix, prime, valeur d'entreprise et répartition 51/49 ;
- l'existence des 424B5 et 424B2 d'Oracle du 4 novembre.

## 1. Macro : la Fed remonte ses taux (juillet → octobre 2026)

**Ce qui s'est passé**
- **29 juillet** : maintien à 3,50–3,75 %, vote à 9 contre 3. Trois membres voulaient déjà relever.
- **16 septembre** : hausse de 25 pb à 3,75–4,00 %, vote à 12 contre 0 (revérifié).
- **28 octobre** : maintien, vote à 10 contre 2.

**L'angle** : un cycle qui se retourne, avec un choc d'offre énergétique cité par le FOMC. Mécanismes à manipuler :
- l'écart entre le taux directeur et l'inflation (taux réel) ;
- la réaction de la courbe, 2 ans contre 10 ans ;
- les révisions de l'emploi, d'un millésime à l'autre.

| Donnée | Source primaire | Publication | Statut |
|---|---|---|---|
| Décisions et votes du 29/07, du 16/09 et du 28/10 | federalreserve.gov, communiqués FOMC | jour même, 14 h ET | vérifié (16/09 revérifié) |
| Borne haute des Fed funds : 3,75 → 4,00 le 17/09 | FRED `DFEDTARU` | quotidien | vérifié (revérifié) |
| Taux 2 ans et 10 ans | FRED `DGS2`, `DGS10` | quotidien | vérifié |
| Inflation CPI, PCE core | FRED `CPIAUCSL`, `PCEPILFE` (révisés) | mensuel | vérifié ; glissements sur un an en calcul |
| Chômage, emploi (révisions) | FRED/ALFRED `UNRATE`, `PAYEMS` | mensuel, millésimé | vérifié |
| Projections (dot plot) de septembre | federalreserve.gov | 16/09 | à vérifier |

**Instantanés proposés** : 28 juillet (veille), 16 septembre au soir, 10 novembre.

**Risque** : la valeur du CPI d'octobre 2025 manque dans FRED, donc pas de glissement annuel direct pour octobre 2026.

**Variante écartée** : la BCE, avec une hausse le 10/09 puis un maintien le 29/10. Le HICP n'a pas pu être confirmé par l'API de la BCE.

## 2. Transaction : le LBO d'Option Care Health par CD&R et McKesson

**Calendrier** : accord le 5 octobre 2026, 8-K le 6 octobre, proxy définitif (DEFM14A) le 9 novembre, vote le 15 décembre.

**L'angle** : un LBO complet, documenté en texte sur EDGAR. Mécanismes à manipuler :
- la prime selon la date de référence, 37 % ou 42 % ;
- le levier sur l'EBITDA ;
- le DCF du conseil (Centerview) avec son WACC et son multiple de sortie ;
- le spread d'arbitrage avant le vote.

| Donnée | Source primaire | Statut |
|---|---|---|
| 32,05 $ par action, prime d'environ 37 % sur la clôture du 05/10, valeur d'entreprise d'environ 5,8 Md$, CD&R 51 %, McKesson 49 % (environ 1,4 Md$) | 8-K, EX-99.1 (acc. 0001104659-26-113904) | vérifié (revérifié) |
| Prime d'environ 42 % sur la clôture du 02/10 | DEFM14A | vérifié |
| Dette engagée : prêts jusqu'à 3,15 Md$ + facilité renouvelable de 500 M$ ; engagement en fonds propres 2,873 Md$ | 8-K, DEFM14A | vérifié |
| Indemnités de rupture : 146 M$ (société), 292 M$ (acquéreur) | 8-K | vérifié |
| Projections du management : EBITDA ajusté de 486 à 649 M$ (2026–2030) | DEFM14A (acc. 0001140361-26-042547) | vérifié |
| DCF de Centerview : WACC 10–12,5 %, multiple de sortie 9,5–11,5x, soit 25,65 à 34,05 $ par action | DEFM14A | vérifié |
| Levier d'entrée d'environ 6,5x l'EBITDA LTM | — | calcul |

**Instantanés proposés** : 2 octobre (cours non affecté), 6 octobre (annonce), 9 novembre (proxy).

**Risques** : la valeur des fonds propres est à reconstruire depuis le proxy ; les tranches de dette ne sont pas encore publiques.

**Variante écartée** : Schneider Electric et PTC (205 $ par action, valeur d'entreprise de 23,7 Md$, prime de 42 %). C'est un excellent cas d'accretion/dilution, mais Schneider ne dépose pas à la SEC et une partie des chiffres n'existe que sur des slides.

## 3. Tech / finance de l'IA : Oracle lève 20 Md$ pour financer son capex IA

**Calendrier** : les 2 et 4 novembre 2026, émission de 10 Md$ d'actions à 116 $ et de 10 Md$ d'obligations à cinq échéances, avec des coupons de 7 % à 8,65 %.

**L'angle** : le capex IA dépasse le flux de trésorerie d'exploitation. Le flux de trésorerie disponible devient négatif, ce qui force une émission d'actions décotée et des obligations chères. Mécanismes à manipuler :
- capex, flux d'exploitation et flux de trésorerie disponible ;
- la décote de l'émission et la dilution ;
- le spread de crédit au-dessus du 10 ans, ce qui fait le lien avec le sujet macro.

| Donnée | Source primaire | Statut |
|---|---|---|
| 86,2 M d'actions à 116,00 $ (10,0 Md$ brut), contre un cours de 130,67 $ le 30/10 (décote d'environ 11 %) | 424B5 (acc. 0001193125-26-445847) | vérifié ; décote en calcul |
| 5 tranches obligataires, de 2029 (7,000 %) à 2046 (8,650 %), 10 Md$ au total | 424B2 (acc. 0001193125-26-445846) | vérifié |
| Capex de l'exercice 2026 : 55,663 Md$ ; T1 de l'exercice 2027 : 28,499 Md$ | API XBRL de la SEC (10-K et 10-Q) | vérifié |
| Flux d'exploitation : 31,977 Md$ (exercice 2026), 23,103 Md$ (T1) | idem | vérifié |
| Flux de trésorerie disponible : environ −23,7 Md$ (exercice 2026), environ −5,4 Md$ (T1) | — | calcul |
| Prix d'émission et spreads des obligations (FWP) ; préférentielles convertibles déjà en circulation | FWP du 02/11, 424B5 | à vérifier |

**Instantanés proposés** : 30 octobre (avant l'opération), 4 novembre (pricing), puis le prochain 10-Q.

**Variante écartée, gardée comme panel** : le capex des hyperscalers au T3 2026. Alphabet, Meta et Microsoft sont vérifiés ; Amazon reste à vérifier.

## Pourquoi ces trois sujets ensemble

- **Trois métiers** : banque centrale, M&A/LBO, financement d'entreprise.
- **Trois types de sources** : FRED/ALFRED, proxy SEC, prospectus et XBRL.
- **Un fil qui les relie** : les taux montent (1), ce qui renchérit la dette d'un LBO (2) et le coût des obligations d'Oracle (3). C'est un bon test pour un Desk multi-sujets.
