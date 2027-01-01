# Architecture

Conversation extraction uses a separate strict schema with the same provider and retry boundary. The server loads only the selected thread and its approved orders. A turn stores source evidence, clarification state and proposed lines. New changes can supersede older drafts for the same order. The decision service checks the order revision and stores the resulting receipt together with the operational write.

The Provider protocol separates Gemini and optional Groq HTTP requests from interpretation, validation and persistence. The retry loop runs inside the interpreter after source persistence. See [AI](AI.md).

The source is persisted before a provider call. The interpreter cannot write orders. The approval service rechecks the reviewed version and catalogue price, then saves the order and proposal state in one transaction. See [database](DATABASE.md).

The React client requests relative /api paths. Vite proxies them to loopback FastAPI. SQLAlchemy reads a SQLite file locally, with a psycopg driver for PostgreSQL. Alembic runs separately from server startup. The browser receives coarse readiness only. The server boundary owns validation, persistence and error redaction.

## From customer message to approved actions

```mermaid
flowchart TD
    A["Typed message or reviewed voice transcript"] --> B["Workspace and selected conversation"]
    B --> C["Gemini interpretation with optional Groq fallback"]
    B --> D["Manual entry"]
    C --> E["Field evidence and deterministic business checks"]
    D --> E
    E --> F["Owner edits, clarifies, rejects or approves"]
    F --> G["Transactional revalidation and execution"]
    G --> H["Orders, stock, mock payments and audit events"]
    H --> I["Exception inbox and daily reconciliation"]
```

The model never receives a database write capability. The source is retained if a provider fails, and an owner can complete the same review manually. Claim reporting, receipt verification, refunds and preparation have separate replay-safe decisions.

## Production entrypoint

`backend.vercel:app` serves the same API and built Vite frontend on one origin. The API routes have precedence over the static mount. Production requires PostgreSQL and marks the owner cookie Secure. The runtime uses a pooled Neon endpoint with no per-function SQLAlchemy pool. Alembic uses a separately supplied direct migration endpoint. [Deployment guide](DEPLOYMENT.md)

