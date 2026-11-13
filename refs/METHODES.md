# Méthodes d'analyse — digest du dépôt anthropics/financial-services

Source : clone superficiel dans `refs/financial-services` (13 nov. 2026). Chemins cités relatifs à
`refs/financial-services/plugins/vertical-plugins/` (abrégé `VP/`). Rien n'a été exécuté.

Légende des données :
- **[P]** = disponible dans une source primaire (communiqué, 8-K/6-K, 10-Q/10-K, FWP/prospectus, info réglementée AMF/ESMA, communiqué de banque centrale, institut statistique).
- **[M]** = **nécessite consensus / données de marché — à signaler, ne pas simuler.**
- **[D]** = dérivable par calcul à partir d'entrées [P] (et éventuellement d'un cours [M]).
- *(extrapolé)* = le dépôt ne couvre pas ce type d'événement ; méthode transposée d'un skill voisin.

Règle transversale tirée du dépôt : le dépôt couvre très bien (a) et (b), partiellement (c)/(d)
via sources & uses et LBO, et quasiment pas (e), (f), (g) (seulement listés comme catalyseurs dans
`VP/equity-research/skills/catalyst-calendar/SKILL.md` et `.../morning-note/SKILL.md`).

---

## (a) Résultats et prévisions d'une société

Sources : `VP/equity-research/skills/earnings-analysis/SKILL.md`, `.../references/workflow.md`
(Steps 3-11), `.../references/best-practices.md`, `.../earnings-preview/SKILL.md`, `.../model-update/SKILL.md`.

**Questions de l'analyste**
- Beat ou miss, de combien (en valeur ET en %), contre quoi : notre estimation, le consensus, la guidance précédente ?
- *Pourquoi* l'écart ? Récurrent ou ponctuel ? Spécifique à la société ou à tout le secteur ?
- Quelle composante a surpris : segment, géographie, produit, canal ; prix vs volume vs mix ?
- Marges : expansion/compression, moteurs (prix, mix, coûts, levier opérationnel) ?
- Guidance relevée / maintenue / abaissée / retirée / absente (le dire explicitement si absente) ; crédibilité historique (« sandbagging ») ?
- Impact sur chaque pilier de la thèse ; signal ou bruit ?
- Second ordre : pairs qui publient ensuite, fournisseurs/clients, effet dilution (nombre d'actions : rachats, SBC, convertibles).

**Calculs / contrôles prescrits**
| Calcul | Entrées | Disponibilité |
|---|---|---|
| Écart vs guidance antérieure | chiffre publié, guidance du trimestre précédent | [P] + [P] (communiqué précédent) |
| Beat/miss vs consensus (Rev, marge brute en pb, EBITDA, EBIT, EPS adj. et GAAP) | publié ; consensus *pré-publication daté* | [P] + **[M]** |
| Croissance YoY et QoQ | trimestre courant, T-1, T-4 | [P] |
| Pont de marges (brute → opérationnelle → nette, en pb YoY) | P&L courant et N-1 | [P]/[D] |
| Variation de guidance (point médian ancien → nouveau, %) | deux communiqués | [P]/[D] |
| Ancien vs nouvel estimé FY/FY+1 (Rev, EBITDA, EPS) avec raison | modèle interne | [D] ; comparaison au consensus **[M]** |
| Seuil de matérialité : révision > 5 % ⇒ révision de valeur probable | estimations | [D] |
| Conversion FCF (FCF / résultat net ou / EBITDA), BFR, capex réel vs estimé | tableau de flux | [P] (10-Q/communiqué) |
| Réconciliation GAAP ↔ ajusté, éléments non récurrents | communiqué (table de réconciliation) | [P] |
| Scénarios bull/base/bear pré-publication, mouvement implicite des options | consensus, « whisper », options | **[M]** |

**Représentation** : *comparaison* (tableau publié / guidance / consensus si disponible) + *séries
temporelles* trimestrielles 8-12 trimestres (le dépôt juge les tendances trimestrielles « les plus
utiles ») + *pont* (waterfall) des écarts. Pas de simulation : l'événement est un constat, la seule
sensibilité utile est « à guidance tenue, que vaut la seconde moitié d'année implicite ».

---

## (b) Fusion-acquisition / opération de private equity

Sources : `VP/investment-banking/skills/merger-model/SKILL.md`, `.../buyer-list/SKILL.md`,
`VP/financial-analysis/skills/lbo-model/SKILL.md`, `.../dcf-model/SKILL.md` (Step 9, pont VE → fonds propres),
`VP/financial-analysis/skills/audit-xls/SKILL.md` (§3g « Merger » et « LBO »).

**Questions de l'analyste**
- Prime offerte vs cours non affecté ; multiples implicites (VE/EBITDA, P/E) vs historiques et transactions comparables ?
- Mode de paiement (cash / titres / mixte) : qui porte le risque de cours ? Dilution de l'acquéreur ?
- Financement : dette nouvelle, trésorerie, actions ; levier pro forma de l'acquéreur ?
- Relutif ou dilutif sur le BPA An 1-3, GAAP et cash ? Synergies nécessaires pour être neutre ?
- Profil de l'acquéreur : stratégique (concurrent direct, adjacent, intégrateur vertical, plateforme) ou financier (plateforme, add-on d'une participation, growth) — `buyer-list` ; pour un fonds, millésime et rythme d'investissement.
- Second ordre : risque antitrust (concurrents directs), autres acheteurs possibles (surenchère), pairs re-valorisés, calendrier de closing et conditions.

