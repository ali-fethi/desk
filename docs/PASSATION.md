# PASSATION — reprendre le Desk dans une nouvelle session

État au 12 novembre 2026. Dépôt Git local dans `~/desk`, branche `main`. Usage strictement personnel.

## 0. État au 13 novembre 2026 (à lire en premier)

### Répartition des rôles, décidée par Ali

- **Claude Design** possède l'interface : composants, styles, mises en page, interactions.
- **Le Desk** possède les données, les calculs, la veille, le professeur et la mémoire.
- **Le travail de Claude** consiste à relier les deux en modifiant le moins possible le rendu d'origine. Il ne faut ni reconstruire les composants à la main, ni inventer de style.

### Design

- **Sources d'origine :** `design/src/Desk v11.dc.html` (gabarit `<x-dc>` et classe `Component extends DCLogic`) et `design/src/support.js` (moteur DC, React 18). Elles ont été extraites de l'export `design/Desk_v11.html` (copie de `~/Downloads/Desk.html`). Le connecteur Claude Design de la session ne sait que faire `/design-sync` ; il ne lit pas ce projet.
- **Construction :** `python design/build_home.py` produit `web/public/dc/` : la page, et les fichiers d'origine sous leur identifiant. Chaque modification y est listée et vérifiée par une assertion ; si le design change, la construction s'arrête.
- **Liaison propre :** dans le moteur DC, une valeur passée sous forme de **liste** est rendue en texte nu, sans `<span>`. C'est indispensable dans un dessin SVG, qui n'affiche pas les `<span>`.
- **Routes :** `#/` redirige vers `/dc/`, l'accueil d'origine branché sur le Desk. Le serveur sert `/dc/` et ses fichiers sans extension (police ou script).
- **Notes :**
  - `design/INTEGRATION.md` : faisabilité, ce qui est réutilisé et ce qui est adapté ;
  - `design/DESIGN.md` : l'ancien habillage reconstruit à la main (`web/src/design/`), encore utilisé par les pages d'événement, de source, Mes recherches et Qualité en attendant leur passage en composants d'origine.
- **Décisions d'Ali :**
  - pas maintenant : Lexique, Révision éclair, exercices notés ;
  - oui : le professeur dans la fenêtre sous la barre de question ;
  - l'accueil doit mettre en avant l'événement phare de la veille, et non Oracle écrit en dur.

### Veille

- **Sources :**
  - EDGAR (400 sociétés) ;
  - Fed, BCE, BoE, Commission européenne, CMA, EBA, ESMA, BRI, BEA, SEC ;
  - PR Newswire et Business Wire ;
  - information réglementée française (DILA, flux AMF, PDF lus par `pdftotext`) ;
  - presse en détection seulement : The National, GDELT (bloqué en 429).
- **Inaccessibles** (refus des robots ou page dynamique), non contournés : RNS Londres (LSE, FCA NSM), Banque centrale des Émirats, Tadawul, ADX, DFM, CMA saoudienne, SAMA.
- **Contrôles :**
  - un chiffre n'est publié que si sa citation exacte est retrouvée dans la source ;
  - les chiffres calculés sont tracés et peuvent s'enchaîner ;
  - le libellé d'un calcul doit correspondre à ses entrées ;
  - le juge automatique n'est qu'un indice ; le marquage d'Ali est le signal principal.
- **Fonctionnement :**
  - agent launchd `local.desk.veille` (toutes les 3 h), installé ; `scripts/veille_launchd.sh uninstall` pour l'enlever ;
  - un passage resté sans fin plus de 2 h est déclaré abandonné ;
  - au-delà de 30 min, une trace de pile est écrite dans le journal.
- **Coût :** environ 3 centimes par événement analysé ; environ 7 centimes par question au professeur.

### Ajouts du 13 novembre (fin de journée)

