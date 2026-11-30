# Architecture

## Overview

```mermaid
flowchart LR
    S1([CSV]) --> I
    S2([JSON / API]) --> I
    S3([HubSpot pull + webhooks]) --> I
    PF[[Prefect flow<br/>retries + cron]] --> I
    I[Ingestion pipeline] --> N[Normalise<br/>+ dedupe + enrich]
    N --> DB[(PostgreSQL<br/>+ pgvector)]
    DB --> Q[Data-quality metrics]
    DB --> R[Claude research<br/>Pydantic-validated]
    DB --> SC[Scoring engine]
    DB --> V[Semantic search<br/>lookalike accounts]
    R --> P[Prioritisation]
    SC --> P
    P --> API[REST API]
    DB <--> H[HubSpot push<br/>+ signed webhooks]
```

## Layers

- `app/main.py`: FastAPI routes and Prometheus metrics
- `app/models.py`: SQLAlchemy models (companies with a vector column)
- `app/vectortype.py`: `vector(64)` on PostgreSQL, JSON elsewhere
- `app/embeddings.py`: Deterministic embeddings and cosine similarity
- `app/search.py`: pgvector search (SQL `<=>`) with a Python fallback
- `app/ingestion/pipeline.py`: CSV and record ingestion, upsert and merge
- `app/processing/`: Normalisation and duplicate detection
- `app/quality.py`: Data-quality metrics
- `app/ai/`: Claude wrapper, Pydantic output schema, research
- `app/scoring/engine.py`: Configurable, explainable scoring
- `app/prioritization.py`: Daily recommendations
- `app/sync/hubspot.py`: HubSpot client, pull, push, retries, signature check, webhook handler
- `app/resilience.py`: Retry with exponential backoff
- `app/flows.py`: Prefect flow, retries and cron deployment
- `app/tasks.py`: Celery tasks
- `app/security.py`: API-key authentication
- `tests`: Pytest suite (Postgres tests in `tests/test_postgres.py`)

## Cross-cutting choices

- **Offline-first AI:** every Claude call has a deterministic fallback, so tests and demos need no network.
- **Thin API layer:** routes validate input and call plain functions that take a SQLAlchemy `Session`; the logic is testable without HTTP.
- **Injected clients:** the database session, Claude client and HTTP clients can be swapped in tests (FastAPI dependency overrides, `_client()` hooks, `httpx.MockTransport`).
- **Observability:** Prometheus counters at `/metrics`; state changes are stored as rows (history, audit, steps, lineage or dead letters) rather than only logged.
- **CI:** the main job runs the offline suite; a `postgres` job runs the PostgreSQL tests.