**Calculs / contrôles prescrits**
| Calcul | Entrées | Disponibilité |
|---|---|---|
| Prime | prix offert ; cours non affecté | [P] (communiqué donne souvent la prime) ; cours **[M]** sinon |
| Valeur des fonds propres → VE | prix × actions diluées ; + dette nette assumée (+ minoritaires, retraites, loyers) | [P] (offre + dernier 10-Q de la cible) |
| VE/EBITDA, P/E implicites | VE ; EBITDA/BPA LTM (publiés) ; NTM | LTM [P] ; NTM **[M]** |
| Sources & Uses (doit s'équilibrer, une ligne « plug ») | dette nouvelle, cash, actions émises / prix des titres, refinancement de la dette cible, frais de transaction et de financement | souvent [P] (8-K, lettre d'engagement, FWP) ; frais parfois absents |
| BPA pro forma An 1-3 | RN acquéreur + RN cible + synergies après impôt − intérêts perdus sur cash − intérêts nouvelle dette − amortissement incorporels (PPA), ÷ actions pro forma | RN historiques [P] ; RN futurs **[M]** ; synergies annoncées [P] ; taux de la dette [P] si émise |
| Relution/dilution % et synergies d'équilibre | ci-dessus | [D] sur base [M] — **à signaler** |
| Montée en charge des synergies (An 1 ≈ 25-50 % du run-rate) | calendrier annoncé | [P] si communiqué, sinon hypothèse explicite |
| Sensibilités : prime × synergies ; mix cash/titres × année | grilles impaires, centre = cas de base | [D] |
| LBO : TRI/MOIC, flux signés (investissement −, produit +), intérêts sur solde d'ouverture | multiple d'entrée/sortie, structure de dette | entrée [P] si publiée ; sortie hypothétique |

Contrôles du dépôt (merger) : bon nombre d'actions (pré/post), synergies phasées, PPA équilibrée,
intérêts perdus inclus, frais dans les S&U ; même taux d'impôt marginal pour synergies et intérêts.

**Représentation** : *simulation* — c'est le seul cas où le dépôt prescrit explicitement des
sensibilités (prime × synergies, mix cash/titres) et un point mort ; l'utilisateur comprend en
déplaçant un curseur. Compléter par une *comparaison* (multiples implicites vs transactions
précédentes) et une *timeline* (signature → autorisations → closing).

