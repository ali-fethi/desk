# Desk

A research desk that reads financial news the way an analyst does: it checks every number against its source, and uses each story to work through the banking and valuation mechanics behind it.

![Nvidia after Jensen Huang's resignation: each figure is tagged as verified, reported, calculated or a reader assumption](docs/img/nvidia.png)

Most market coverage gives you a figure and an opinion. Desk works the other way round. It shows what changed and which filing says so, then what the price implies and which assumptions would change the answer. Anything it cannot trace back to a primary source is labelled as unconfirmed or left out.

I designed the product, the analytical rules and the cases. The code was written with Claude Code under my direction. The interface is in French.

## What it does

**Point-in-time evidence.** The Silicon Valley Bank case freezes SEC filings, Fed and FDIC releases and FRED data vintages at three dates: 27 February, 9 March and 17 March 2023. Pick a date and the whole desk, including the model, the documents and the tutor, only knows what was public at that moment. Every source is stored with its URL, retrieval time and sha256.

**Live models.** The spreadsheet runs on a real formula engine (HyperFormula). Each cell is marked as sourced, calculated, assumption or simulation, and a sourced cell stays linked to its source document until you overwrite it. Models export to Excel with formulas intact and a Sources tab.

**A tutor that has to show its work.** The AI tutor (Claude) answers with references to model cells and source facts. A verifier then checks every figure in the answer against the model and underlines any it cannot trace. The tutor sees only the selected snapshot, so it cannot use hindsight.

![SVB, 17 March 2023: the securities model, the 10-K beside it and the tutor's answer, with 11 of 12 figures verified and one flagged](docs/img/svb-workspace.png)

**A news pipeline with a quotation rule.** Every three hours, Desk collects:
- 8-K and free-writing-prospectus filings for around 400 companies on EDGAR;
- releases from the Fed, the ECB, the BLS, the BEA and the SEC;
- press reports, through GDELT.

A small model (Claude Haiku) triages the items and a larger one (Claude Sonnet) writes the analysis. A press report is never published on its own: it has to be matched to a filing or an official release. A figure appears only if its exact quotation is found in the source. Spending is capped at $30 a month, and the cap is enforced before each model call.

![A story card: what changes, for whom, why now, with each source named and the status shown as reported, not confirmed](docs/img/story.png)

**Interactive analysis.** Longer pieces turn a news event into a valuation exercise. After Jensen Huang's resignation, the Nvidia piece asks what 19.4x EBITDA implies about future growth. It then tests whether peers such as AMD and Broadcom can isolate a "Huang premium", and weights scenarios that the reader adjusts.

![Reverse reading of the multiple: the EBITDA path compatible with today's price, with what-if questions on exit multiple, cash conversion and cost of capital](docs/img/nvidia-scenario.png)

## How it is built

| Layer | Choice |
|---|---|
| Evidence store | Python, FastAPI, SQLite; replayable ingestion scripts with a disk cache (`ingest/`) |
| Sources | SEC EDGAR (filings and XBRL), FRED and ALFRED vintages, Fed, FDIC, ECB, BLS, BEA |
| Interface | React and Vite, HyperFormula with Handsontable, Apache ECharts, cmdk |
| AI | Claude API behind a provider interface (`server/providers/`), plus a replay provider for tests |
| Export | openpyxl, with formulas kept and a Sources tab |

The tutor's rules live in plain Markdown (`server/rules/professor.md`). The curation of the SVB case lives in JSON (`ingest/curation/`). The design notes, the data inventory, the test record and the known limits are in `docs/` (in French).

## Run it

Requires Python 3.9+ and Node 18+.

```bash
cp .env.example .env    # optional keys, see below
make setup              # Python venv and front-end dependencies
make run                # builds the interface, serves http://127.0.0.1:8000
make test               # 89 tests: evidence layer, point-in-time rules, API, verifier
```

The repository ships with the ingestion cache and the built evidence layer, so the SVB case, the models and the analysis pieces work offline with no keys. The tutor needs `ANTHROPIC_API_KEY`. The live news feed also needs `SEC_USER_AGENT`, and `FRED_API_KEY` gives exact FRED release dates.

## Status

This is a personal prototype, not a product. Known gaps are listed in [`docs/LIMITES.md`](docs/LIMITES.md). Handsontable is used under its non-commercial licence.
