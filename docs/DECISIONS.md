# Architecture decision records

## ADR 1: Claude with deterministic fallbacks

**Decision:** call Claude only when `ANTHROPIC_API_KEY` is set; otherwise use rule-based logic.
**Why:** tests are fast and repeatable, reviewers can run the project with no keys, and an API outage degrades quality instead of breaking the system.
**Trade-off:** two code paths per AI feature; the fallback is simpler than the model.

## ADR 2: SQLite by default, PostgreSQL in Docker

**Decision:** SQLAlchemy 2 with `DATABASE_URL`; SQLite locally and in tests, PostgreSQL in Compose and production.
**Why:** zero-setup development and tests.
**Trade-off:** schema is created with `create_all`; a production system should use Alembic migrations.

## ADR 3: Business logic in plain functions

**Decision:** FastAPI routes stay thin; logic takes a `Session` and returns plain data.
**Why:** it can be unit-tested directly and reused from Celery tasks, flows and scripts.

## ADR 4: pgvector in PostgreSQL, portable fallback elsewhere

**Decision:** one `EmbeddingType` column that is `vector(64)` on PostgreSQL and a JSON list on SQLite; `search.nearest` runs the `<=>` cosine query in SQL on PostgreSQL and ranks in Python otherwise.
**Why:** the real vector index and operator run where production runs, while tests and local use need no extension.
**Trade-off:** the Python path is only a functional equivalent. The PostgreSQL path is covered by the CI `postgres` job.

## ADR 5: Deterministic feature-hashing embeddings

**Decision:** `embed_text` hashes tokens and bigrams into 64 dimensions.
**Why:** no model download or network call, reproducible tests, and the same storage and query code works with a learned model later (change `embed_text` and `DIM`).
**Trade-off:** similarity reflects shared words and size or funding buckets, not meaning.

## ADR 6: Validate model output with Pydantic

**Decision:** Claude's JSON must validate against `CompanyResearch` or it is discarded for the heuristic.
**Why:** model output is untrusted input; nothing unvalidated reaches the database.
