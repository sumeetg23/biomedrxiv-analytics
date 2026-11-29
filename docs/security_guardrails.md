# Security Guardrails, SQL Sandboxing & CI/CD Validation Architecture

This document summarizes the defense-in-depth controls enforced across the Cloudflare Worker gateway ([`worker/src/index.js`](../worker/src/index.js)), browser DuckDB-Wasm client ([`web/js/duckdb_client.js`](../web/js/duckdb_client.js)), and automated CI/CD gates.

---

## 1. Read-Only SQL Allow-Listing & Sandboxing (Defense in Depth)

Every LLM-generated SQL query is validated **twice** — first inside the Cloudflare Worker (`validateReadOnlySql`) before returning to the browser, and a second time inside the browser (`window.BioMedRxivDuckDB.validateSql`) immediately prior to `conn.query()`:

1. **Lexical comment & string-literal stripping:** A single-pass scanner strips SQL line comments (`-- ...`) and block comments (`/* ... */`) before inspection while blanking single-quoted string literals (`'...'` → `''`). This prevents comment-splitting bypasses (`DR/**/OP`) without creating false positives on legitimate biomedical titles containing words like `"dropout"` or `"update"`.
2. **Read-only statement prefix:** Only single-statement `SELECT` or `WITH` queries are permitted; any embedded semicolon (`;`) is rejected.
3. **Strict 3-view allow-list:** Every table reference in `FROM` / `JOIN` clauses (excluding CTE names declared in `WITH ... AS (...)` and `EXTRACT(... FROM ...)`) must match one of the three pinned views:
   * `preprints`
   * `clinical_trials`
   * `downstream_clinical`
   Direct string-path table sources (`FROM 'https://...'`, `FROM '/etc/passwd'`) are rejected.
4. **Blocked DuckDB catalog, DDL/DML, extension & remote I/O functions:** Explicitly blocks `DROP`, `DELETE`, `UPDATE`, `INSERT`, `ALTER`, `CREATE`, `REPLACE`, `TRUNCATE`, `ATTACH`, `DETACH`, `COPY`, `EXPORT`, `IMPORT`, `PRAGMA`, `LOAD`, `INSTALL`, `CALL`, `EXECUTE`, `SET`, `RESET`, `VACUUM`, `CHECKPOINT`, `USE`, `SECRET`, `READ_CSV*`, `READ_JSON*`, `READ_PARQUET`, `READ_TEXT`, `READ_BLOB`, `PARQUET_SCAN`, `CSV_SCAN`, `SQLITE_SCAN`, `GLOB`, `HTTP_GET`, `DUCKDB_SECRETS`, `DUCKDB_SETTINGS`, `DUCKDB_EXTENSIONS`, `CURRENT_SETTING`, `PG_CATALOG`, and `INFORMATION_SCHEMA`.
5. **Result cardinality clamping:** Queries without a `LIMIT` automatically receive `LIMIT 100`; queries specifying `LIMIT > 100` are clamped to `LIMIT 100`.

---

## 2. Prompt-Injection, Input Validation & BYOK Isolation

* **Request schema validation:** All `POST` endpoints (`/ask`, `/sql-plan`, `/sql-summarize`) validate JSON object structure, enforce question length (`2..1000` chars), strip control characters, bound context payload size (`<= 45 KB`), and restrict CORS strictly to `ALLOWED_ORIGINS`.
* **Prompt-injection isolation:** User questions are scanned for overt secret/prompt exfiltration attempts (`PROMPT_GUARDRAIL_BLOCKED`, HTTP `400`) and wrapped inside `<user_question>...</user_question>` XML delimiters with explicit system instructions treating everything inside as untrusted data.
* **Structured JSON-schema output enforcement:** `/sql-plan` parses and strictly type-checks `{ needs_sql: boolean, reason: string, sql: string | null }`, falling back safely to Tier 0/1 RAG if the model emits malformed output.
* **Zero-persistence BYOK:** Optional user API keys (`X-User-API-Key`, `X-User-Provider`) are stored exclusively in browser `sessionStorage` (cleared when the tab closes), transmitted over HTTPS, used strictly in memory for that single request, never logged, and never allowed to fall back onto owner secrets.
* **Abuse protection:** Shared free demo traffic is capped at `3` answers / 24 hours per IP (with 1 Deep Search counting as exactly 1 answer); BYOK traffic has a separate anti-abuse burst guard (`60` req / 10 min).

---

## 3. Visible Execution & Citation Audit Trail

Every AI response in the UI renders a collapsible **`Execution & Audit Log`** badge showing:
* Model name, route (`Cloudflare Worker Gateway`), BYOK/fallback indicator, and end-to-end / gateway / DuckDB-Wasm latency.
* Active dataset snapshot version, build timestamp, GitHub Release tag (`web/data/releases.json`), and active dashboard filter slice.
* Exact executed DuckDB-Wasm SQL query (for Deep Search) or exact Vectorize top-*k* retrieved DOIs / `NCT` IDs with cosine similarity scores.

---

## 4. Fail-Closed CI/CD Validation & Golden-Set Agent Evals

* **[`tests/test_data_contract.py`](../tests/test_data_contract.py) (Pydantic v2):** Validates `web/data/dashboard_data.json`, `web/data/releases.json`, and `web/data/parquet/*.parquet` (0% duplicate DOIs, 0% null DOIs/servers, valid clinical trial registry regexes, `>= 75%` ROR country coverage, and 1-to-1 NIH iCite DOI integrity).
* **[`tests/test_agent_evals.py`](../tests/test_agent_evals.py):** Executes 12 golden-set DuckDB SQL benchmarks, 15 adversarial SQL/prompt-injection checks directly against the real JS implementations (`worker/src/index.js` and `web/js/duckdb_client.js`), and Worker `audit` response contract checks.
* **Fail-closed enforcement:** Both suites run in `.github/workflows/ci.yml`, `.github/workflows/update-dataset.yml`, and `.github/workflows/deploy-pages.yml` (`REQUIRE_PARQUET_CONTRACT=1` before uploading the GitHub Pages artifact).