---

## (c) Émission obligataire ou levée de dette *(extrapolé)*

Sources voisines : S&U de `merger-model`, solde de dette et intérêts de `lbo-model` / `audit-xls`
(« Debt/Financing Schedules »), échéances de dette dans `catalyst-calendar` (« Debt maturity / refinancing dates »).

**Questions** : usage des fonds (refinancement, M&A, rachats, général) ? Levier et couverture des
intérêts avant/après ? Coût marginal vs coût moyen de la dette existante ? Mur de maturités repoussé ?
Rang (senior, sécurisé, subordonné), covenants ? Second ordre : signal sur l'accès au marché, BPA via
charge d'intérêts, notation.

| Calcul | Entrées | Disponibilité |
|---|---|---|
| S&U de l'émission | montant, usage déclaré, frais | [P] (FWP / prospectus / 8-K) |
| Dette nette pro forma, Dette nette / EBITDA LTM avant/après | dette et cash du dernier bilan, EBITDA LTM, montant émis, remboursements | [P]/[D] |
| Charge d'intérêts incrémentale après impôt (coupon × montant × (1 − t)) | coupon, montant, taux d'impôt | [P] |
| Couverture EBITDA / intérêts pro forma | ci-dessus | [D] |
| Échéancier des maturités avant/après | notes du 10-K | [P] |
| Spread vs souverain, rendement secondaire, notation | — | **[M]** (notation : communiqué d'agence parfois [P]) |

**Représentation** : *comparaison avant/après* (levier, couverture, échéancier en barres) + *timeline*
des maturités. Une simulation légère (« si l'EBITDA baisse de X %, levier = ? ») est utile.

---

## (d) Émission d'actions / opération sur le capital *(extrapolé)*

Sources voisines : « New equity issued » des S&U et sensibilité au mix cash/titres de `merger-model` ;
écran « Special situation » (IPO, lockups, spin-offs, restructurations) de `VP/equity-research/skills/idea-generation/SKILL.md` ;
dilution du nombre d'actions dans `model-update` et `dcf-model` (actions diluées).

**Questions** : pourquoi lever maintenant (croissance, désendettement, M&A, besoin de liquidité) ?
Décote du prix d'émission ? Dilution en % et en BPA ? Qui vend (primaire vs secondaire, lockup) ?
Second ordre : signal de valorisation perçue par la direction, flottant, indices.

| Calcul | Entrées | Disponibilité |
|---|---|---|
| Dilution % = nouvelles actions / actions existantes | nb d'actions émises, actions en circulation | [P] |
| Décote = prix d'émission / dernier cours − 1 | prix d'émission ; cours | [P] ; cours **[M]** si non cité |
| Produit net (brut − commissions) et usage | prospectus/communiqué | [P] |
| BPA pro forma mécanique (RN ÷ actions pro forma), sans hypothèse de réemploi | RN LTM, nb d'actions | [P]/[D] |
| Dette nette pro forma si désendettement | bilan + produit net | [D] |
| Rachat d'actions : % du capital, rythme, prix moyen | communiqué / 10-Q | [P] |

**Représentation** : *analyse simple + comparaison avant/après* (table de capitalisation, BPA,
levier). Simulation inutile sauf pour l'usage des fonds.

---

## (e) Décision ou discours de banque centrale *(non couvert par le dépôt)*

Le dépôt ne fait que lister « Fed meetings (FOMC dates) », « Central bank decisions (ECB, BOJ) »
comme catalyseurs (`catalyst-calendar`) et « Macro data or policy changes affecting the sector »
dans `morning-note` ; `model-update` prévoit une « Macro update: interest rates, FX ». Aucune méthode.

**Questions (cadre Desk proposé)** : ce qui change (taux, guidance prospective, bilan) vs le
communiqué précédent ; ce qui était attendu ; canaux de transmission (coût de la dette des
émetteurs, actualisation dans un DCF/WACC, change, marges d'intérêt des banques) ; qui y gagne/perd.

| Contrôle | Entrées | Disponibilité |
|---|---|---|
| Diff texte communiqué N vs N-1 (phrases ajoutées/retirées) | deux communiqués | [P] |
| Variation du taux directeur, votes, projections officielles | communiqué, projections | [P] |
| Surprise vs anticipations (futures, OIS, enquêtes) | — | **[M]** |
| Effet mécanique sur un WACC (rf ±) — pédagogique | taux sans risque | [M] (le niveau courant) |

**Représentation** : *comparaison textuelle* (diff de communiqué) + *timeline* des décisions. Une
*simulation* pédagogique (« +25 pb de taux sans risque → valeur DCF ») est légitime si les entrées
sont posées comme hypothèses, jamais présentée comme estimation de marché.

---

## (f) Statistique macroéconomique *(non couvert par le dépôt)*

Seule trace : `catalyst-calendar` (« Jobs report, CPI, GDP releases ») et `morning-note`
(« Economic data release (expectations vs. our view) »).

**Questions** : niveau et variation (m/m, a/a), révisions des mois précédents, composantes,
tendance (moyenne 3/6 mois), surprise vs attente, secteurs exposés.

| Calcul | Entrées | Disponibilité |
|---|---|---|
| Variation m/m, a/a, révisions | publication + historique | [P] (institut, FRED) |
| Décomposition par composante | tableau détaillé | [P] |
| Écart vs consensus | — | **[M]** |

**Représentation** : *séries temporelles* (historique long, révisions visibles) ; pas de
simulation.

---

## (g) Changement de direction / gouvernance *(peu couvert)*

Sources : `morning-note` (« Management changes »), `catalyst-calendar` (« Management transitions »),
`idea-generation` (écran Special situation : « Management changes at underperforming companies »,
« Activist involvement » ; écran Short : « auditor changes, restatements »), `thesis-tracker`
(exemple de point de donnée : « management departure »).

**Questions** : départ planifié ou soudain ? Intérim ? Successeur interne/externe, parcours ?
Coïncide-t-il avec un avertissement, un activiste, un changement d'auditeur ou une restatement
(signaux d'alerte du dépôt) ? Quel pilier de la thèse est touché ? Guidance maintenue ?

| Contrôle | Entrées | Disponibilité |
|---|---|---|
| Nature du départ, date d'effet, rémunération de départ | 8-K Item 5.02 / communiqué | [P] |
| Changement d'auditeur | 8-K Item 4.01 | [P] |
| Concomitance avec une révision de guidance | communiqués | [P] |
| Réaction de cours | — | **[M]** |

**Représentation** : *timeline* (événements de gouvernance + publications + guidance) et analyse
simple. Pas de calcul central.

---

## Note du matin et cadre bull/bear (sans recommandation)

Sources : `VP/equity-research/skills/morning-note/SKILL.md`, `.../thesis-tracker/SKILL.md`,
`.../earnings-preview/SKILL.md` (Step 3), `.../initiating-coverage/references/task2-financial-modeling.md` (Step 8),
`.../earnings-analysis/references/report-structure.md` (« Investment Impact »).

Structure de la note (lisible en 2 minutes, 1 page max) : **Sujet principal** (ce qu'il faut savoir
en 2-3 phrases et pourquoi) → **Faits de la nuit** (une ligne par société + lecture) → **Agenda du
jour** (heure, événement, attendu) → **Ce qui invaliderait la lecture**. « Rien de significatif »
est une note valide. Distinguer l'actionnable (résultats, M&A) du bruit. Horodater ; reconnaître
ses erreurs le lendemain.

Adaptation sans recommandation (le dépôt, lui, conclut par note/objectif de cours — à **ne pas**
reprendre) :
- remplacer « Maintain/Upgrade/Price target » par « ce que cela change pour la thèse : renforce /
  affaiblit / neutre, pilier n° X » (`thesis-tracker`, Step 2) ;
- remplacer « Long/Short » par « argument haussier / argument baissier » formulés comme conditions
  falsifiables : « si [métrique] dépasse [seuil] au prochain trimestre, l'argument X tient » ;
- bull/base/bear = jeux d'hypothèses documentés (croissance, marge, capex), chacun avec « ce qu'il
  faudrait voir opérationnellement » et « quel discours de la direction le signalerait » ;
- toujours écrire « ce qui rendrait ce raisonnement faux » (le dépôt l'exige pour chaque idée) ;
- titres porteurs d'une conclusion factuelle (« Services en hausse, iPhone en retrait : trimestre
  contrasté »), jamais génériques (« Résultats T3 ») — `best-practices.md`.

Suivi de thèse : une thèse doit être falsifiable ; tenir le tableau Pilier / Attendu / Statut /
Tendance ; consigner les faits contraires avec la même rigueur ; calendrier de catalyseurs daté avec
impact H/M/L, archivé avec le résultat réel (`catalyst-calendar`).

---

## Contrôles qualité réutilisables

1. **Fraîcheur des données** (`earnings-analysis/references/workflow.md`, Step 1) : écrire la date
   du jour, vérifier que le document a moins de 3 mois, que communiqué, transcript et 10-Q portent le
   même trimestre ; ne jamais s'appuyer sur la mémoire du modèle.
2. **Consensus daté et pré-publication** (idem, Step 2 et checklist) : toute comparaison au consensus
   cite source + date « as of » ; sinon on ne fait pas de beat/miss vs consensus.
3. **Chaque chiffre tracé à sa source** avec document, date, page (`datapack-builder` Phase 5,
   `earnings-analysis` §4) ; guidance actuelle ET antérieure citées.
4. **Quantifier, expliquer le pourquoi** : « fort » interdit sans chiffre ; tout beat/miss a un moteur
   (`best-practices.md`).
5. **Normalisation documentée** : chaque retraitement (restructuration, SBC, coûts d'acquisition,
   litiges, cessions) listé avec montant, source et risque de récurrence ; « non récurrent » tous les
   ans = récurrent (`datapack-builder`, Normalization Patterns).
6. **Équilibres** : S&U = 0, Actif = Passif + CP, trésorerie du flux = bilan, soldes de dette ≥ 0
   (`audit-xls` §3b-3c, checklist LBO).
7. **Raisonnabilité** : marge brute > EBITDA > nette ; VE/EBITDA 8-25x, P/E 10-50x hors hypercroissance ;
   VT > 75 % de la VE = alerte ; g terminal < WACC ; pas de multiple d'EBITDA sur EBITDA négatif ;
   même période au numérateur et au dénominateur ; médiane plutôt que moyenne (`comps-analysis` §6 et
   §10, `dcf-model` erreurs fréquentes, `audit-xls` §3f).
8. **Sensibilités honnêtes** : grilles impaires, cellule centrale = cas de base et doit égaler la
   sortie du modèle (`dcf-model`, `lbo-model`).
9. **Cas direction vs cas de base** : présenter le cas de la direction comme tel, signaler les
   « hockey sticks », appliquer une décote d'exécution documentée (`datapack-builder` Phase 4).
10. **Bugs typiques à tester** (`audit-xls` §3g) : nombre d'actions pré/post, synergies non phasées,
    intérêts perdus sur cash oubliés, frais absents des S&U, multiple de sortie sur le mauvais EBITDA.
11. **Comparables** : en cas de doute, exclure (« 3 bons comparables valent mieux que 6 douteux ») ;
    écart > 10 % entre sources = drapeau (`comps-analysis` §10).