- **`PRINCIPES.md`** : le contenu d'abord, guidé par l'intelligence, interactif par conception. À relire avant toute évolution.
- **Cours d'Ali** :
  - huit PDF (BIWS, WSP Red Book) rangés dans `cours/`, non versionnés (droits d'auteur) ;
  - index local FTS5 `cours/index.db`, 1 557 passages, reconstruit par `python -m server.cours` ;
  - le professeur dispose de l'outil `search_course` et cite `[cours: titre, p. N]` ;
  - les passages retrouvés sont envoyés à l'API Anthropic avec la question, au moment du traitement ;
  - les cours servent pour les méthodes ; les faits viennent des sources primaires.
- **Analyses plates** : sous 6/10 au juge, ou jugées comme une paraphrase, elles sont réécrites une fois (`DEEPEN_SYSTEM`), puis passent au statut `flat` (non publiées) si elles le restent.
- **Geste « J'ai appris quelque chose »** : feedback `learned`, sur la page d'événement ; compté dans Qualité.
- **Mécanisme dans la page d'événement d'origine** : la page `/dc/#/e/<id>` intègre le mécanisme du Desk dans un cadre (`/?embed=1#/embed/mech/<id>`, composant `web/src/design/MechEmbed.tsx`) qui transmet sa hauteur à la page parente (message `desk-mech-height`).
- **Méthode d'analyse** : `refs/METHODES.md` est injecté dans le prompt d'analyse. Chaque carte porte un champ `raisonnement` (type d'événement, ce qui mérite d'être compris, représentation choisie, données manquantes) ; les données manquantes sont ajoutées à la mise en garde, sans estimation.
- **Démonstration du 13 novembre** (réanalysées avec la nouvelle méthode) :
  - Renault, 750 M€ à 5 % (dette, simulation de choc de taux, juge 9/10 après réécriture) : `ev_4e8ec41759da766d` ;
  - Applied Materials, résultats (comparaison des marges, juge 8/10) : `ev_1a624d2c84795f1f` ;
  - Fnac Darty, réouverture de l'OPA d'EP Group (chronologie, juge 7/10) : `ev_f357cffb31120a88`.
- **Professeur et cours, testé** : sur Renault, il a cherché dans les cours, cité `[cours: BIWS, DCF Guide, p. 37]` et signalé les hypothèses de prix comme telles.
- **Méthodes** : le dépôt `anthropics/financial-services` est cloné dans `refs/financial-services/` (non versionné). La synthèse se trouve dans `refs/METHODES.md`.

### Enquêtes financières (13 novembre, après-midi)

Le Desk ne commente plus un document : il mène une enquête. **Événement → questions → recherche ciblée → analyse → représentation.**

- **Premier niveau (tous les événements)** : la carte porte `raisonnement.questions_cles`, une ou deux questions propres à l'événement, avec pourquoi elles comptent et où chercher. Les événements publiés avant ce changement ont été complétés par `analyse.key_questions` (0,33 $ pour 26 événements).
- **Enquête complète** : `veille/enquete.py`, modèle Opus 5.5, outils point-in-time :
  - `connaissances`, `depots_precedents`, `lire_document` ;
  - `historique_financier` (XBRL SEC, ESEF via filings.xbrl.org), `donnees_marche` (FRED, courbe AAA de la BCE) ;
  - `evenements_lies`, `recherches_ali` ;
  - `calculer`, `comparer_taux` (refuse une comparaison si la devise, la maturité, la séniorité ou la date ne concordent pas) ;
  - `conclure`.
  - Chaque constat est un fait, un calcul ou une hypothèse. Un constat dont un chiffre n'est pas retrouvé dans ses preuves est rétrogradé en hypothèse.
  - L'enquête peut conclure qu'il manque un élément décisif.
  - Plafond de 2,50 $ par enquête ; au-delà de 60 %, la conclusion est forcée.
- **Déclenchement** :
  - à la demande, par le bouton « Approfondir : mener l'enquête » de la page d'événement (`POST /api/veille/event/{id}/enquete`, suivi par `GET`) ;
  - automatiquement, dans le passage de veille, pour les événements d'importance 8 ou plus, sans quota, si le budget du jour le permet.
  - Ouvrir un événement ne lance rien : la page relit l'enquête déjà faite, et le professeur la reçoit dans `read_event`.
- **Base de connaissances** (`veille/kb.py`, tables `kb_*` et `investigations` dans veille.db) :
  - chaque document et chaque chiffre a une source, une date et une date de disponibilité (`available_at`) ;
  - les lectures filtrent `available_at ≤ date de l'événement` ; un document postérieur est refusé ;
  - les données déjà en base ne sont pas redemandées (`kb_fetched`, cache disque).
- **Limites des données** :
  - les rapports ESEF ne balisent que les états principaux : pas de découpage par activité ni de détail des obligations pour les émetteurs européens ;
  - les spreads publics en euros se limitent au haut rendement (ICE BofA sur FRED) et au taux AAA de la BCE ; pas de mid-swap ni d'indice IG en euros gratuits ;
  - le consensus est absent.
- **Budget global** (`veille/budget.py`) :
  - 100 $ par mois pour tout (veille, enquêtes, professeur) ;
  - un jour ne dépense jamais plus de 15 % de ce qui restait le matin ;
  - la veille garde un sous-plafond de 30 $ ;
  - le coût maximal est réservé avant chaque appel (`llm.reserve` puis `llm.settle`), professeur compris ;
  - les récupérations de données sont mesurées à part (table `fetches`) ;
  - le tout est visible dans Qualité et via `/api/veille/budget`.
- **Enquêtes de démonstration du 13 novembre** (marquées `trigger='test'`, donc hors des signaux d'Ali) :
  - Renault, 0,42 $ : prime de crédit de 183 à 187 pb sur le taux AAA euro (si l'émission s'est faite au pair), 70 pb de plus que Meta 2031, 16 % de la dette industrielle ;
  - Applied Materials, 0,67 $ : un +92 % mesuré sur une base creuse, un levier qui ralentit selon la guidance, une hausse tirée par la mémoire ;
  - Qualcomm, 0,65 $ : la moitié refinance les notes de mai 2027 ; spreads de part et d'autre de l'indice A (77 pb) ;
  - Costco, 0,64 $ : dividende payable sur la trésorerie (62 % de la liquidité), 1,4 fois le flux libre, même schéma qu'en janvier 2024.
  - `enquete.reverify(inv_id)` refait la vérification d'une enquête stockée avec les règles actuelles, sans appel au modèle.
- **Plus aucune notation demandée à Ali** (règle dans PRINCIPES.md) :
  - boutons retirés : « J'ai appris », « Intéressant / Sans intérêt », « Analyse trop plate », « Marquer utile » ;
  - Qualité mesure ce qu'Ali ouvre, sauvegarde, demande et approfondit ;
  - les anciennes marques restent en base, inutilisées.

### Veille fondée sur l'actualité (13 novembre, fin d'après-midi)

- **Découverte** : 21 flux de presse de référence ajoutés à `veille/config.py` (FT, WSJ, Bloomberg ×4, CNBC, MarketWatch, Le Monde, BBC, Guardian, Handelsblatt, The Economist, Nikkei Asia, TechCrunch, Semafor, City AM), plus 4 recherches Google Actualités (niveau secondaire : détection seulement). Environ 600 titres par jour. Refusés aux robots, non contournés : Les Échos, L'Agefi, Zawya, Arabian Business, Gulf News, Axios.
- **Sélection éditoriale** (`analyse.triage`, `veille/editorial.py`) :
  - quatre notes par élément : économique 35 %, financier 30 %, analytique 20 %, apprentissage 15 % ; seuil de 6 ;
  - une « histoire » et un domaine (13 domaines) par élément ;
  - les éléments sont regroupés par histoire, et les doublons sont fusionnés par Sonnet (un appel par passage) ;
  - l'équilibre des domaines pénalise de 0,75 point par événement du même domaine publié dans les 24 h ;
  - la fréquence médiatique n'est pas un critère.
- **Vérification** (`editorial.verify`) :
  - la source primaire est cherchée d'abord : élément officiel collecté, dépôt EDGAR, puis recherche web d'une page officielle, lue ou citée ;
  - à défaut, l'information est publiée comme « rapportée », attribuée, si un titre de référence la couvre (article lisible, titre et chapeau du flux, ou extraits cités par la recherche) ;
  - une histoire connue seulement par des sources secondaires n'est pas publiée (`unverified`).
- **Analyse multi-sources** :
  - `analyse.analyse(item, extra, statut, story)` reçoit des sources numérotées ;
  - chaque chiffre cite sa source et prend sa nature : `verifie` pour une source primaire, `rapporte` pour la presse (« rapporté par X ») ;
  - une source secondaire ne fonde jamais un chiffre ;
  - nouvelles colonnes : `events.statut`, `story`, `domain`.
- **Web** (`veille/web.py`) :
  - recherche par l'outil `web_search` de l'API (Haiku) ;
  - le mode « question » ne conserve que les extraits que l'API cite mot pour mot (`cited_text`), jamais la réponse rédigée ;
  - lecture par `web_fetch`, qui respecte robots.txt ; une page refusée l'est pour de bon ;
  - `tier_of` donne le niveau (officiel, référence, secondaire) ; le site de l'émetteur est reconnu par son nom de domaine ;
  - `tier_of_item` reconnaît l'éditeur d'origine derrière Google Actualités.
- **Enquête** :
  - nouveaux outils `recherche_web` et `lire_page` ;
  - la couverture de l'événement est admise jusqu'à 3 jours après lui, le contexte historique jamais ;
  - une preuve secondaire ne prouve rien ; un fait qui ne repose que sur la presse de référence devient `rapporte` ;
  - un chiffre non retrouvé passe en `non_verifie`, plus en hypothèse ;
  - `comparer_taux` exige aussi le même secteur et la même catégorie de notation.
- **Budget** :
  - plafond du jour de 6 % de ce qui restait le matin ;
  - le poste « web » est compté à part (`purpose` web-…, frais de 0,01 $ par recherche inclus dans `llm.cost`).
- **Constat Renault** : les sources accessibles (communiqué, dépêches AOF, MarketScreener) ne donnent ni prix, ni rendement, ni spread. Ces éléments paraissent chez IFR, Bloomberg ou GlobalCapital, inaccessibles. Une dépêche signale un document déposé, sans doute les conditions définitives, que l'enquête cherchera.

### Mémoire, pages et articles apportés (13 novembre, soir)

- **Histoires suivies** (`veille/histoires.py`, tables `threads`, `thread_entries`, `thread_links`, `thread_seen`) :
  - chaque événement publié est examiné une fois, dans l'ordre chronologique : « suite » d'une histoire, « nouvelle » histoire, ou « indépendant » ;
  - une suite écrit ce que l'on savait, ce qui change et pourquoi, l'état complet des hypothèses (ouverte, confirmée, affaiblie, invalidée), les nouvelles questions, les conséquences, le tournant et le changement de lecture ;
  - point-in-time : `state_at(thread, T)` donne le dernier instantané daté ≤ T, et seul cet état est proposé au modèle ;
  - une histoire inconnue ou postérieure n'est jamais rattachée ;
  - les liens entre histoires exigent un mécanisme ;
  - les chiffres absents des chiffres des événements sont signalés (`alerte`) ;
  - le rattachement est appelé dans `editorial.publish` et par l'import ; la reprise de l'existant a coûté 0,43 $ (10 histoires ouvertes) ;
  - le titre de l'histoire suit ce qu'elle devient.
- **Pages** (composées des fragments d'origine de Claude Design, `design/build_home.py` et `dc_methods.js`) :
  - route `#/h/<id>` pour la page d'une histoire : compréhension actuelle, dernier épisode, hypothèses, questions, conséquences, « comment la lecture a changé », chronologie interactive (cadre `/embed/mech/<id>/thread`), épisodes et histoires liées ;
  - section « Son histoire » sur la page d'un événement ;
  - bloc « Comprendre » (l'angle, puis deux ou trois temps de l'essentiel au technique) et second visuel (`card.mechanism2`, cadre `/embed/mech/<id>/2`) ;
  - « Histoires suivies » sur l'accueil, celles à plusieurs épisodes d'abord.
- **Articles apportés** (`veille/importer.py`, `POST /api/veille/import`) :
  - bloc « Apporter un article » dans Mes recherches (le bloc « Ce que je retiens » d'origine, réutilisé) ;
  - l'événement a le statut `private`, jamais dans le fil ;
  - les chiffres de l'article sont « rapportés par <publication> (article importé) » ;
  - une recherche indépendante (libellé court seulement) cherche la source primaire et une couverture de référence, l'article lui-même exclu ;
  - `DESK_IMPORT_API=0` conserve sans aucun envoi ;
  - testé avec un article TechCrunch sur SoftBank : analysé, privé, nouvelle histoire.
- **Budget par origine** (`budget.ORIGIN`, colonne `llm_calls.origin`) :
  - « auto » pour la veille et les enquêtes lancées par le Desk : plafond du jour de 6 % ;
  - « ali » pour le professeur, les enquêtes demandées et l'import : plafond du mois seulement ;
  - `budget.by_ali()` pour un passage lancé à la demande.
- **Base de veille** : une connexion restée incohérente (« file is not a database » alors que le fichier est sain, vu le 13/11) est rouverte une fois (`db._retry`).
- **Professeur** : `read_event` donne aussi `histoire_suivie` (cet épisode, l'état actuel, les autres épisodes, les histoires liées).

### Fiabiliser et explorer (13 novembre, nuit)

- **Cause de l'erreur « file is not a database »** : une seule connexion SQLite était partagée par tous les fils d'exécution (serveur, import, enquêtes) avec `check_same_thread=False`, alors que `sqlite3.threadsafety == 1` l'interdit, et certains appels se faisaient hors verrou (`histoires.init`, `kb.init`).
  - Reproduit sur une base de test : erreurs en rafale et plantage du processus (code 139).
  - Correction : une connexion par fil (`threading.local`), mode autocommit, écritures en `BEGIN IMMEDIATE` (`db.x`, `db.many`), WAL réglé une seule fois.
  - La reconnexion automatique est retirée. Test `tests/test_db.py` (5 fils, 1 000 écritures, sans erreur).
- **Attributions** : `editorial.is_primary_for` n'accepte une page officielle comme source primaire que si elle émane de l'acteur de l'histoire (ou de l'institution qu'elle nomme, table `INSTITUTIONS`) et si elle date de l'histoire (± 4 jours).
  - Cause : tout résultat « officiel » à peine ressemblant était accepté (billet de la Banque mondiale pour l'AIE, PDF du FMI de 1999 pour la BCE).
  - L'étiquette affichée est `card.attribution`.
- **Données du Desk avant la presse** (`veille/donnees.py`) :
  - choix des séries par histoire : taux, prime de terme Kim-Wright, pétrole, crédit, actions, change, BCE, bitcoin ;
  - valeurs à la date, une semaine, un mois et trois mois avant, plus haut et plus bas sur 100 jours ;
  - source `role="donnees"`, chiffres « vérifiés » ;
  - `card.donnees` garde les séries ;
  - catalogue `/api/live/catalog`, séries `/api/live/series/{id}?start&end` (FRED et BCE, point-in-time via kb).
- **Historique financier dans les données du Desk** : `donnees.company_lines` ajoute pour une société les quatre dernières périodes déposées (SEC XBRL ou ESEF), disponibles à la date : chiffre d'affaires, résultat opérationnel, résultat net, dette, trésorerie. Le concept le plus récent est retenu, et le trimestre plutôt que le cumul.
- **Limites de démonstration** (`analyse.LIMITES`, reprises par l'analyse, la mémoire, l'enquête et la contre-lecture) : anticipations de taux directeurs (futures ou OIS absents), prime de terme, causalité tirée de comparables imparfaits, une semaine n'est pas une tendance.
- **Révision** :
  - `enquete.critique` : contre-lecture systématique en fin d'enquête, avec `conclusion_initiale` et `retraits` ; Renault dit désormais « rien ne permet de conclure » sur l'effet du retour en investment grade ;
  - `histoires.revise` : entrée de type « révision », datée du jour, avec titre neutre ;
  - histoires nettoyées : les Treasuries détachées de l'histoire Fed (`detach`) ; Cisco, Vylor et Strategy dissoutes (`dissolve`) ; les 4 liens génériques retirés ; la règle des liens exige un mécanisme à l'œuvre dans les faits.
- **Forme** :
  - titres courts (`analyse.retitle`, 72 caractères visés), sans « selon » ;
  - attribution en étiquette ;
  - l'écart entre deux taux est calculé en points de base.
- **Événements réanalysés avec les nouvelles règles** (`editorial.reanalyse`, même identifiant) : AIE, BCE, Treasuries.
- **Interactivité** :
  - `web/src/design/Explorer.tsx` : périodes (autour de l'événement, 3 mois, 1 an, 5 ans), un panneau par série ou superposés, ajout et retrait de séries, survol, mesure entre deux dates avec calcul affiché, écart 10 ans − 2 ans calculé ; repère daté de l'événement ; ce qui suit l'événement est ombré ;
  - le mécanisme `series_chart` utilise l'explorateur, cadré sur l'événement ;
  - la page d'événement a une section « Explorer les données » (`/embed/explore/:id`) et un bouton « Ouvrir l'atelier » ;
  - l'atelier `/#/atelier/:id` (`Atelier.tsx`) réunit l'explorateur, les chiffres et leur nature, les sources, l'enquête (avec ses retraits) et le professeur, sans question imposée.

### Expérience éditoriale (13 novembre, soir)

- **Rédacteur en chef** (`veille/redaction.py`, colonne `events.page`) :
  - `compose(event_id)` lit la carte, les chiffres (avec leur nature), les sources (extraits ciblés des documents longs), les données du Desk, l'enquête et l'histoire suivie ;
  - il produit une page : idée centrale, profondeur (simple ou riche), rubrique et zone, titre, chapeau, statut de confirmation et sa phrase, visuel central, blocs (texte, concept, lecture, acteurs, inconnues, visuel), chiffres clés, pistes ;
  - garde-fous en code : nouveaux chiffres vérifiés mot pour mot (`verify_figures_multi`), calculs déclarés (`compute`), tout nombre affiché contrôlé (une correction, puis retrait), chapeau et titre jamais vides (repli sur la carte), « confirmé » seulement avec une source primaire, visuels validés par le catalogue ou l'existence des séries ;
  - une page vérifiée publie un événement retenu pour un nombre non sourcé de la carte ;
  - `ensure_page` : composition, sinon page simple sans modèle (`simple_page`), jamais de page vide ; effort « medium » en automatique, « high » à la demande d'Ali ;
  - appelé par `editorial.publish` et par l'import.
- **Rendu** (`web/src/design/EventPage.tsx`, route `/#/e/:id`) :
  - en-tête (rubrique, date, statut, attribution), titre, chapeau ;
  - visuel central et chiffres clés ;
  - blocs avec « Approfondir » ;
  - colonne : histoire, sources, pistes, atelier ;
  - le professeur passe par la barre de question du bandeau d'origine (`desk:ask`), s'ouvre dessous, et reçoit la page lue et ce que le lecteur manipule (`objets_ouverts.ce_que_le_lecteur_manipule`, `read_event.page_lue_par_ali`).
- **Nouveaux mécanismes** : `controle` (participation et seuils du droit français, part des titres restants nécessaire pour 90 %) et `ipo` (capitalisation implicite, valeur offerte, multiple d'un revenu, selon le prix).
- **Explorateur** : période, annotations et mesure choisies par le rédacteur ; il remonte son état ; étiquettes d'annotation étagées.
- **Histoires** :
  - `histoires.narrate(tid)` (colonne `threads.page`) écrit un récit (où en est la situation, épisodes, hypothèses, à suivre), sans allusion aux révisions ni à la lecture des sources ;
  - `StoryPage.tsx`, route `/#/h/:id`.
  - L'accueil reprend le récit et les pages composées. Les liens de l'accueil mènent aux nouvelles pages ; l'ancienne vue d'événement de `/dc/` n'est plus liée.
- **Sources primaires retrouvées** :
  - `editorial._edgar_fts` (recherche plein texte EDGAR : S-1, 424B4, 8-K, SC TO…) pour tout acteur qui dépose à la SEC ; le S-1/A d'Anthropic a ainsi été retrouvé ;
  - `analyse.long_excerpt` lit le début et les passages les plus denses des documents longs ;
  - lecture du document principal désigné par l'URL.
- **Lecture des nombres** : virgule décimale française (69,3), mots dans le nombre (« 13,086,672,593 shares »), montants entre parenthèses (pertes) ; les écarts entre deux taux sont en points de base, y compris dans les cartes existantes.
- **Sources secondaires** : elles ne sont plus jamais jointes aux événements (agrégateurs et blogs restent de la détection).

### Cohérence et finition (13 novembre, fin de journée)

- **Une seule base factuelle :**
  - l'accueil, le bandeau, l'histoire (titres d'épisodes), l'atelier et le professeur lisent la page composée (`events.page`) avant la carte brute ;
  - `catalog.REGLES` donne au rédacteur et au narrateur le droit applicable (seuils de contrôle, retrait obligatoire à 90 % avec ses conditions, part non détenue ≠ flottant).
- **Fnac Darty :** 69,3 % vérifié ; seuil de 90 % présenté avec ses conditions légales ; les 30,7 % non détenus ne sont pas assimilés au flottant.
- **Interface :**
  - le fil occupe la colonne gauche sous la une ;
  - libellés courts (Haiku) pour les chiffres clés, et libellés autorisés à passer à la ligne ;
  - sources dédoublonnées ;
  - plus d'indicateur inutile au repos (écart au milieu, choc nul) ;
  - axes des graphiques sans date coupée ;
  - chiffres de l'atelier mis à l'échelle (825 M d'actions, 212,7 Md$) ;
  - sur mobile : métadonnées du fil qui passent à la ligne, étiquettes des parties masquées, plus de barre de défilement sous le visuel.
- **Boussole du produit :** en tête de PRINCIPES.md.

### Veille interrompue le week-end du 14-15 novembre : diagnostic et correctifs (16 novembre)

- **Cause : le Mac était fermé** (veille « Clamshell Sleep » dans `pmset -g log`). Il n'a été pleinement éveillé que 7 min le samedi et 1 h 50 le dimanche. Ni le budget (9 $ dépensés dans le mois) ni l'agent launchd (chargé) n'étaient en cause.
- **Ce qui a aggravé la panne :**
  - les passages commencés juste avant la fermeture restaient figés, puis échouaient au réveil (DNS absent pendant les réveils techniques « DarkWake ») ;
  - le passage suivant attendait 3 h après le début du passage raté ;
  - le passage du dimanche 12 h 59 tournait dans le serveur, que l'application a arrêté pendant la veille du Mac.
- **Correctifs :**
  - `veille/sante.py` porte la règle commune au serveur et à launchd : un passage est dû si le dernier passage *réussi* a plus de 3 h, avec un nouvel essai 15 min après un échec. Avant de commencer, un test réseau note « hors ligne » au lieu d'échouer au milieu. Un passage sans fin depuis plus de 2 h est compté comme abandonné.
  - Agent `~/Library/LaunchAgents/local.desk.veille.plist` : toutes les 15 min, `caffeinate -i python -m veille.run --if-due`, lancé aussi au chargement.
  - Alerte (`/api/veille/sante`) :
    - bannière en tête de l'accueil et bandeau sous l'en-tête des autres pages au-delà de 6 h sans passage réussi ;
    - quatre cas sont distingués : non exécuté (rien lancé, machine en veille ou agent arrêté), en échec (tentatives et dernière erreur), en cours (reprise), et réussi sans publication (pas d'alerte, seulement l'état du fil) ;
    - le détail par passage est dans Qualité.
- **Limite :** tant que la collecte tourne sur le Mac, une machine fermée ne fait pas de veille. `caffeinate` n'empêche pas la veille capot fermé. Le choix d'un hébergement (collecte, analyse, publication) reste à faire.

### Lecture de banquier d'affaires (16 novembre)

- **`veille/lecture.py`** porte la hiérarchie des angles et les grilles par nature d'événement. Ils sont partagés par le tri, l'analyste (`ANALYSIS_SYSTEM`) et le rédacteur en chef (`PRINCIPES`).
- **Rubriques :** treize rubriques, plus de rubrique « autre » ; les anciens événements ont été reclassés.
- **Sélection (`editorial.select`) :**
  - bonus d'angle : +0,8 pour le cœur, +0,6 pour le complément, −0,4 pour le contexte ;
  - au plus deux sujets macro ou marchés par passage, sauf note ≥ 8,5.
- **`veille/cours.py` :**
  - cours de clôture du jour par recherche web : un passage cité mot pour mot est vérifié, puis conservé dans la table `quotes` ;
  - capitalisation, VE (dette nette au dernier bilan), CA et EBITDA sur douze mois glissants, VE/EBITDA, VE/CA, P/E, calculés à partir des dépôts SEC XBRL ;
  - pas d'historique de cours ;
  - limite : les sociétés ESEF (Europe) n'ont pas encore de multiples ;
  - limite : la source du cours vient de la recherche, pas d'un fournisseur sous licence.
- **`donnees.pack` :**
  - un sujet d'entreprise ne reçoit plus de courbes de marché ; il reçoit son historique déposé, son cours et ses multiples ;
  - statistiques macro (CPI, CPI sous-jacent, PCE sous-jacent, chômage, emplois, PIB) avec glissements calculés et délais de publication (pas de fuite temporelle).
- **FRED :** une observation n'est plus réputée disponible avant que le Desk l'ait vue.
- **Mécanismes `transaction` et `resultats` :**
  - `transaction` : multiple payé selon le prix et les synergies ;
  - `resultats` : pont du résultat entre effet croissance et effet marge, avec une marge supposée à faire varier.
- **`veille/precedents.py` :** des candidats sont proposés, chacun est vérifié par un extrait cité, et le résultat est conservé dans `events.precedents`. Un bloc « precedent » est obligatoirement accompagné des différences qui limitent l'analogie.
- **`veille/suite.py` :** « Depuis cette analyse », calculé à la lecture. Il couvre les épisodes suivants, les événements ultérieurs sur la société, et les séries de la page depuis la valeur qu'elle avait lue.
- **Lisibilité :** arrondis communs (`readDec`, `deskReadDec`) et libellés courts explicites (40 caractères).

### Contrôles financiers et règle « informer et enseigner » (16 novembre, après-midi)

- **Multiples (`cours.valuation`) :**
  - chaque composante est exposée : cours et séance, actions, dette nette détaillée, VE, CA, EBITDA ;
  - les ajustements sont explicites : EBITDA hors rémunération en actions, dette locative IFRS 16 ;
  - des contrôles de cohérence avec l'historique sont faits (EBITDA de l'exercice précédent, actions contre moyenne diluée, trésorerie, cours déjà relevés). Ils signalent un écart « à vérifier » sans invalider le multiple.
- **Cisco corrigé (24,1x au lieu de 25,5x) :**
  - le concept le plus récent l'emporte (« Revenues » s'arrêtait en 2018) ;
  - l'amortissement des incorporels acquis, déclaré à part, est ajouté une fois, sans double compte (Nvidia).
- **Sociétés européennes (ESEF/IFRS) :**
  - même calcul sur comptes annuels ;
  - comptes trop anciens : capitalisation seule ;
  - activité de financement consolidée (Renault) : pas de VE ;
  - résultat d'exploitation non standard (Fnac Darty) : VE/CA seulement.
- **Rail « Valorisation » des pages d'événement :** calculé à la lecture, sur le cours déjà trouvé.
- **Quota macro retiré :** la préférence pour l'entreprise passe par le bonus d'angle.
- **Doublon Anthropic :** l'événement du 16 novembre est fusionné et son histoire dissoute ; la presse du 14 au 16 est remise en file. `editorial._primary_used` empêche un document primaire déjà utilisé d'ouvrir un nouvel événement.
- **`lecture.INFORMER_ENSEIGNER` :**
  - la règle centrale est dans la boussole, l'analyste et le rédacteur ;
  - un multiple dit ce qu'il signifie ;
  - une décomposition dit ce qu'elle révèle ;
  - les marges sont nommées.

### Article interactif Nvidia (Claude Design) et mécanismes de valorisation (16 novembre, soir)

- **Source :**
  - le gabarit de Claude Design est repris tel quel dans `design/src/Desk Article Nvidia.template.html` ;
  - les captures et le LISEZ-MOI sont dans `design/src/nvidia/` ;
  - l'export ne contenait pas la logique : elle est écrite dans `design/article_logic.js`.
- **`design/build_article.py`** produit `web/public/dc/article-nvidia.html`, avec les ressources de l'accueil (moteur, React, polices locales). Chaque modification du gabarit y est listée et vérifiée :
  - données du Desk au lieu des chiffres écrits en dur ;
  - libellés de l'écart pondéré et de la réaction du marché ;
  - fiche « Réaction du marché » ajoutée ;
  - chevauchements corrigés ;
  - `style-hover` rendu en CSS (le moteur l'ignore) ;
  - attributs camelCase encodés comme dans l'export de l'accueil.
- **Limite du moteur :** une valeur interpolée dans un `<text>` SVG est enveloppée d'un `<span>` HTML, invisible. Ces valeurs sont donc passées comme fragments React (`T()` dans la logique).
- **Corrections de méthode** (`web/src/live/models.js`, partagé par l'article et les mécanismes) :
  - EBITDA réel (comptes SEC), et passage de la valeur d'entreprise à la capitalisation par la trésorerie nette ;
  - lecture inverse par DCF résolu, flux intermédiaires compris : 16,0 % au lieu de 21,1 % ;
  - scénarios valorisés par le même DCF : exécution par la croissance et la marge, incertitude par une prime de taux, multiple de sortie commun ;
  - l'écart pondéré est étiqueté comme découlant des réglages.
- **`veille/reaction.py` :**
  - rendement anormal ajusté du marché sur la fenêtre 11→13 nov. : −5,5 % contre le S&P 500, soit environ −232 Md$, et −4,8 % contre le fonds SMH ;
  - limites dites (bêta non estimé, autres nouvelles, contamination de la référence).
- **`veille/article.py` et `/api/veille/article/{id}` :**
  - l'événement Nvidia redirige vers l'article (`?page=1` garde la page standard).
- **`cours.valuation`, ajouts :**
  - conversion en trésorerie (flux disponible ÷ EBITDA) ;
  - amortissements reconstitués à partir de leurs composantes quand le total manque (AMD, Broadcom) ;
  - garde-fou des douze mois glissants ;
  - exercice précédent recalculé avec les mêmes concepts.
- **Catalogue, quatre mécanismes :** `lecture_inverse`, `scenarios`, `comparables`, `precedent_compare`.
  - Le rédacteur les choisit seulement quand l'événement pose une question de valeur.
  - `redaction._enrich` les retire si les données manquent (valorisation, comparables calculés, précédent vérifié).
- **Accueil :** anneau « Notions comprises », pastilles de notions, cartes de révision et lexique retirés du gabarit, et non plus masqués.

### Parcours d'apprentissage généralisé (16 novembre, nuit)

- **Principe :** une piste concrète (« Et si… ? ») → une manipulation → les données réagissent → trois phrases calculées (ce que ça démontre, ce que ça implique, la limite).
  - Curseurs sous « Régler toi-même », méthode sous « Méthode et limites », repliés.
  - Aucun quiz, aucun chiffre écrit par un modèle de langage dans ces explications.
- **`web/src/live/models.js` :** pistes et explications par mécanisme, partagées par l'article Claude Design et les pages React.
  - `inversePistes`/`inverseExplain` : lecture inverse du multiple ;
  - `resultatsPistes`/`resultatsExplain` : effet volume et effet marge ;
  - `mixPistes`/`mixExplain` : modèle économique, effets mix et taux ;
  - `compPistes`/`compExplain` : valeur au multiple d'un pair ;
  - `scenPistes`/`scenExplain` : pondération.
- **Nouveau mécanisme `modele_economique` :** chiffre d'affaires et marges par activité.
  - Pour les résultats, `redaction._add_business_model` lit le compte de résultat publié (lignes REVENUE et COST OF SALES de la source primaire, citées telles quelles) et calcule les marges brutes par activité. Il ajoute le bloc sans intervention.
  - Sans tableau ventilé, aucun bloc.
- **Rédacteur en chef :** il assemble les blocs selon la nature de l'événement (résultats : resultats, modele_economique, lecture_inverse ; transaction : transaction, comparables ; gouvernance : scenarios, lecture_inverse, precedent_compare).
- **Article Nvidia :**
  - pistes par section ;
  - section 2 chiffrée (multiples du Desk pour Nvidia, AMD et Broadcom, valeur au multiple d'un pair), facteurs en qualitatif, la barre découpée est retirée ;
  - un seul bandeau fixe ; écart pondéré affiché une fois ; fiches et scénarios en trois colonnes ; note de conception retirée ; méthode et curseurs repliés.
- **Fiabilité :**
  - les longues compositions passent en flux (`llm.call`, max_tokens > 8 000), après un délai dépassé sur Cisco ;
  - `_resolve_visual` accepte un `params_json` déjà décodé dans un bloc visuel.

### Points ouverts

- **Golfe :** pas de source officielle accessible. Choix à faire par Ali : accès licencié (Argaam, LSEG) ou communiqués diffusés par les fils.
- **Le professeur** répond encore trop longuement sur l'accueil.
- **Fait le 13 novembre au soir :**
  - **Vues servies par le composant d'origine** dans `/dc/` :
    - accueil (événement phare de la veille, fil, dossier Oracle) ;
    - vue dossier Oracle (`#/dossier/oracle`), chiffres liés aux faits du Desk ;
    - page d'événement (`#/e/<id>`) ;
    - Mes recherches (`#/r`).
  - **Code :** le pont de données est dans `design/dc_bridge.js` (fonctions communes) et `design/dc_methods.js` (méthodes ajoutées à la classe d'origine) ; `design/build_home.py` les insère et vérifie chaque remplacement.
  - **Nature de chaque chiffre :** vérifiée, calculée ou saisie à la main ; elle s'affiche au survol, et en clair pour une saisie non vérifiée (clôture du 2 novembre, 119,22 $).
  - **Restent dans l’ancien habillage :** la source surlignée (`/#/e/<id>/source`), Qualité (`/#/veille`) et les chapitres Oracle 3 à 5 (`/#/s/oracle…`).

## 1. Ce qu'est le projet, en une phrase

Un environnement financier personnel où chaque chiffre vient d'une source primaire datée, consultée « à une date » (point-in-time). On y trouve des analyses éditoriales manipulables, un professeur IA outillé, et un mode travail où l'on retrouve documents, données et modèle.

## 2. Architecture et rôle de chaque dossier

```
desk/
  ingest/                 scripts d'ingestion, séparés de l'application, rejouables
    common.py             cache HTTP local (data/cache), sha256, masquage des clés dans les URL
    fred.py               FRED/ALFRED : un vintage par instantané ; dates de 1re publication exactes avec FRED_API_KEY
    edgar.py              SEC EDGAR, plusieurs sociétés : index, documents, XBRL companyfacts (exige SEC_USER_AGENT)
    releases.py           communiqués Fed/FDIC/Trésor (versions archivées au moment de la publication si besoin)
    textify.py            HTML → blocs ancrés (b00042…) pour citer un passage précis
    build.py              construit data/evidence/desk.db + miroir JSONL ; ~554 contrôles ; s'arrête au premier échec
    run_all.py           enchaîne les quatre étapes
    curation/*.json       ce qu'on extrait : instantanés, séries, dépôts, communiqués, faits, événements, entités
  data/
    cache/                téléchargements bruts (versionnés, URL de clés masquées) : rejouer sans réseau
    evidence/             couche de preuves construite (SQLite + JSONL)
    memory/               mémoire personnelle : dossiers, notes, positions, conversations (NON versionné)
  server/                 API FastAPI
    app.py                routes ; toute lecture exige as_of (instantané) ; politique de cache HTTP
    evidence.py           lecture point-in-time (faits, séries, documents, événements, entités, recherche, diff)
    calc.py               calculs Python nommés (duration, convexité, rendement d'obligation, décote…)
    professor.py          orchestration : outils, boucle, flux SSE (ask_events), contrôle temporel
    verify.py             contrôle des chiffres : rattachement à une métrique (valeur, définition, unité, période) + fuites
    providers/            interface LLM neutre ; anthropic_provider.py (défaut), replay.py (tests)
    rules/professor.md    règles du professeur (format ouvert, indépendant du fournisseur)
    model_template.py, export_xlsx.py   modèle SVB (HyperFormula côté client) et export Excel
    memory.py             stockage JSON de la mémoire
  web/                    interface React + Vite
    src/desk3/            NOUVELLE IDENTITÉ : App3 (Une, analyse, mode travail), fed.tsx, oracle.tsx, lib.tsx, d3.css
    src/proto/            prototypes A/B ; kit.tsx contient des briques réutilisées par desk3 (professeur, chiffres, actions)
    src/pages, components ANCIENNE INTERFACE V0 (fil, entités, workspace tableur SVB, dossiers, mémoire)
  tests/                  30 tests pytest (preuves, point-in-time, API, professeur via fournisseur replay)
  *.md                    documents : voir § 9
```

## 3. Lancer, ingérer, tester

```bash
cd ~/desk
cp .env.example .env      # SEC_USER_AGENT, FRED_API_KEY, ANTHROPIC_API_KEY, LLM_MODEL (défaut claude-opus-5-5)
make setup                # venv + dépendances Python, npm ci
make ingest               # rejoue depuis data/cache (sans réseau) et reconstruit la couche de preuves
make run                  # construit l'interface et sert http://127.0.0.1:8000
make test                 # 30 tests
```

- `make ingest-refresh` retélécharge tout (réseau, SEC et FRED identifiés).
- `make dev` lance Vite à chaud sur :5173, avec l'API sur :8000.
- Après une modification de `server/` ou de `.env`, il faut relancer le serveur : uvicorn tourne sans rechargement automatique.
- **Ajouter un sujet** : compléter `ingest/curation/*.json` (dépôts, faits avec `row_regex` ou `block_regex`, `occurrence`, `scale`, calculs, événements, entités), lancer `make ingest`, puis écrire `web/src/desk3/<sujet>.tsx` (chapitres et scènes) et l'enregistrer dans `SUBJECTS` (App3.tsx).

**Instantanés**

| Cas | Identifiant : date |
|---|---|
| SVB | A : 27/02/2023 · A2 : 09/03/2023 · B : 17/03/2023 |
| Fed | F1 : 28/07/2026 · F2 : 16/09/2026 · F3 : 10/11/2026 |
| Oracle | O1 : 01/11/2026 · O2 : 04/11/2026 |

L'instantané est une date globale : à F3, tout ce qui a été publié avant est visible, y compris SVB.

**Cache HTTP** : la page et l'API sont servies en `no-store`, les fichiers `assets/*-<hash>` en `immutable`. Si un navigateur a gardé une ancienne page avant ce correctif, un seul rechargement forcé peut encore être nécessaire, une fois.

## 4. État de chaque écran

| Écran | Adresse | Identité |
|---|---|---|
| La Une | `#/` | **Nouvelle** |
| Analyse Fed | `#/s/fed` | **Nouvelle** |
| Analyse Oracle | `#/s/oracle` | **Nouvelle** |
| Mode travail | `#/w/fed`, `#/w/oracle` | **Nouvelle** |
| Chapitre pilote Oracle | `#/s/oracle/coupon` | **Nouvelle**, voir PILOTE.md |
| Tiroir du professeur (Une, analyse) | — | **Nouvelle**, avec des briques de `proto/kit` |
| Recherche ⌘K | superposition | Ancienne (prototypes) |
| Explorer, fiches d'entités | `#/a/explore`, `#/a/e/…` | Ancienne (prototype A) |
| Mes recherches | `#/a/research` | Ancienne (prototype A) |
| Cas SVB (analyse) | `#/a/s/svb` | Ancienne (prototype A) |
| Dossiers et « ce qui a changé » | `#/dossiers`, `#/dossier/…` | Ancienne (V0) |
| Mémoire, exercices « compris » | `#/memory` | Ancienne (V0) |
| Workspace tableur SVB | `#/workspace` | Ancienne (V0) |
| Prototypes A et B | `#/a`, `#/b` | Ancienne, conservés pour comparaison |

## 5. Principes de design validés

- **Direction** : éditorial financier × laboratoire interactif. Références : FT Visual Journalism, The Pudding, Bartosz Ciechanowski.
- **Contre-exemple** : le dashboard sombre façon crypto. On n'en garde que le niveau de finition.
- **Pas d'article linéaire** : les chapitres se parcourent librement, et la scène graphique est le centre de l'expérience.
- **La scène s'agrandit** jusqu'à un environnement de travail complet : documents, données, professeur, outils.
- **La couleur porte un sens** : encre pour l'observé, cobalt pour ce qui se manipule, ocre pour une hypothèse, rouge sourd pour une perte ou une alerte.
- **Typographie** : Newsreader (titres, récit, grands chiffres) et IBM Plex Sans Condensed (chiffres, axes, commandes).
- **Fond clair par défaut**, encre en option.
- **Simplicité d'usage, jamais de simplification de la finance** :
  - complexité révélée progressivement ;
  - fraîcheur des données, hypothèses et avertissements visibles quand ils influencent l'analyse ;
  - le reste au clic, via le petit carré de provenance.
- **Aucun identifiant technique à l'écran.** Les chiffres sont au format français ; la valeur exacte apparaît au survol.
- **Estimer avant de révéler**, parfois. La réponse n'est visible nulle part avant l'estimation.
- **Actions du professeur** (Explique-moi, Challenge-moi, Fais-le avec moi) : au survol ou à la sélection d'un passage seulement. Il affiche ce qu'il fait, puis répond au fil de l'eau.
- **Liens entre dossiers argumentés économiquement**, jamais mécaniques. Par exemple : taux sans risque + spread, plutôt que « la Fed a monté, donc Oracle paie plus ».

## 6. Défauts connus

### Rigueur

1. Le contrôle des fuites temporelles repose sur des dates et une liste de termes ; une fuite paraphrasée peut passer. Il n'a jamais été éprouvé sur les sujets 2026.
2. Le contrôle des chiffres reste heuristique. Les petits entiers sans unité (≤ 12) ne sont pas contrôlés, et une coïncidence de valeur peut valider à tort. Le rattachement à la métrique dépend de la qualité des libellés des faits.
3. La clôture d'Oracle du 2 novembre (119,22 $) est une saisie manuelle : aucune source primaire libre n'a été trouvée.
4. Les calculs faits dans le navigateur (taux réel, inflation sur un an, rendement au curseur, décotes de la Une) sont des « données calculées » affichées avec leur formule. Ils ne passent pas par `server/calc.py` ; le rendement est validé par le même calcul côté serveur au build.
5. Taux réel = borne haute en fin de mois − inflation sur un an du mois. C'est une convention, non une mesure ex ante.
6. Les dates de publication des communiqués FDIC sont à la journée (réputés à midi, heure de New York).
7. Option Care est validé, mais aucune donnée n'est ingérée.

### Usage

1. La recherche, Explorer, Mes recherches, le cas SVB, les dossiers, la mémoire et le workspace tableur n'ont pas la nouvelle identité. Le parcours sort donc de la maquette.
2. Pas de modèle éditable pour la Fed et Oracle : seulement la scène, les données et l'export CSV. Le modèle tableur et l'export Excel n'existent que pour SVB.
3. Le mode travail liste les documents de tous les chapitres, sans regroupement. Le défilement vers le passage surligné dépend du navigateur.
4. Garder une recherche et voir « ce qui a changé » ne sont pas encore branchés sur les sujets 2026.
5. Le professeur peut répondre longuement en mode « Explique-moi » (beaucoup d'appels d'outils, plus de 30 secondes).
6. Le mobile n'est pas testé.

### Finition

1. ~~Rendu Markdown sommaire~~ : corrigé (titres, listes, tableaux).
2. Certaines scènes laissent de l'espace vide en hauteur ; les légendes en fin de courbe peuvent se chevaucher sur les petits écrans.
3. ~~Signe moins « - »~~ : corrigé (« − »).
4. La transition vers le mode travail n'est animée que sous Chromium (View Transitions).
5. La structure du capital d'Oracle : la barre principale est peu lisible à cause des proportions. Une loupe a été ajoutée, à affiner.
6. Quelques libellés de l'ancienne interface parlent encore « d'instantané ».

## 7. Prochaines étapes, à ne pas commencer sans validation

1. Recueillir les retours d'Ali sur le chapitre pilote Oracle (PILOTE.md), en conditions réelles.
2. Corriger d'après ces retours, sur la Une, l'analyse et le mode travail.
3. Généraliser l'identité aux écrans restés anciens : recherche, explorer et fiches, mes recherches, dossiers et « ce qui a changé », mémoire. Réintégrer SVB comme sujet `desk3`.
4. Modèle éditable dans le mode travail pour les sujets 2026 (HyperFormula), avec export Excel et onglet Sources.
5. Construire Option Care (8-K, DEFM14A) sans supposer de structure de dette, en séparant données contractuelles et scénarios.
6. Éprouver le professeur sur les sujets 2026 : batterie de questions, fuites par paraphrase, rattachement des chiffres.
7. Plus tard seulement : la veille automatisée.

## 8. Points d'attention pour la session suivante

- Ne jamais afficher de clé. Les URL sont masquées (`api_key=REDACTED`) dans le cache et dans les erreurs.
- `SEC_USER_AGENT` contient le nom et l'email d'Ali, à n'utiliser que pour la SEC.
- `data/memory/` est personnel et non versionné. Un dossier et un journal de test y restent depuis les premiers essais.
- La méthode d'Ali : présenter, attendre la validation, avancer par paliers. Ne pas généraliser sans accord.

## 8 bis. Veille (Desk vivant, 12 novembre 2026)

- **Architecture et coûts** : voir VEILLE.md. Code dans `veille/`. Base locale `data/veille/veille.db`, non versionnée.
- **Écrans** :
  - `#/` le fil (remplace la Une, encore accessible en `#/une`) ;
  - `#/e/:id` l'événement ;
  - `#/e/:id/source` la source, avec la citation surlignée ;
  - `#/r` mes recherches ;
  - `#/veille` la qualité et le budget.
- **Anciens écrans** : retirés de la navigation ; leurs routes restent accessibles.
- **Professeur** :
  - outils `read_event` et `search_event_source` ;
  - une conversation par événement ;
  - coût réel enregistré à chaque appel ;
  - le contrôle des fuites temporelles ne s'applique pas aux événements.
- **Commandes** :
  - `python -m veille.run` lance un passage à la main ;
  - `DESK_VEILLE_AUTO=0` coupe l'ordonnanceur du serveur ;
  - `DESK_VEILLE_CAP_USD` règle le plafond.

## 9. Documents du dépôt

| Document | Contenu |
|---|---|
| README.md | installation et variables d'environnement |
| INVENTAIRE_DONNEES.md | inventaire initial (SVB) |
| SUJETS_PROPOSES.md | inventaire des sujets 2026 |
| LIMITES.md | ce qui n'est pas fait, approximé ou à valider (V0) |
| TESTS.md | compte rendu des tests (V0) |
| PROTOTYPES.md | prototypes A et B |
| DIRECTION_ARTISTIQUE.md | direction artistique |
| MAQUETTE.md | maquette actuelle |
| PASSATION.md | ce document |
