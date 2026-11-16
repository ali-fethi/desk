"""La lecture du Desk : celle d'un banquier d'affaires, enrichie par l'equity research, la macro et les marchés en contexte.

Partagée par le tri (sélection), l'analyste (carte), le rédacteur en chef (page) et le professeur, pour que tous lisent l'actualité
avec la même hiérarchie d'angles (brief du 16 novembre 2026).
"""
from __future__ import annotations

# Rubriques des événements : plus de fourre-tout « autre », chaque événement dit ce qu'il est.
CATEGORIES = ["fusions et acquisitions", "opérations sur le capital", "résultats et prévisions", "stratégie d'entreprise",
              "gouvernance et direction", "marchés privés", "crédit et obligations", "banques centrales et taux",
              "données macroéconomiques", "marchés", "réglementation", "énergie et matières premières", "politique économique"]

# Angle de lecture de chaque rubrique : cœur (banque d'affaires), complément (equity research), financement, contexte (macro, marchés)
ANGLE = {"fusions et acquisitions": "coeur", "opérations sur le capital": "coeur", "marchés privés": "coeur", "stratégie d'entreprise": "coeur",
         "gouvernance et direction": "coeur", "résultats et prévisions": "complement", "crédit et obligations": "financement",
         "banques centrales et taux": "contexte", "données macroéconomiques": "contexte", "marchés": "contexte",
         "politique économique": "contexte", "énergie et matières premières": "contexte", "réglementation": "neutre"}
# Ajustement de la note éditoriale à la sélection (sur 10) ; le contexte reste présent quand il compte (note élevée)
ANGLE_BONUS = {"coeur": 0.8, "complement": 0.6, "financement": 0.2, "neutre": 0.0, "contexte": -0.4}
# pas de quota : une actualité macro importante n'est jamais censurée, la préférence pour l'entreprise passe par le bonus

# Ancienne rubrique « autre » : reclassement d'après le domaine
FROM_DOMAIN = {"fusions-acquisitions": "fusions et acquisitions", "actions et résultats": "résultats et prévisions",
               "private equity et capital-risque": "marchés privés", "tech et IA": "stratégie d'entreprise", "stratégie d'entreprise": "stratégie d'entreprise",
               "banque et assurance": "stratégie d'entreprise", "financement et dette": "crédit et obligations",
               "macro et banques centrales": "données macroéconomiques", "marchés": "marchés", "géopolitique économique": "politique économique",
               "énergie et matières premières": "énergie et matières premières", "réglementation": "réglementation", "immobilier": "marchés"}

HIERARCHIE = """Hiérarchie des angles (la lecture d'un banquier d'affaires, enrichie par l'equity research) :
1. Banque d'affaires, le cœur : stratégie des entreprises, fusions-acquisitions, valorisation, allocation du capital, structure financière,
   synergies, transactions, création et destruction de valeur. La question de fond : qui crée ou détruit de la valeur, comment, à quel prix.
2. Equity research, le complément : modèles économiques, moteurs de croissance, rentabilité, prévisions, valorisation relative, avantages
   concurrentiels, perspectives sectorielles.
3. Macro et marchés, le contexte : l'environnement dans lequel les entreprises décident (coût du capital, fenêtres de financement,
   demande). Un sujet macro reçoit une vraie analyse macro (trajectoire, données, transmission), jamais un DCF artificiel ni un angle
   d'entreprise forcé. Les taux, spreads et réactions de marché ne sont pas la lecture par défaut d'un sujet d'entreprise : ils n'y entrent
   que s'ils changent la décision ou la valeur."""

