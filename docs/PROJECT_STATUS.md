# Project status

**2 January 2027 IST · Evaluator available · schema `0012`**

The [public evaluator](https://vyaparflow-evaluator.vercel.app) opens without a Vercel account. Use fictional demonstration data only. Payments are simulated. Voice controls, WhatsApp imports and workspace reset are restricted on this deployment. See the [hosted verification report](EVALUATOR_AUDIT.md) for access, isolation, multilingual checks and the separate opt-in test results.

## Historical local release · 1 January 2027

**LOCAL RELEASE READY · PERMANENT FEATURE FREEZE · 1 January 2027 IST · schema `0011`.** All mandatory local acceptance gates pass on loopback (`http://127.0.0.1:8000` and `http://127.0.0.1:5173`; temporary public `cloudflared` tunnel & proxy cleanly stopped prior to freeze). Regional-language speech accuracy (`Hindi`, `Hinglish`, `Kannada`, `Tamil`, `Telugu`), physical microphone testing, native-speaker review, hosted deployment, independent baker interviews, and demo recording remain **`PENDING`** external/manual verification.

## Final Verified Test & Audit Summary (`schema 0011`, `19` SQLite tables)

- **Backend Python (`pytest tests/backend`)**: **`217 passed, 32 skipped, 0 failed`** (`178` core + `39` parameterized master scenarios across Groups A–L; all `32` skipped tests are explicitly documented in [MASTER_AUDIT_REPORT.md](final_audit/MASTER_AUDIT_REPORT.md#3-audit-of-all-32-skipped-backend-tests): `24` opt-in external live AI cases + `8` PostgreSQL-dialect concurrency tests that execute & pass `8/8` in isolated PostgreSQL).
- **Frontend Unit (`npx vitest run`)**: **`5 passed, 0 failed`** (`3` files: connection recovery, `5` WCAG AA theme contrast ratios `>= 4.5:1`, full `5`-language key parity across `hi`, `kn`, `ta`, `te`).
- **Chromium E2E (`npm run browser`)**: **`60 passed, 0 failed, 0 skipped`** (`57` core + `FA-GOLDEN-DAY`, `FA-DEFECT-CE-UI`, `FA-RESPONSIVE-THEMES-CATALOGUE` across `1440x900`, `1024x768`, `390x844`, and `320px`).
- **Isolated PostgreSQL `18.3` (`scripts/postgres_audit.py`)**: **`8 passed, 0 failed`** (concurrent locks, duplicate approvals, `revision` races, verify vs webhook races).
- **Concurrency Read Benchmark (`scripts/workspace_benchmark.py`)**: **`40` requests / `4` workers / `0` failures**, `p50 = 100.4 ms`, `p95 = 220.18 ms`, `440` queries (`0.65 ms` median).
- **Static, Build & Security Gates**: `ruff check backend tests` (`0`), `npm run lint` (`0`), `npm run build` (`0`), `alembic check` (`0` at `0011`), `scripts/release_audit.py` (`0` across `286` release files + `28` built assets), `npm audit` (`0` vulnerabilities), `api.osv.dev` batch check across `41` installed `.venv` Python packages (`40` runtime/dev clean; `pip 25.0.1` has `12` installer advisories), SQLite `PRAGMA integrity_check` (`ok`), `PRAGMA foreign_key_check` (`[]`), and preserved manually tested WhatsApp workspace `6551e436-a76f-4620-829e-5b32b77d6493`.
- **Refreshed Live AI + Browser Evidence (`0011`)**: Executed `9/9` live `gemini-3.5-flash-lite` pipeline cases ([`LIVE_AI_EVALUATION_RESULTS.json`](final_audit/LIVE_AI_EVALUATION_RESULTS.json); fallback `openai/gpt-oss-20b` configured & tested) + real Live AI Chromium DB verification ([`LIVE_BROWSER_EVIDENCE.json`](final_audit/LIVE_BROWSER_EVIDENCE.json); Defects A–E fixed cleanly). Historical `"Do Yatine"` / `"Duolingo"` Hinglish speech failure remains preserved verbatim in [PHASE_R05.md](recovery/PHASE_R05.md).
- **Master Audit Package**: [`MASTER_AUDIT_REPORT.md`](final_audit/MASTER_AUDIT_REPORT.md) · [`RELEASE_DECISION.md`](final_audit/RELEASE_DECISION.md).
- **GitHub Synchronization**: Pushed & verified on `https://github.com/Arpit248-3/VyaparFlow` (`main`, stacked atop preserved team history `e2e76dc` cleanly with zero secrets/DBs).
