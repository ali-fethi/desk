# Desk : dossier de conception

Le Desk est une plateforme personnelle d'intelligence financière. Chaque article doit, à parts égales, informer sur l'actualité et apprendre à raisonner en finance (investment banking, equity research).

Ce dossier contient tout ce qu'il faut pour analyser la conception sans l'exécuter.

## Contenu

- `captures/` : captures d'écran des pages, dans l'ordre de lecture.
  - `accueil-*` : page d'accueil (Desk v11).
  - `dossier-oracle-*` : un dossier existant (Oracle, levée de 20 Md$).
  - `article-nvidia-*` : nouvel article interactif (démission de Jensen Huang).
- `code/` : code source complet de chaque page, en texte (modèle HTML + logique JavaScript).
- Ce fichier : intention, système visuel, modèle de calcul et choix à discuter.

## 1. Système visuel commun

- Fond pêche clair `#FBF4EE`, cartes blanches, bordure `#EADFD4`, rayon 10 px, ombres quasi nulles.
- Encre `#1A1410`. Orange `#F06A2A` réservé aux données, aux étiquettes et à l'action principale. Rouge `#C2361D` pour les écarts négatifs, vert `#1E8A5A` pour les bonnes réponses.
- Typographies : Newsreader (titres, texte de lecture), Geist (interface), Geist Mono (formules).
- En-tête collant : logo, retour au fil, barre « Demander » qui ouvre le professeur (un modèle de langage qui reçoit le contexte de la page).
- Titres très grands, pleine largeur. Contenu structuré en sous-titres et puces, pas en blocs de texte.

## 2. Accueil (Desk v11)

