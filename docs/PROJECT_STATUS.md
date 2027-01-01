# Project status

**LOCAL RELEASE READY · PERMANENT FEATURE FREEZE · 1 January 2027 IST · schema `0011`.** All mandatory local acceptance gates pass on loopback (`http://127.0.0.1:8000` and `http://127.0.0.1:5173`). Regional-language speech accuracy (`Hindi`, `Hinglish`, `Kannada`, `Tamil`, `Telugu`), physical microphone testing, native-speaker review, hosted deployment, independent baker interviews, and demo recording remain **`PENDING`** external/manual verification.

## Final Verified Test & Audit Summary (`schema 0011`, `19` SQLite tables)

- **Backend Python (`pytest tests/backend`)**: `178 passed, 32 skipped, 0 failed` (all `32` skipped tests are explicitly documented in [FINAL_LOCAL_AUDIT.md](FINAL_LOCAL_AUDIT.md#review-of-all-32-skipped-backend-tests): `24` opt-in external live AI cases + `8` PostgreSQL-dialect concurrency tests that execute & pass `8/8` in isolated PostgreSQL).
- **Frontend Unit (`npx vitest run`)**: `5 passed, 0 failed` (connection recovery, 5 WCAG AA theme contrast ratios `>= 4.5:1`, all `359` UI keys across `hi`, `kn`, `ta`, `te`).
- **Chromium E2E (`npm run browser`)**: `57 passed, 0 failed, 0 skipped` across `1440x900`, `1024x768`, `390x844`, and `320px`.
- **Isolated PostgreSQL `18.3` (`scripts/postgres_audit.py --deployment-smoke --psycopg`)**: `8 passed, 0 failed` + loopback production ASGI smoke + cluster restart persistence.
- **Static, Build & Security Gates**: `ruff check .`, `npm run lint`, `npm run build` (`tsc --noEmit && vite build`), `alembic check` (`0011`), `scripts/release_audit.py`, `npm audit --omit=dev` (`0` vulnerabilities), OSV check across `41` locked Python packages in `uv.lock` (`0` advisories), `pip check` (`0` broken dependencies), SQLite `PRAGMA integrity_check` (`ok`), `PRAGMA foreign_key_check` (`[]`), and live UI walkthrough (`0` console errors, `21/21` images loaded, `13/13` zero-overflow routes).
- **Bounded Live AI Refresh (`0011`)**: Executed `9` live `gemini-3.5-flash-lite` pipeline cases + `1` direct `openai/gpt-oss-20b` extraction (`10/10` valid business/safety enforcement; see [AI_EVALUATION.md](AI_EVALUATION.md)). Historical `"Do Yatine"` / `"Duolingo"` Hinglish speech failure remains preserved verbatim in [PHASE_R05.md](recovery/PHASE_R05.md).
- **GitHub Publication**: Published cleanly to `https://github.com/Arpit248-3/VyaparFlow` (`main`, stacked atop preserved team `qumi-app/` history `e2e76dc` through `4a94ffc`..`58fb6d2`; `253` files verified in isolated checkout with zero secrets/DBs).
