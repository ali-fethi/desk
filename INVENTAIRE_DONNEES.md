# Desk V0 : inventaire des données (cas SVB, février-mars 2023)

Vérifié le 11 novembre 2026, puis ingéré par script le même jour (voir § 7). Une ligne « vérifié » veut dire qu'un appel réel a renvoyé la donnée (HTTP 200 et valeur lue). Les autres lignes portent la mention « à extraire » : l'emplacement est connu, mais la valeur ne sera lue que par le script d'ingestion.

**Conclusion : le cas est obtenable proprement.** Toutes les briques ont une source primaire gratuite, sauf les cours des actions bancaires (voir § 5).

## 1. Instantanés proposés (coupure en heure de New York)

| Id | Date de coupure | Ce qui vient d'être publié |
|---|---|---|
| **A** | 2023-02-27, 23:59 | 10-K 2022 de SVB (déposé le 24 février 2023) |
| **A′** (intermédiaire) | 2023-03-09, 23:59 | 8-K du 8 mars (vente des AFS, perte de 1,8 Md$, levée de 2,25 Md$), prospectus du 9 mars |
| **B** | 2023-03-17, 23:59 | Fermeture (10 mars), déclaration conjointe et BTFP (12 mars), H.4.1 du 16 mars (premiers montants BTFP et discount window), 8-K Chapter 11 (17 mars) |

Le filtrage se fait sur la **date de publication** et non sur la date de période. Pour FRED, elle vient des vintages ALFRED (`realtime_start`). Pour EDGAR, elle vient de `acceptanceDateTime`.

## 2. EDGAR (SEC) : SVB Financial Group, CIK 0000719739

L'accès exige un User-Agent identifié (nom et email), sinon la réponse est 403. Je l'ai constaté : le contact SEC est vide dans `~/invest-intel/.env`. Il faudra une variable `SEC_USER_AGENT`.