- Bandeau défilant de chiffres de marché.
- Dossier en cours (Oracle) : titre, résumé, bulles proportionnelles (capex 55,66 Md$ contenant le flux d'exploitation 31,98 Md$ ; le croissant restant est le trou de 23,68 Md$ ; à côté, la levée 10 + 10 Md$). Survol : explication ; clic : partie du dossier.
- Graphique trimestriel annoté (capex, flux d'exploitation, flux disponible) avec infobulle.
- Sommaire des 5 parties avec statut (à lire, lu, compris).
- Colonne droite : anneau « Notions comprises », pastilles de notions ouvrant une fiche (définition, chiffre réel, partie source ; floutée si pas encore vue), carte de révision à retourner, fil des cas récents.

## 3. Article Nvidia : intention

Question d'analyste : **quelle part des 3 925 Md$ de capitalisation dépend de Huang ?**

Principes demandés :
- L'apprentissage est dans l'article, pas dans une section à part.
- L'interaction est au cœur : quand on change une hypothèse, chiffres, explication et conclusion changent ensemble.
- Aucun parcours imposé, ni quiz, ni score. Lisible en 30 secondes ou explorable 20 minutes.
- Distinction visuelle de la provenance de chaque information.
- Peu de texte, français simple, chaque terme défini au moment où il apparaît.
- Le professeur voit ce que l'on manipule.

### Code de provenance

| Type | Rendu |
|---|---|
| Vérifié ou confirmé | chiffre souligné d'un trait plein, pastille « Vérifié » ou « Confirmé par Nvidia » |
| Rapporté, non confirmé | souligné en pointillés, italique, carte à bordure pointillée |
| Calculé | texte orange foncé `#B4440F` en gras |
| Hypothèse réglable | fond pêche `#FFE4D2`, valeur d'un curseur |
| Terme défini | souligné pointillé orange, clic = définition en ligne |

### Faits utilisés (aucun autre)

- 12 nov. 2026 (confirmé par Nvidia) : Huang démissionne de ses fonctions de président, directeur général et administrateur. Colette Kress, directrice financière, assure l'intérim. Harvey Jones est nommé président non exécutif du conseil. Enquête indépendante du conseil en cours, sans date de fin.
- 13 nov. (vérifié) : action −2,01 %, clôture 162,85 $, capitalisation ≈ 3 925 Md$.
- Valorisation (vérifié) : 19,4× l'EBITDA sur douze mois glissants, EBITDA +52 % sur un an.
- Trimestre clos le 26 juil. 2026 (vérifié) : 96,2 Md$ de chiffre d'affaires, 66,2 % de marge opérationnelle.
- 15 nov. (rapporté par CNBC, non confirmé) : Altimeter et Atreides demandent au conseil d'envisager un retour de Huang ; pétition publique sans valeur juridique.
- Précédent : Howard Schultz reprend Starbucks en janvier 2008, resté président du conseil, retour motivé par une dégradation opérationnelle.

### Structure de la page

1. **Titre et faits** : 5 cartes datées avec leur provenance.
2. **La question** (bloc sombre) : réponse en direct, « X Md$ exposés à Huang, soit Y % », et verdict comparé aux ≈ 80 Md$ effacés par le marché. Un bandeau sous l'en-tête garde cette réponse visible pendant toute la lecture.
3. **Ce que 19,4× suppose** : 4 curseurs (durée de forte croissance, multiple de sortie, marge en fin de période, taux d'actualisation). Sortie : croissance annuelle d'EBITDA exigée, croissance du chiffre d'affaires exigée, graphique en barres du chemin d'EBITDA, phrases qui se réécrivent.
4. **Pourquoi AMD ou Broadcom ne suffisent pas** : 4 facteurs à cocher (croissance, marges, risque, modèle économique). Une barre montre l'écart de multiple : chaque facteur coché sort de la « prime Huang supposée », qui devient à la fin « reste inexpliqué ». Schéma sans chiffres (pas de données AMD et Broadcom dans le dossier).
5. **Trois scénarios** : continuité, transition difficile, incertitude prolongée. Chaque carte a 4 curseurs (écart de croissance, marge, multiple, probabilité), sa formule visible, sa valeur, son écart au prix actuel et une ligne « Invalidé si ». Échelle commune en Md$ avec les points des scénarios (taille = poids), la valeur pondérée, le prix actuel et le prix d'avant le 13 novembre.
6. **Le précédent Schultz** : tableau comparatif de 3 lignes cliquables (rôle conservé, motif du retour, statut) expliquant pourquoi il ne se transpose pas.
7. **Le même principe ailleurs** (note de conception) : acquisition, introduction en Bourse, résultats.

### Modèle de calcul

Constantes :
- EBITDA implicite E0 = 3 925 ÷ 19,4 ≈ 202,3 Md$ (calculé).
- Capitalisation avant le 13 nov. = 3 925 ÷ (1 − 0,0201) ≈ 4 005 Md$ ; valeur effacée ≈ 80 Md$ (calculé).

Section « Ce que 19,4× suppose » :
- Croissance d'EBITDA exigée g = (19,4 ÷ multiple de sortie × (1 + taux)^N)^(1/N) − 1.
- Croissance du chiffre d'affaires exigée = ((1 + g)^N × 66,2 ÷ marge finale)^(1/N) − 1.
- Simplifications affichées : capitalisation traitée comme valeur d'entreprise, flux intermédiaires ignorés, marge d'EBITDA supposée suivre la marge opérationnelle.
- Réglages par défaut : 5 ans, sortie 12×, marge 66,2 %, taux 10 % → g ≈ 21 % par an.

Scénarios :
- Valeur = E0 × (1 + écart de croissance) × (marge ÷ 66,2 %) × multiple.
- Défauts (hypothèses de conception, à challenger) :
  - Continuité : 0 pt, 66,2 %, 19,4×, poids 60 → 3 925 Md$.
  - Transition difficile : −6 pt, 63 %, 17,5×, poids 25.
  - Incertitude prolongée : −2 pt, 66,2 %, 17,5×, poids 15.
- Valeur pondérée = moyenne des valeurs pondérée par les poids (normalisés à 100 %).
- Part exposée à Huang = valeur de continuité − valeur pondérée.
- Verdict : comparaison de cette part avec les ≈ 80 Md$ effacés (plus prudent, aligné ou plus serein que le marché).

### Professeur

À chaque question, il reçoit les faits, tous les réglages en cours (curseurs, valeurs des scénarios, facteurs cochés) et le dernier réglage touché. La barre de question affiche « Une question sur « [dernier réglage] » ? ».

## 4. Points ouverts à analyser

- Le modèle de scénarios applique l'écart de croissance à une seule année ; un modèle pluriannuel serait plus juste mais plus lourd.
- Les signaux « Invalidé si » et les textes des facteurs risque et modèle économique sont rédigés par la conception, pas tirés de sources.
- La section comparables est volontairement sans chiffres faute de données.
- Équilibre entre densité d'information et lisibilité en 30 secondes.
