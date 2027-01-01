# External prerequisites

- Local SQLite needs no account. Use fictional data.
- Gemini uses GEMINI_API_KEY and GEMINI_MODEL=gemini-3.5-flash-lite. The private configuration passed live verification. Restart the backend after changes. [Google API keys](https://aistudio.google.com/apikey)
- Groq uses GROQ_API_KEY and GROQ_FALLBACK_ENABLED=true in this authorized workspace. GROQ_MODEL defaults to openai/gpt-oss-20b. Live generation and controlled failover passed. [Groq console](https://console.groq.com/keys)
- The [live command](phases/PHASE_01.md) runs both providers. Clear VYAPARFLOW_LIVE_TEST after use. Keep secrets out of client variables and source control.
- PostgreSQL concurrency requires an isolated disposable database with migration privileges. Set DATABASE_URL and optionally MIGRATION_DATABASE_URL. Never reuse another project's database.
- Publishing requires authorized GitHub and Vercel destinations and isolated Neon branches. External deployment is deferred.
