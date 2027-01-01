# R6 · Source checks

The review layer previously accepted a quantity found anywhere in a model quotation, including pickup times, quoted prices and a different product. It now excludes dates, clocks, money and weight expressions before checking the quantity. Multiple conflicting quantities and conflicting cake weights require clarification. Removing a line or replacing a cake size also removes its outdated product evidence. The source text remains available in the conversation.

The API regression tests cover five unsupported number cases, ambiguous alternatives and stale draft revisions. They verify HTTP 422 and an empty ledger when approval is attempted on an unresolved proposal. The regular backend suite passed 142 cases. The 24 opt-in provider cases and seven PostgreSQL cases are separate. [Regression](../../tests/backend/test_conversations.py) · [Source checks](../../backend/conversations.py)

The speech hints use a short vocabulary prompt when a language is selected. The earlier failed Hinglish result remains in the [speech report](PHASE_R05.md). The supported evidence rules remain deliberately narrow. Conventional owner entry is available when source wording cannot be resolved safely.
