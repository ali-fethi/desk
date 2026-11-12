# Desk V0 : plan d'architecture et de périmètre (à valider)

## Lancement visé

```
cp .env.example .env    # FRED_API_KEY, SEC_USER_AGENT, ANTHROPIC_API_KEY
make setup              # venv Python 3.11+ (uv) et npm install
make ingest             # rejouable, avec cache dans data/cache/
make dev                # API sur :8000, interface sur :5173
```

## Découpage natif / intégré / exportable

```
desk/
  ingest/            scripts séparés : edgar.py, fred_alfred.py, releases.py, extract_10k.py
                     → data/cache/ (brut) puis data/evidence/ (normalisé)
  data/evidence/     SQLite + JSONL miroir (format ouvert) :
                     facts(id, value, unit, nature, source_id, period, published_at, vintage, definition, anchor, verif_status)
                     documents(id, url, accession, published_at, sections[])
                     series_obs(series_id, date, value, realtime_start, realtime_end)
  server/ (FastAPI)  evidence API (toujours filtrée par snapshot), calc/ (Python : duration, convexité, choc),
                     professor/ (orchestrateur, outils, vérificateur de chiffres), providers/ (interface LLM : anthropic.py),
                     memory/ (dossiers JSON + notes Markdown), export/ (openpyxl)
  web/ (Vite, React, TS)  fil, pages d'entités, barre de commande, workspace, labo de dispositions
  rules/             règles d'orchestration du professeur en YAML et Markdown, indépendantes du fournisseur
```

**Le point-in-time est appliqué côté serveur.** Toute lecture passe par `as_of`. Le client ne reçoit jamais de donnée postérieure, et le professeur non plus, puisque ses outils sont les mêmes endpoints.

## Briques intégrées et licences

| Besoin | Choix | Licence | Pourquoi |
|---|---|---|---|
| Moteur de tableur | **HyperFormula** | GPLv3 (gratuite en usage personnel) | Vrai moteur : graphe de dépendances, environ 400 fonctions Excel, formules lisibles et réexportables telles quelles |
| Grille du tableur | **Handsontable** | Licence non commerciale gratuite | S'appuie nativement sur HyperFormula. Les métadonnées par cellule (source, nature) et les renderers servent à la couleur de nature |
| Alternative ouverte | Univer | Apache-2.0 | À retenir si le Desk doit un jour devenir commercial. Plus lourd |
| Graphiques | **Apache ECharts** | Apache-2.0 | Zoom temporel, marqueurs d'événements sur l'axe, thème clair et sombre |
| Documents | Lecteur HTML nettoyé maison, plus **PDF.js** | Apache-2.0 | Les sources du cas sont du HTML (EDGAR, Fed, FDIC). PDF.js reste branché pour les PDF futurs |
| Barre de commande | **cmdk** | MIT | Standard ⌘K |
| Export Excel | **openpyxl** | MIT | Écrit les formules et ajoute l'onglet Sources |
| IA | SDK Anthropic derrière l'interface `LLMProvider` | MIT | Fournisseur interchangeable, clé en variable d'environnement |

Les deux licences non permissives (HyperFormula GPL, Handsontable non commerciale) sont compatibles avec un usage strictement personnel, mais elles bloqueraient une commercialisation. À trancher maintenant si c'est un sujet.

## Le professeur

- **Outils** : `query_evidence`, `read_document_section`, `run_calc` (fonctions Python nommées et paramétrées, pas de code arbitraire), `inspect_model`, `propose_model_change` (renvoie un diff avant/après que l'interface affiche), `save_note`.
- **Contexte injecté** : page ouverte, instantané, objets du workspace, recherche en cours.
- **Vérificateur de chiffres** : chaque nombre de la réponse est extrait et normalisé (unités, Md$/M$, %, pb), puis cherché dans les résultats d'outils du tour, avec une tolérance d'arrondi. S'il n'est pas retrouvé, il est marqué « non vérifié ».
- **Registres** : direct, approfondi, cours, débat. **Modes** : copilote ou apprentissage, avec une bascule visible.
- **Garde-fou** : `propose_model_change` refuse toute cellule sourcée.

## Mémoire

Les dossiers sont des fichiers JSON horodatés et figés sur un instantané. Ils contiennent les pages vues, les notes, une copie du modèle et les échanges marqués utiles. Ils distinguent trois états : *consulté*, *pensé* (avec confiance et date) et *compris* (preuve explicite).

« Ce qui a changé » compare les faits du dossier à leurs valeurs `as_of` du nouvel instantané (données nouvelles ou révisées). Il recalcule ensuite une copie du modèle et affiche l'écart. L'original n'est jamais modifié.

## Ordre de construction

1. Couche de preuves, ingestion et instantanés, avec des tests (aucune fuite postérieure, provenance complète).
2. Interface : fil, entités, ⌘K, graphiques, panneau de provenance, thèmes.
3. Workspace : modèle, documents à côté, export Excel.
4. Professeur : outils, vérificateur, modes.
5. Mémoire : dossiers et « ce qui a changé ».
6. Labo de dispositions, LIMITES.md, puis test des 13 critères.

## Ce dont j'ai besoin de toi avant de coder

1. **Validation des trois dates d'instantané** (27/02, 09/03, 17/03/2023).
2. **Les cours bancaires** : les exclure, ou les saisir à la main depuis une source que tu choisis.
3. **Les clés et l'identification** dans `.env` : `FRED_API_KEY` (gratuite, fred.stlouisfed.org), `SEC_USER_AGENT` (« Nom email », exigé par la SEC) et `ANTHROPIC_API_KEY`. Tu les saisiras toi-même : je n'entre pas de clés.
4. **Les licences** HyperFormula et Handsontable, ou Univer à la place.
5. **Le dossier** `~/desk` comme emplacement du projet.
