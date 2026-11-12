# Desk — prototype V0 (tranche verticale : la chute de SVB)

Environnement financier personnel : le fil, les pages d'entités, une couche de preuves point-in-time, un modèle vivant (vrai moteur de tableur), un professeur IA outillé et une mémoire de recherche. Application web locale, à usage strictement personnel.

## Prérequis

- macOS ou Linux, Python 3.9 ou plus récent, Node.js 18 ou plus récent (testé avec Python 3.9.6 et Node 24).
- Accès Internet pour l'ingestion : SEC EDGAR, FRED/ALFRED, federalreserve.gov, fdic.gov, web.archive.org.

## Installation et lancement

```bash
cd ~/desk
cp .env.example .env        # puis remplir les variables (voir plus bas)
make setup                  # venv Python + dépendances, npm ci pour l'interface
make ingest                 # télécharge les sources (avec cache) et construit la couche de preuves
make run                    # construit l'interface et lance l'application
```

Ouvrir ensuite http://127.0.0.1:8000.

Le dépôt contient déjà le cache d'ingestion et la couche de preuves construite (`data/cache`, `data/evidence`). `make ingest` rejoue donc tout depuis le cache, sans réseau. Pour retélécharger depuis les sources : `make ingest-refresh`.

Mode développement, avec rechargement à chaud de l'interface sur http://127.0.0.1:5173 : `make dev`. Tests automatisés : `make test`.

## Variables d'environnement (`.env`)

| Variable | Obligatoire | Rôle |
|---|---|---|
| `SEC_USER_AGENT` | pour l'ingestion EDGAR | « Nom email » : identification exigée par la SEC (sinon réponse 403). |
| `FRED_API_KEY` | recommandé | Clé gratuite (fred.stlouisfed.org/docs/api/api_key.html). Sans elle, l'ingestion utilise le CSV public ALFRED par vintage, et les dates de publication sont bornées plutôt qu'exactes. |
| `ANTHROPIC_API_KEY` | pour le professeur | Sans clé, le professeur s'affiche comme indisponible ; tout le reste fonctionne. |
| `LLM_PROVIDER` | non | `anthropic` (défaut). `replay` est réservé aux tests. |
| `LLM_MODEL` | non | Défaut : `claude-opus-5-5`. |
| `LLM_EFFORT` | non | Défaut : `medium`. |

Après une modification de `.env`, relancer `make run`.

## Ingestion des données

Les scripts sont séparés de l'application (`ingest/`), rejouables, et mettent tout en cache dans `data/cache/` avec l'URL, la date de téléchargement et le sha256 de chaque fichier.

| Script | Source | Contrôles automatiques |
|---|---|---|
| `ingest/fred.py` | FRED/ALFRED, un vintage par instantané | titre officiel de chaque série, dates triées, aucune observation postérieure au vintage |
| `ingest/edgar.py` | Index SEC, 10-K, 8-K et exhibits, XBRL companyfacts | type de formulaire, accession, débit SEC respecté |
| `ingest/releases.py` | FOMC, FDIC, Fed, déclaration conjointe (version archivée au moment de la publication pour mars 2023) | heure « For release at » présente dans la page |
| `ingest/build.py` | construit `data/evidence/desk.db` (SQLite) et son miroir `*.jsonl` | 236 contrôles : extraction ancrée, recoupement XBRL, citations du fil trouvées mot pour mot, point-in-time, liens et références |

La curation (faits à extraire, événements, entités, instantanés) se trouve en JSON dans `ingest/curation/`. Les règles du professeur sont en Markdown dans `server/rules/professor.md`. La mémoire est en JSON dans `data/memory/`. Ces formats sont ouverts et ne dépendent d'aucun fournisseur.

## Architecture

- **Natif** : couche de preuves et instantanés (`server/evidence.py`), mémoire (`server/memory.py`), orchestration du professeur (`server/professor.py`, `server/verify.py`) et interface (`web/src`).
- **Intégré** :
  - moteur de tableur HyperFormula (GPLv3) et grille Handsontable (licence non commerciale) ;
  - graphiques Apache ECharts (Apache-2.0) et barre de commande cmdk (MIT) ;
  - calculs en Python côté serveur (`server/calc.py`) ;
  - API Claude derrière l'interface `server/providers/base.py`.
- **Exportable** : Excel via openpyxl (MIT), avec les formules conservées et un onglet Sources.

Pourquoi ces briques :
- **HyperFormula** est un vrai moteur de calcul : graphe de dépendances, environ 400 fonctions, syntaxe Excel. Les formules du modèle partent donc telles quelles dans l'export.
- **Handsontable** s'y branche nativement, et ses métadonnées par cellule portent la nature de chaque donnée.
- **ECharts** permet de marquer les événements sur l'axe du temps et de zoomer, en thème clair comme sombre.
- **Pas de PDF.js en V0** : les sources du cas sont toutes en HTML (voir LIMITES.md).

## Raccourcis

| Raccourci | Action |
|---|---|
| ⌘K ou Ctrl+K | barre de commande (entités, concepts, documents, séries, chiffres, passages, question au professeur) |
| Alt+1 à Alt+4 | disposition : latéral, intégré, tiroir, triptyque (mémorisée) |
| Alt+Maj+1 à 3 | instantané A, A′, B |
| Alt+M | mode copilote ou apprentissage |
| ⌘S | garder la recherche |
| ⌘J | ouvrir ou fermer le tiroir du professeur |

Voir aussi `INVENTAIRE_DONNEES.md`, `LIMITES.md` et `TESTS.md`.
