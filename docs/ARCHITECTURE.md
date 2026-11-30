# Architecture

## Overview

```mermaid
flowchart LR
    S1([CSV]) --> I
    S2([JSON / API]) --> I
    S3([HubSpot]) --> I
    I[Ingestion pipeline] --> N[Normalise<br/>+ dedupe + enrich]
    N --> DB[(PostgreSQL)]
    DB --> R[Claude research]
    DB --> SC[Scoring engine]
    R --> P[Prioritisation]
    SC --> P
    P --> API[REST API<br/>daily recommendations]
    DB <--> H[HubSpot sync<br/>+ webhooks]
    P --> OUT[Outreach + proposal<br/>suggestions]
```

Data from every source goes through one ingestion pipeline. Records are cleaned, matched against existing companies and merged. The scoring engine and Claude research read the merged data, and prioritisation turns the scores into a daily list.

## Layers

- `app/main.py`: FastAPI routes and Prometheus metrics
- `app/models.py`: SQLAlchemy models
- `app/ingestion/pipeline.py`: CSV and record ingestion, upsert and merge
- `app/processing/normalize.py`: Name, domain, email and number normalisation
- `app/processing/dedupe.py`: Duplicate detection
- `app/ai/research.py`: Claude research with fallback
- `app/scoring/engine.py`: Configurable, explainable scoring
- `app/prioritization.py`: Daily recommendations
- `app/sync/hubspot.py`: HubSpot client, push and webhook handler
- `app/sales_intel.py`: Outreach and proposal generation
- `app/flows.py`: Prefect flow
- `app/tasks.py`: Celery tasks
- `data/sample_companies.csv`: Demo dataset
- `tests`: Pytest suite

## Cross-cutting choices

- **Offline-first AI:** every Claude call has a deterministic fallback, so tests and demos need no network.
- **Thin API layer:** routes validate input and call plain functions that take a SQLAlchemy `Session`; the logic is testable without HTTP.
- **Dependency overrides in tests:** the database session (and external clients) are swapped through FastAPI dependencies.
- **Observability:** Prometheus counters at `/metrics`; state changes are stored as rows (history, audit or step tables) rather than only logged.
