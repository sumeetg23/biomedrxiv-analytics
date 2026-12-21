# BioRxiv & MedRxiv Preprint Analytics & AI Research Platform

A modular, version-controlled data engineering, analytics, and grounded AI research platform for bioRxiv & medRxiv preprints — bootstrapped from Kaggle [`m0delcrafter/bio-and-med-dataset`](https://www.kaggle.com/datasets/m0delcrafter/bio-and-med-dataset) and kept continuously up to date directly from the official bioRxiv/medRxiv REST APIs (**620,711 version rows / 460,578 unique preprints** spanning Nov 2013 – Dec 2026 as of `data-v2026.12`).

**[View Live Interactive Web Dashboard (GitHub Pages)](https://sumeetg23.github.io/biomedrxiv-analytics/)**

---

## Architecture: Decoupled ETL, Static Web, Zero-Cost AI Gateway & GitHub Releases

The project maintains strict separation between data engineering, static frontend delivery, serverless AI inference, and versioned data storage:

- **ETL & Data Engineering (`src/biomedrxiv/` + `scripts/`)** — Pure Python pipeline: ingests Kaggle base snapshots + incremental bioRxiv/medRxiv API deltas, deduplicates institutions via official ROR, verifies peer-reviewed journal outcomes, enriches clinical trials (ClinicalTrials.gov v2 + Europe PMC + NIH iCite), exports compact ZSTD Parquet tables + a 12,500-document RAG corpus (with local ONNX BGE embeddings using **0 Cloudflare Neurons**), and outputs `web/data/dashboard_data.json`.
- **Interactive Static Web Dashboard (`web/`)** — Pure static frontend (`index.html`, `css/styles.css`, `js/dashboard.js`, `js/chat.js`, `js/duckdb_client.js`) deployed to GitHub Pages via [`.github/workflows/deploy-pages.yml`](.github/workflows/deploy-pages.yml):
  - **7 unnumbered editorial tabs** (`Overview & Growth`, `Peer Review & Journals`, `Research Frontiers (NLP)`, `Open Science & Teams`, `Institutions & Audit`, `Clinical Trials`, `✦ Ask AI`), a persistent global KPI strip above the tabs, light/dark themes, and optional Google Analytics 4 (disabled on `localhost`).
  - **Dual-Mode Ask AI:** Open as a quick slide-over drawer from any chart or switch to the full-page `✦ Ask AI` workspace — with a collapsible **Execution & Audit Log** under every response (model/route/latency, snapshot/release tag, exact SQL or Vectorize top-*k* DOIs/NCTs with similarity scores).
  - **3-Tier Grounded Data Access:** Active filter slice JSON (**Tier 0**) + Cloudflare Vectorize semantic RAG over 12,500 trials & top preprints (**Tier 1**) + browser **DuckDB-Wasm Deep Search** executing read-only SQL directly over the full ~460K-row Parquet bundle (**Tier 2**).
- **Serverless Multi-Provider AI Gateway (`worker/`)** — Zero-dependency Cloudflare Worker ($0/month Free Tier) with automatic 3-tier fallback (**Gemini 4 → Groq GPT-OSS 120B / Qwen3.8 → Cloudflare Workers AI Llama 3.1 8B**), **3 free questions / 24h** per-IP demo quota, optional **Bring Your Own Key (BYOK)** (`Gemini`, `Groq`, `OpenAI` kept strictly in browser `sessionStorage`), and hardened SQL/prompt-injection guardrails ([`docs/security_guardrails.md`](docs/security_guardrails.md)).
- **Versioned Data Releases (`GitHub Releases` + `web/data/releases.json`)** — Binary Parquet tables (`web/data/parquet/*.parquet`, ~22 MiB) and pipeline caches stay out of `.git` history and live as immutable, SHA-256-verified monthly GitHub Releases (`data-vYYYY.MM`), hydrated automatically during GitHub Pages builds.
- **Local DuckDB + LLM Analyst App (`app/` + `scripts/run_qa_app.py`)** — Optional local FastAPI workbench for direct offline SQL exploration and Gemini/Ollama tool-calling.

```text
Bio&Med-RxivDataset/
├── data/                            # Local data store & caches (gitignored)
│   ├── versions/                    # Immutable, SHA-256-verified dataset snapshots
│   ├── current -> versions/...      # Atomic symlink to active dataset version
│   ├── processed/                   # Materialized zstd Parquet tables & RAG JSONL
│   ├── cache/                       # SQLite caches (pubs, trials, ROR) & local BGE embeddings
│   └── registry.json                # Local version history & update check audit log
├── src/biomedrxiv/                  # Pure Python ETL & data-engineering package
│   ├── config.py                    # Canonical project path configuration
│   ├── versioning.py                # Kaggle download, hashing, snapshotting & diffing
│   ├── biorxiv_sync.py              # Direct bioRxiv/medRxiv API incremental updater
│   ├── preprocessing.py             # Data cleaning & DOI-level deduplication
│   ├── etl.py                       # Chunked Parquet materialization & JSON contract export
│   ├── ror_dedup.py                 # Official ROR institutional deduplication & geocoding
│   ├── publication_checker.py       # bioRxiv/medRxiv pubs + Crossref + OpenAlex + SQLite cache
│   ├── clinical_trials.py           # ClinicalTrials.gov v2 + Europe PMC + NIH iCite linkage
│   ├── web_parquet.py               # Compact sorted ZSTD Parquet exporter for DuckDB-Wasm
│   ├── rag_corpus.py                # 12,500-doc stratified RAG corpus builder (trials + papers)
│   ├── release_store.py             # GitHub Releases packager, SHA-256 hydrator & ledger manager
│   ├── qa_engine.py                 # Local read-only DuckDB SQL + Gemini/Ollama engine
│   ├── qa_server.py                 # Local FastAPI server exposing Q&A + SQL + search APIs
│   ├── quality_gates.py             # Automated schema, reconciliation, privacy & drift gates
│   ├── release_agent.py             # Deterministic + optional Gemini PR release digest & triage
│   └── scheduler.py                 # Optional local macOS LaunchAgent & cron generator
├── scripts/                         # Thin CLI entrypoints
│   ├── download_dataset.py          # CLI: sync, list, diff, and switch dataset versions
│   ├── sync_biorxiv_api.py          # Direct bioRxiv/medRxiv API incremental updater CLI
│   ├── update_dataset.py            # Local updater + optional macOS launchd / cron setup
│   ├── run_etl.py                   # Pure ETL: CSV -> Parquet -> web/data/dashboard_data.json
│   ├── deduplicate_institutions.py  # Official ROR institutional deduplication CLI
│   ├── check_publications.py        # Multi-API peer-reviewed journal verification CLI
│   ├── check_clinical_trials.py     # Direct trial registry + downstream NIH iCite CLI
│   ├── export_web_parquet.py        # Export compact DuckDB-Wasm Parquet bundle
│   ├── build_rag_corpus.py          # Build 12,500-doc Vectorize RAG corpus
│   ├── upload_vectorize.py          # Local ONNX BGE embedding (0 Neurons) & Vectorize upsert
│   ├── manage_data_release.py       # Package, publish, hydrate & promote GitHub Data Releases
│   ├── run_qa_app.py                # Local FastAPI + DuckDB + Gemini/Ollama Q&A launcher
│   ├── run_quality_gates.py         # Standalone data quality & contract validation CLI
│   └── run_pipeline.py              # End-to-end sync -> ETL -> trials -> ROR -> Parquet -> RAG -> gates
├── app/
│   └── index.html                   # Local AI Analyst Chat + Direct DuckDB SQL UI
├── web/                             # Decoupled static web dashboard (GitHub Pages artifact)
│   ├── index.html                   # 7-tab editorial dashboard + Ask AI drawer/full-page UI + GA4
│   ├── config.js                    # Public Worker URL, optional Parquet base URL & GA4 config
│   ├── css/styles.css               # Editorial print light/dark styling
│   ├── js/dashboard.js              # Plotly.js visualization controller & filter state
│   ├── js/chat.js                   # Dual-mode Ask AI client, BYOK & Execution/Audit Log renderer
│   ├── js/duckdb_client.js          # Lazy browser DuckDB-Wasm SQL engine + client-side SQL sandbox
│   ├── data/dashboard_data.json     # Aggregated dashboard JSON contract (tracked in git)
│   ├── data/releases.json           # Tiny release provenance & SHA-256 ledger (tracked in git)
│   ├── data/parquet/                # DuckDB-Wasm Parquet tables (gitignored; hydrated from Releases)
│   ├── serve.py                     # Local HTTP server with Byte-Range (206) support for Parquet
│   └── .nojekyll
├── worker/                          # $0 Cloudflare Worker Multi-Provider AI + Vectorize Gateway
│   ├── src/index.js                 # Gemini/Groq/Workers AI fallback, RAG, SQL planner, BYOK & guardrails
│   ├── wrangler.toml                # Wrangler deployment & AI/Vectorize bindings config
│   └── README.md                    # Cloudflare Dashboard & Vectorize deployment guide
├── docs/
│   ├── analysis_plan.md             # Research plan, questions & visualization blueprint
│   └── security_guardrails.md       # SQL sandboxing, prompt-injection, BYOK & CI validation architecture
├── tests/                           # Pytest suite (unit, Pydantic data contract & agent security evals)
│   ├── test_data_contract.py        # Pydantic v2 schema, null-rate, DOI/NCT & ROR coverage contract
│   ├── test_agent_evals.py          # 12 golden DuckDB SQL benchmarks + 15 adversarial security checks
│   └── test_*.py                    # Module unit tests (ETL, sync, trials, ROR, RAG, Parquet, releases)
├── .github/workflows/
│   ├── ci.yml                       # Runs full pytest + Pydantic contract + security evals on push/PR
│   ├── deploy-pages.yml             # Hydrates Release Parquet -> fail-closed gates -> Pages -> promotes & syncs Vectorize
│   └── update-dataset.yml           # Monthly incremental refresh -> local ONNX embed -> prerelease -> review PR
├── pyproject.toml
├── requirements.txt
└── README.md
```

---

## Setup & Verification

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# Run all unit tests, Pydantic data contract checks, and golden/adversarial agent evals
.venv/bin/pytest -v

# Enforce strict Parquet contract checks when web/data/parquet/*.parquet is present locally
REQUIRE_PARQUET_CONTRACT=1 .venv/bin/pytest -v
```

---

## 1. Downloading & Updating Dataset Versions (Kaggle Base + Direct bioRxiv/medRxiv API)

Every local snapshot is stored immutably in `data/versions/<version_id>/` with a `manifest.json`, and `data/current` points atomically to the active version. You can bootstrap from Kaggle (or hydrate the latest GitHub Release) and then **stay ahead of Kaggle** with incremental updates directly from the official bioRxiv & medRxiv REST APIs:

```bash
# Bootstrap or sync from Kaggle
.venv/bin/python scripts/download_dataset.py sync --notes "Kaggle base"

# Or hydrate the latest published GitHub Release (CSV, caches, RAG corpus)
.venv/bin/python scripts/manage_data_release.py hydrate-base --tag latest

# Pull new preprints + newly published journal links directly from bioRxiv/medRxiv APIs
.venv/bin/python scripts/sync_biorxiv_api.py

# List, diff, or roll back local dataset versions
.venv/bin/python scripts/download_dataset.py list
.venv/bin/python scripts/download_dataset.py diff <from_version_id> <to_version_id>
.venv/bin/python scripts/download_dataset.py switch <version_id>
```

---

## 2. Running the ETL, Web Parquet & Vectorize RAG Pipeline

```bash
# Full end-to-end orchestrator (incremental API sync -> ETL -> trials -> ROR -> Parquet -> RAG -> gates)
.venv/bin/python scripts/run_pipeline.py \
  --source biorxiv-api --enrich-nct --dedup-ror --export-web-parquet --build-rag

# Or run individual stages:
.venv/bin/python scripts/run_etl.py                     # Raw CSV -> Parquet -> web/data/dashboard_data.json
.venv/bin/python scripts/run_etl.py --skip-parquet      # Fast JSON re-aggregation from canonical Parquet (~2s)
.venv/bin/python scripts/export_web_parquet.py          # Compact ZSTD Parquet tables -> web/data/parquet/
.venv/bin/python scripts/build_rag_corpus.py            # 12,500-doc corpus -> data/processed/rag_corpus.jsonl
.venv/bin/python scripts/upload_vectorize.py --embed-only    # Local ONNX BGE-small embeddings (0 Cloudflare Neurons)
.venv/bin/python scripts/upload_vectorize.py --ensure-index  # Upsert cached vectors to Cloudflare Vectorize
```

---

## 3. Viewing & Deploying the Web Dashboard (`web/`) + Cloudflare Worker (`worker/`)

### Preview Locally
```bash
# Serves web/ with HTTP Byte-Range (206 Partial Content) support required by DuckDB-Wasm
python3 web/serve.py --port 8080
# Open http://127.0.0.1:8080/
```

### Cloudflare Worker AI Gateway (`worker/`)
See [`worker/README.md`](worker/README.md) for the zero-Node.js Cloudflare Web Dashboard setup (Gemini 4 → Groq → Workers AI fallback, `AI` and `VECTORIZE` bindings, 3-question daily demo cap + BYOK).

### Deploy on GitHub Pages
[`.github/workflows/deploy-pages.yml`](.github/workflows/deploy-pages.yml) automatically builds and deploys `web/` whenever `web/` or the workflow changes on `main`:
1. **Build & Gate:** Hydrates `web/data/parquet/*.parquet` from the `active_release_tag` in `web/data/releases.json`, verifies SHA-256 checksums, and runs fail-closed Pydantic contract + golden agent evals (`REQUIRE_PARQUET_CONTRACT=1`).
2. **Deploy:** Publishes the static site + Parquet tables to GitHub Pages.
3. **Promote & Sync Vectorize:** Promotes the staged GitHub Prerelease to Latest Release and upserts the pre-computed 12,500 BGE embeddings to Cloudflare Vectorize using **0 Cloudflare Neurons**.

```bash
# One-time setup: enable GitHub Actions-based Pages deployment
gh api -X POST repos/<your-username>/<your-repo>/pages -f build_type=workflow
```

---

## 4. Peer-Reviewed Publication Verification & Clinical Trials Linkage

### Peer-Reviewed Journal Verification (`scripts/check_publications.py`)
Resolves `is_published`, `published_doi`, `published_journal`, `published_date`, and `days_to_publication` via a 3-tier pipeline backed by `data/cache/publication_status.sqlite`:
1. **bioRxiv / medRxiv Official `pubs` API** (bulk date-range harvesting or single-DOI lookup).
2. **Crossref REST API fallback** (`relation.is-preprint-of`).
3. **OpenAlex Batch API fallback** (50 DOIs per request).

> **API Terms & Licensing Note:** Review [api.biorxiv.org](https://api.biorxiv.org/) and [about-biorxiv](https://www.biorxiv.org/content/about-biorxiv), and respect individual paper Creative Commons licenses.

```bash
.venv/bin/python scripts/check_publications.py doi 10.1101/000141 10.1101/000042
.venv/bin/python scripts/check_publications.py bulk-harvest \
  --server both --start-date 2025-01-01 --end-date 2026-12-20
```

### Clinical Trials & Downstream Translational Impact (`scripts/check_clinical_trials.py`)
Links preprints to clinical trials (cached in `data/cache/clinical_trials.sqlite`):
1. **Direct Registry Extraction & ClinicalTrials.gov v2 Enrichment** — extracts `NCT`, `ISRCTN`, `ChiCTR`, `ACTRN`, and `EudraCT` IDs from titles/abstracts and batch-enriches `NCT` studies (phase, status, sponsor, enrollment, conditions, posted results).
2. **Downstream Translational Linkage (NIH iCite)** — resolves peer-reviewed DOIs to PMIDs via Europe PMC and queries NIH iCite (`cited_by_clin`, `apt`, `rcr`) to identify papers informing downstream clinical trials.

> **API Terms Note:** Review the terms at [clinicaltrials.gov](https://clinicaltrials.gov/) and [NIH iCite](https://icite.od.nih.gov/).

```bash
.venv/bin/python scripts/check_clinical_trials.py extract
.venv/bin/python scripts/check_clinical_trials.py enrich-nct
.venv/bin/python scripts/check_clinical_trials.py trace-downstream --limit 500
.venv/bin/python scripts/run_etl.py --skip-parquet
```

---

## 5. Local DuckDB + LLM Analyst App (`app/` + `scripts/run_qa_app.py`)

Run an optional local FastAPI workbench with read-only **DuckDB SQL** over `preprints`, `clinical_trials`, and `downstream_clinical` Parquet views:

- **Primary LLM:** Gemini API via `google-genai` Interactions API (default `gemini-4-hydrogen`, set `GEMINI_API_KEY`).
- **Offline LLM Fallback:** Local Ollama (`http://127.0.0.1:11434`, e.g., `llama3.2`).
- **Zero-LLM Mode:** Direct DuckDB SQL Playground + Instant Paper Search + local dashboard mirror at `/dashboard/`.

```bash
export GEMINI_API_KEY="your-api-key"
.venv/bin/python scripts/run_qa_app.py --port 8000
# Open http://127.0.0.1:8000/ (Q&A + SQL) or http://127.0.0.1:8000/dashboard/
```

---

## 6. Automated Monthly Refresh, Fail-Closed Gates & Security Guardrails

### Monthly Cloud Automation (`.github/workflows/update-dataset.yml`)
Runs automatically on the **1st of every month at 08:00 UTC** (or on demand via `workflow_dispatch`):
1. Hydrates the prior monthly GitHub Release snapshot & caches (`manage_data_release.py hydrate-base`).
2. Pulls incremental deltas from `api.biorxiv.org`, runs ETL, ClinicalTrials.gov v2 enrichment, ROR deduplication, Web Parquet export, RAG corpus build, and incremental local ONNX `fastembed` embedding (0 Cloudflare Neurons).
3. Runs **fail-closed validation gates**: `scripts/run_quality_gates.py`, Pydantic v2 contract (`tests/test_data_contract.py`), and golden + adversarial SQL/prompt-injection evals (`tests/test_agent_evals.py`).
4. Publishes a staged GitHub Prerelease (`data-vYYYY.MM`) containing the Parquet tables, CSV, RAG corpus, caches, and `sha256sums.txt`.
5. Opens a clean **Review Pull Request** touching only `web/data/dashboard_data.json` and `web/data/releases.json`. Merging that PR automatically triggers `deploy-pages.yml` to deploy GitHub Pages, promote the release, and sync Cloudflare Vectorize.

### Security & Validation Architecture
See [`docs/security_guardrails.md`](docs/security_guardrails.md) for full details on:
- Dual-layer lexical read-only SQL allow-listing (`preprints`, `clinical_trials`, `downstream_clinical` only; blocks DDL/DML/extensions/file/HTTP reads; clamps `LIMIT <= 100`).
- Prompt-injection guardrails, strict JSON-schema `/sql-plan` validation, and zero-persistence BYOK isolation.
- Visible collapsible **Execution & Audit Log** in the dashboard UI.

### GitHub Repository Secrets & Permissions
Configure in **Settings → Secrets and variables → Actions**:
- `CLOUDFLARE_ACCOUNT_ID` — 32-character Cloudflare Account ID (used by `deploy-pages.yml` to sync Vectorize).
- `CLOUDFLARE_API_TOKEN` — Cloudflare API token with **`Account → Vectorize: Read` AND `Vectorize: Edit`** permissions (set expiration to **No expiration**).
- `KAGGLE_USERNAME` & `KAGGLE_KEY` *(optional after initial bootstrap)* — only needed if triggering `force_kaggle_bootstrap`.
- `GEMINI_API_KEY` *(optional)* — enables AI executive release summaries in monthly PR descriptions (falls back cleanly to deterministic scorecards when unset).
- Under **Settings → Actions → General → Workflow permissions**, enable **Allow GitHub Actions to create and approve pull requests**.

### Optional Local Scheduling (macOS `launchd` / `cron`)
Only needed if you also want an automatic local mirror on your own machine (not required for the live GitHub Pages site):
```bash
.venv/bin/python scripts/update_dataset.py --install-launchd --weekday 0 --hour 3 --minute 0
.venv/bin/python scripts/update_dataset.py --print-cron --weekday 0 --hour 3 --minute 0
```