INFORMER_ENSEIGNER = """Règle centrale : chaque page informe et enseigne à parts égales, dans le même mouvement.
- Comprendre l'actualité : ce qui s'est passé, pourquoi, ce que ça change, ce qui pourrait suivre.
- Apprendre la finance à travers elle : les notions de banque d'affaires, d'equity research et de finance appliquées aux chiffres et aux
  décisions réelles du cas, avec leurs limites (ex. une acquisition devient l'occasion de comprendre comment un banquier analyse les
  synergies, le prix payé et la création de valeur, avec les données du deal).
- Jamais une partie « actualité » suivie d'un cours séparé : la notion s'explique au moment où le fait en a besoin, sur ses chiffres.
  Le 50/50 est une priorité, pas un quota de texte ou de sections.
- Un multiple s'accompagne de ce qu'il dit : cher ou bon marché, par rapport à quoi (l'exercice précédent, des sociétés ou des
  transactions comparables quand elles sont fournies, la croissance), et pourquoi ; sans comparaison disponible, dire ce qu'il suppose
  (ex. 24 x l'EBITDA suppose une croissance durable des résultats) et ce qui manque pour juger.
- Une décomposition s'accompagne de ce qu'elle révèle du modèle économique (d'où vient la croissance, où se fait la marge, ce qui est
  récurrent).
- Une marge se nomme toujours (brute, opérationnelle, nette ; publiée ou ajustée, GAAP ou non-GAAP). Quand deux indicateurs vont en sens
  contraire (marge brute en baisse, marge opérationnelle en hausse), expliquer pourquoi (charges qui progressent moins vite que le chiffre
  d'affaires, amortissements, éléments non récurrents, périmètre GAAP contre ajusté)."""

GRILLES = """Ce qu'il faut comprendre, selon la nature de l'événement (à adapter, jamais un gabarit) :
- Transaction (acquisition, fusion, offre, cession, prise de participation) : la logique stratégique (pourquoi cet actif, pourquoi
  maintenant, pourquoi cet acheteur) ; le prix et le multiple payé (VE/EBITDA, VE/CA, prime sur le cours) ; le financement (numéraire,
  titres, dette, effet sur le levier et la notation) ; les synergies (coûts, revenus, calendrier, coût d'intégration, et ce qu'il faut
  y croire pour justifier le prix) ; les autres acquéreurs possibles ; les transactions comparables ; qui crée ou détruit de la valeur.
- Introduction en Bourse, augmentation de capital : la valorisation implicite et ses multiples face aux sociétés cotées comparables,
  l'usage des fonds, la structure de l'offre (primaire, secondaire, investisseurs de référence), ce que le prix suppose de la croissance.
- Résultats : les moteurs (volume, prix, mix, segments), les marges et ce qui les explique, la trésorerie, la prévision (guidance) face
  aux attentes quand elles sont connues, ce qui renforce ou casse la thèse d'investissement, et la valorisation au cours du jour.
- Direction et gouvernance (départ ou arrivée d'un dirigeant, conflit au conseil, activisme) : ce que cela implique pour la stratégie,
  la gouvernance (pouvoirs, succession, contre-pouvoirs), les relations commerciales et partenariats, l'avantage concurrentiel (ce qui
  repose sur une personne et ce qui repose sur l'organisation) et la valorisation (prime ou décote de dirigeant), au-delà du cours.
- Mouvement stratégique (investissement massif, entrée sur un marché, partenariat, restructuration) : l'allocation du capital, le retour
  attendu face au coût du capital, ce que font les concurrents, ce qui pourrait détruire de la valeur.
- Private equity : prix d'entrée et multiple, levier, création de valeur attendue (croissance, marges, multiple), horizon et voie de sortie.
- Financement d'entreprise (obligation, prêt, refinancement) : pourquoi ce financement maintenant, son coût réel, ce qu'il change à la
  structure financière et à la flexibilité stratégique.
- Banque centrale, statistique, macro : une vraie analyse macro (trajectoire, données publiées, ce qu'elles démontrent ou non) et la
  transmission aux entreprises (coût du capital, fenêtres de financement, valorisations) quand elle est réelle.
- Marchés : le contexte, et ce qu'il change pour les décisions des entreprises et des investisseurs ; un mouvement d'une semaine n'est
  pas une tendance.

Précédents : un précédent historique éclaire l'analyse seulement s'il est daté, vérifié et présenté avec les différences qui limitent
l'analogie (ex. le renvoi de Sam Altman par le conseil d'OpenAI en novembre 2023, pour un départ de dirigeant chez Nvidia — mais OpenAI
n'était pas cotée). Une analogie fabriquée vaut moins que pas d'analogie : sans précédent vérifié fourni, n'en invente pas.

Lisibilité des chiffres : aucun chiffre sans unité claire ; des arrondis lisibles (96,2 Md$, pas 96,221 Md$ ; 17,9 %, pas 17,90 %) ;
des libellés qui disent exactement ce que mesure le chiffre (« Valeur des actions détenues par Altimeter et Atreides », pas « Actions
des deux investisseurs »)."""
