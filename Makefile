# Desk V0 — commandes
PY ?= python3
VENV = .venv
BIN = $(VENV)/bin

.PHONY: setup ingest ingest-refresh run dev test web

setup:            ## installe Python (venv) et l'interface (npm)
	$(PY) -m venv $(VENV)
	$(BIN)/pip install -q --upgrade pip
	$(BIN)/pip install -q -r requirements.txt
	cd web && npm ci --silent

ingest:           ## ingestion rejouable (cache local data/cache) + couche de preuves
	$(BIN)/python -m ingest.run_all

ingest-refresh:   ## ingestion en ignorant le cache
	$(BIN)/python -m ingest.run_all --refresh

web:
	cd web && npx vite build

run: web          ## construit l'interface et lance l'application sur http://127.0.0.1:8000
	$(BIN)/uvicorn server.app:app --host 127.0.0.1 --port 8000

dev:              ## API (8000) + interface Vite avec rechargement (5173)
	( $(BIN)/uvicorn server.app:app --host 127.0.0.1 --port 8000 --reload & cd web && npx vite ; kill %1 )

test:             ## tests automatisés (couche de preuves, point-in-time, API, vérificateur, orchestration)
	$(BIN)/python -m pytest -q tests