| Document | Accession | Déposé | Instantané | Statut |
|---|---|---|---|---|
| 10-K 2022 (`sivb-20221231.htm`, inline XBRL) | 0000719739-23-000021 | 2023-02-24 | A | vérifié (index) |
| 8-K, items 7.01 et 9.01 (ex. 99.1 à 99.3 : *strategic actions*, présentation de 30 pages) | 0001193125-23-064680 | 2023-03-08 | A′ | vérifié (index et ex. 99.3 lu) |
| 424B2 ×2, FWP ×3 (offre d'actions et de convertibles) | 0001193125-23-0649xx | 2023-03-09 | A′ | vérifié (index) |
| 8-K, items 1.03 et 8.01 (mise sous administration de la banque) | 0001193125-23-067777 | 2023-03-10 | B | vérifié (index) |
| 8-K, items 1.03, 3.01, 5.02 (Chapter 11 de la holding) | 0001193125-23-073665 | 2023-03-17 | B | vérifié (index) |

### Chiffres XBRL du 10-K (API `companyconcept`), lus et vérifiés

| Concept us-gaap | 31/12/2022 | 30/09/2022 (10-Q, déposé le 07/11/2022) |
|---|---|---|
| `HeldToMaturitySecurities` (coût amorti) | 91 327 M$ | 93 292 M$ |
| `HeldToMaturitySecuritiesFairValue` | 76 169 M$ | à extraire |
| `AvailableForSaleSecuritiesDebtSecurities` (juste valeur) | 26 069 M$ | 26 711 M$ |
| `StockholdersEquity` (part du groupe) | 16 004 M$ | à extraire |

Ces lignes sont des données originales. On en tire une donnée calculée : la perte latente HTM vaut 91 327 − 76 169 = **15 158 M$**.

### Chiffres textuels du 10-K, à extraire avec leur référence de section

- Durée moyenne pondérée des portefeuilles HTM, AFS et total (MD&A, *Investment securities*).
- Tableau de sensibilité EVE / NII aux chocs de taux (Item 7A).
- CET1 et ratios réglementaires (note *Regulatory Capital*).
- Dépôts totaux : la section Item 1 donne « 173,1 Md$ », déjà vu.
- Part des dépôts non assurés, si elle est publiée.

Ces chiffres seront extraits par script avec un ancrage dans le texte, puis recoupés avec XBRL quand le concept existe. Sinon, ils seront marqués « saisie manuelle, à vérifier ».

> Je n'ai pas pu lire la durée de 2022 lors de cette vérification : l'outil de lecture tronque le document de 9,8 Mo. Je ne l'affiche donc pas ici. Le script d'ingestion lira le document complet.

## 3. FRED / ALFRED (Federal Reserve Bank of St. Louis)

Les séries sont accessibles sans clé par `fredgraph.csv` (vérifié). L'API officielle et les vintages ALFRED par l'API demandent une clé gratuite, absente aujourd'hui : il faudra `FRED_API_KEY`. Le CSV ALFRED par vintage répond aussi sans clé (vérifié). L'ingestion passera quand même par l'API avec clé, comme les conditions de FRED le demandent.

| Série | Définition | Fréquence | Révisions | Statut |
|---|---|---|---|---|
| `DGS2` | Rendement du Treasury 2 ans, maturité constante (H.15) | quotidienne | rares | vérifié : 5,05 (08/03), 4,90 (09/03), 4,60 (10/03), 4,03 (13/03), 3,93 (15/03) |
| `DGS10` | Rendement du Treasury 10 ans | quotidienne | rares | vérifié (200) |
| `DFEDTARU` / `DFEDTARL` | Bornes de la cible des Fed funds | quotidienne | non | vérifié (200) |
| `DPSACBW027SBOG` | Dépôts de toutes les banques commerciales (H.8) | hebdomadaire | **oui** | vérifié, vintage du 01/03/2023 : dernier point 15/02/2023 = 17 654,8 Md$ |
| `WLCFLPCL` | Discount window, primary credit, niveau du mercredi (H.4.1) | hebdomadaire | non | vérifié : 4 581 M$ (08/03), puis 152 853 M$ (15/03) |
| `H41RESPPALDKNWW` | Prêts BTFP, nets, niveau du mercredi (H.4.1) | hebdomadaire | non | vérifié : 0 (08/03), puis 11 943 M$ (15/03) |

La série H.8 sert à démontrer les **révisions** : la même semaine n'a pas la même valeur dans les vintages A et B.

Une erreur rattrapée pendant la vérification : `H41RESPPALGTRFNWW` n'est pas la BTFP mais des *repos foreign official*. L'ingestion vérifiera le titre de chaque série par l'API.

## 4. Communiqués des autorités (HTML public, domaine public US)

| Document | Date et heure | URL | Instantané | Statut |
|---|---|---|---|---|
| Fed, communiqués FOMC (cycle de hausse, mars 2022 à février 2023) | divers | federalreserve.gov/newsevents/pressreleases | A | à ingérer |
| FDIC PR-16-2023 : création de la DINB de Santa Clara. Fermeture par le DFPI ; 209,0 Md$ d'actifs et 175,4 Md$ de dépôts au 31/12/2022 | 2023-03-10 | fdic.gov/news/press-releases/2023/pr23016.html | B | vérifié |
| Treasury, Fed et FDIC : déclaration conjointe (exception de risque systémique pour SVB et Signature) | 2023-03-12 | home.treasury.gov/news/press-releases/jy1337 (et FDIC pr23017) | B | vérifié |
| Fed : annonce de la BTFP. Prêts jusqu'à 1 an, collatéral **valorisé au pair**, ESF jusqu'à 25 Md$ | 2023-03-12, 18:15 EDT | federalreserve.gov/newsevents/pressreleases/monetary20230312a.htm | B | vérifié |
| FDIC PR-19-2023 : transfert de tous les dépôts à la bridge bank | 2023-03-13 | fdic.gov/news/press-releases/2023/pr23019.html | B | trouvé, à lire |

Deux chiffres de dépôts coexistent : **173,1 Md$** (10-K, consolidé groupe) et **175,4 Md$** (FDIC, banque seule). Ce n'est pas une erreur. Les deux restent affichés, chacun avec son périmètre.

## 5. Ce qui n'est pas obtenable proprement

- **Cours des actions bancaires (SIVB, KBW Bank Index)** : pas de source primaire gratuite avec des conditions claires. L'indice KBW est propriétaire, et SIVB est radiée de la cote. Je propose de **ne pas les afficher en V0**, avec un signalement dans l'interface et dans LIMITES.md. Une alternative existe : une saisie manuelle depuis une source que tu choisis, marquée « saisie manuelle, à vérifier ».
- **Flux de retraits du 9 mars (42 Md$)** : ce chiffre vient du *Barr Review* d'avril 2023, postérieur aux trois instantanés. On peut l'ajouter comme instantané C (rapport Barr, 28 avril 2023), mais c'est hors du périmètre minimal.

## 6. Énigme proposée (visible dès l'instantané A, sans réponse)

« Fin 2022, la perte latente sur le seul portefeuille HTM de SVB (15,2 Md$, calculée) est presque égale à ses fonds propres (16,0 Md$). Ses ratios de capital réglementaires restent pourtant au-dessus des minimums, et ses titres ne portent quasiment aucun risque de crédit. Comment les deux peuvent-ils être vrais en même temps ? »

L'énigme n'utilise que des chiffres vérifiés ci-dessus. Le CET1 exact sera ajouté une fois extrait.

## 7. État après ingestion (11 novembre 2026)

- **Instantanés validés** : A (27/02/2023), A′ (09/03/2023), B (17/03/2023).
- **FRED/ALFRED** : 7 séries, un vintage par instantané, 6 964 observations au total. Le titre officiel de chaque série est contrôlé par script.
  - Sans clé FRED, l'ingestion utilise le CSV public ALFRED : la date de publication de chaque observation est bornée par le vintage.
  - La série BTFP (`H41RESPPALDKNWW`) n'existe pas dans ALFRED aux vintages A et A′ ; elle reste donc invisible sur ces instantanés.
  - Le H.8 (`DPSACBW027SBOG`) présente 19 observations révisées entre A et B.
- **EDGAR** : 4 dépôts ingérés (10-K, 8-K du 8 mars avec 3 exhibits, 8-K du 10 mars, 8-K du 17 mars), plus l'index des 424B2 et les données XBRL `companyfacts`. L'heure d'acceptation SEC sert de date de publication.
- **Communiqués** : 8 déclarations FOMC (mars 2022 à février 2023) et 4 communiqués de mars 2023. Ces 4 communiqués sont lus dans leur version archivée par l'Internet Archive au moment de la publication, car la page FDIC actuelle porte « Last updated: March 12, 2023 ». La déclaration conjointe est lue sur la page de la FDIC (PR-17-2023), la page du Trésor ne se prêtant pas à l'extraction.
- **Faits** : 39 au total.
  - 6 lus dans XBRL.
  - 28 extraits des documents, dont 6 recoupés avec XBRL ; tous portent une citation et un bloc d'ancrage.
  - 5 calculés.
- **Chiffres textuels du 10-K extraits par script** :
  - duration HTM 6,2 ans, AFS 3,6 ans, portefeuille total 5,7 ans ;
  - CET1 12,05 % (holding) et 15,26 % (banque), CET1 capital 13 697 M$ ;
  - dépôts non assurés estimés aux États-Unis 151,5 Md$ ;
  - hypothèse de deposit beta d'environ 70 % ;
  - sensibilité du NII de +3,5 % (choc de +200 pb) et de −5,8 % (choc de −200 pb).
- **Non obtenu** : cours des actions bancaires (voir § 5) ; texte des prospectus 424B2 (index seulement).
