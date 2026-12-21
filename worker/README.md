# Cloudflare Worker — Multi-Provider AI, RAG & DuckDB-Wasm SQL Gateway (`worker/`)

A zero-dependency Cloudflare Worker (Free Tier: 100k req/day, $0/month, no credit card required) powering the dual-mode **Ask AI** interface (quick slide-over drawer + full-page `✦ Ask AI` tab) on GitHub Pages (`web/`) with an automatic 3-tier LLM fallback chain:

1. **Primary — Google Gemini** (`gemini-4-hydrogen` → `gemini-4-argon` → `gemini-3.5-flash-lite`) via `GEMINI_API_KEY`.
2. **Fallback 1 — Groq** (`openai/gpt-oss-120b` → `qwen/qwen3.8-27b`, ~1,000+ RPD free) via optional `GROQ_API_KEY`.
3. **Fallback 2 — Cloudflare Workers AI** (`@cf/meta/llama-3.1-8b-instruct-fast` → `@cf/meta/llama-3.1-8b-instruct-fp8`, 10,000 Neurons/day free) via the `AI` binding (zero API key required).

## Security, Guardrails & Auditability
See [`../docs/security_guardrails.md`](../docs/security_guardrails.md) for the full defense-in-depth architecture:
- **Secrets isolation:** Keeps `GEMINI_API_KEY` and `GROQ_API_KEY` inside Cloudflare Worker Secrets (never exposed to browsers or GitHub).
- **Strict CORS & input validation:** Locks CORS to `ALLOWED_ORIGINS` (`https://sumeetg23.github.io` + localhost dev), bounds question length & context payload size, and blocks overt prompt-injection secret-exfiltration attempts (`PROMPT_GUARDRAIL_BLOCKED`).
- **Hardened read-only SQL allow-listing:** Lexical comment/string stripping, single-statement `SELECT`/`WITH` enforcement, strict 3-view allow-list (`preprints`, `clinical_trials`, `downstream_clinical`), blocked DDL/DML/extensions/file/HTTP functions, and `LIMIT <= 100` clamping (validated again client-side in `web/js/duckdb_client.js`).
- **Demo quota + zero-persistence BYOK:** Enforces **3 free questions / 24h** per IP (`RATE_LIMIT_MAX=3`, `RATE_LIMIT_WINDOW_SEC=86400`), counting 1 Deep Search (`/sql-plan` + `/sql-summarize`) as exactly 1 question. Optional **Bring Your Own Key (BYOK)** headers (`X-User-API-Key`, `X-User-Provider`: `gemini` | `groq` | `openai`) are used strictly in memory, never logged or persisted, and never fall back onto owner keys.
- **Execution & Audit Log metadata:** Every response includes structured `audit` telemetry (model/provider route, gateway latency, SQL/RAG retrieval details, and guardrail status) rendered in a collapsible audit badge beneath every answer in `web/js/chat.js`.

---

## Option A: Deploy Directly in Cloudflare Web Dashboard (Zero Node.js Needed)

1. Open your Worker **`biomedrxiv-gemini-proxy`** in https://dash.cloudflare.com/ → **Edit code**.
2. Press **`Cmd + A`** → **`Delete`**, paste the full contents of [`src/index.js`](src/index.js), and click **Deploy**.
3. Go to **Settings → Runtime variables and secrets → + Add variable**:
   - `GEMINI_API_KEY` (Type: **Secret**) — from https://aistudio.google.com/apikey
   - `GROQ_API_KEY` *(optional Fallback 1, Type: **Secret**)* — free key from https://console.groq.com/keys
4. Go to **Settings → Bindings → + Add binding**:
   - **Workers AI** → Variable name: `AI` (powers Fallback 2 AND live RAG query embeddings; free 10,000 Neurons/day)
   - **Vectorize** *(after running `scripts/upload_vectorize.py --ensure-index`)* → Variable name: `VECTORIZE`, Index: `biomedrxiv-rag`
   - Click **Deploy**.
5. Verify active providers, RAG health, and quota config at:
   `https://biomedrxiv-gemini-proxy.<your-subdomain>.workers.dev/health`

---

## Step 2: Populate Cloudflare Vectorize RAG Index (Zero Node.js, 0 Indexing Neurons)

Monthly deploys automatically sync Vectorize from the pre-computed release cache via `.github/workflows/deploy-pages.yml` when `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` are set in GitHub Secrets. To run manually from your machine:

```bash
# 1. Build compact 12,500-doc corpus (all clinical trials + NIH iCite papers + stratified top preprints)
.venv/bin/python scripts/build_rag_corpus.py

# 2. Pre-compute all 12,500 384-dim BAAI/bge-small-en-v1.5 vectors locally (0 Cloudflare Neurons!)
.venv/bin/python scripts/upload_vectorize.py --embed-only

# 3. Create Vectorize index & upload cached vectors
# Token needs Account -> Vectorize: Read AND Vectorize: Edit (set expiration to No expiration)
export CLOUDFLARE_ACCOUNT_ID="<32-char-account-id>"
export CLOUDFLARE_API_TOKEN="<cloudflare-api-token>"
.venv/bin/python scripts/upload_vectorize.py --ensure-index
```

---

## Step 3: Browser DuckDB-Wasm Deep Search Over Full Dataset (Zero Credit Card)

Compact, sorted, ZSTD-compressed Parquet tables (~22 MiB total for ~460K+ preprints) are versioned in **GitHub Releases** (`data-vYYYY.MM`, listed in `web/data/releases.json`), gitignored locally under `web/data/parquet/*.parquet`, and hydrated automatically into the GitHub Pages artifact during deployment (or overridable to a public Hugging Face Dataset repo via `parquetBaseUrl` in `web/config.js`):

```bash
# Regenerate local web/data/parquet/ after a dataset update:
.venv/bin/python scripts/export_web_parquet.py
```

* **`POST /sql-plan`** (Gemini, Groq, and OpenAI BYOK; disabled on 8B Workers AI): classifies whether a question needs exact full-dataset SQL and returns a strictly validated JSON plan `{ needs_sql, reason, sql }` over views `preprints`, `clinical_trials`, and `downstream_clinical`.
* **`POST /sql-summarize`**: summarizes browser DuckDB-Wasm query results alongside the interactive SQL result table and collapsible Execution & Audit Log.

---

## Option B: Deploy via Wrangler CLI (If Node.js Is Installed)

```bash
cd worker
npx wrangler login
npx wrangler secret put GEMINI_API_KEY
npx wrangler secret put GROQ_API_KEY
npx wrangler deploy
```
