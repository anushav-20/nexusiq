# NexusIQ — Autonomous GTM Intelligence Platform

[![CI](https://github.com/anushav-20/nexusiq/actions/workflows/ci.yml/badge.svg)](https://github.com/anushav-20/nexusiq/actions/workflows/ci.yml)
![Tests](https://img.shields.io/badge/tests-30%20total-brightgreen)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.11x-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Claude](https://img.shields.io/badge/Claude-API-D97757)

**🔗 Live demo:** none. This is a backend service. Clone it and run `pytest -q`, or start the API and open `/docs` for the interactive Swagger UI.

NexusIQ is a go-to-market intelligence backend. A sales rep opens it in the morning and gets a ranked list of accounts to contact, the reason for each, and the right person to contact. It has four parts:

1. **Ingestion:** CSV upload, JSON/API records and HubSpot, merged into one company and contact database.
2. **Data processing:** normalisation, duplicate detection across sources, and gap-filling enrichment.
3. **Account intelligence:** Claude-powered company research, explainable lead scoring and daily account recommendations.
4. **CRM sync:** HubSpot push, incoming webhooks, conflict detection and a synchronisation history.

> **Stack:** Python 3.12 · FastAPI · Pydantic · SQLAlchemy 2 · PostgreSQL + pgvector · Pandas · RapidFuzz · Prefect · Celery + Redis · Claude API · HubSpot API · Prometheus + Grafana · Docker · Pytest · GitHub Actions

**Two ways to run it:**

| Mode | What runs | Use it for |
| --- | --- | --- |
| **Offline mode** (default) | SQLite, deterministic heuristics instead of Claude, fake HubSpot in tests | Reviewers: clone, `pytest`, run the API, no keys needed |
| **Live mode** | PostgreSQL + pgvector, Redis, Celery or Prefect, Claude and HubSpot via env vars | The real architecture: `docker compose up` |

---

## Contents

- [Why I built this](#why-i-built-this)
- [Screenshots](#screenshots)
- [Features](#features)
- [How it works (diagrams)](#how-it-works)
- [Quick start](#quick-start)
- [API reference](#api-reference)
- [Scripts](#scripts)
- [Project structure](#project-structure)
- [Testing](#testing)
- [Verification status](#verification-status)
- [Security](#security)
- [Configuration](#configuration)
- [Deployment](#deployment)
- [Future improvements](#future-improvements)
- [Further documentation](#further-documentation)

## Why I built this

I built NexusIQ to show the whole GTM-engineering loop in one system: data pipelines, integrations, data modelling, AI agents, scoring and production reliability. The goal was a backend that answers “which account should I call today, and why?” and can prove its answer.

- **Data you can trust:** every record is normalised and de-duplicated, and a fuzzy match is never allowed to merge two companies that have different domains.
- **Explainable scoring:** each score is a sum of named rules, and every rule returns a plain-English reason.
- **Works offline:** Claude is used when `ANTHROPIC_API_KEY` is set. Without it, deterministic fallbacks keep the system and its tests running.
- **Safe integrations:** HubSpot failures are recorded in a sync log instead of crashing, and webhook updates that clash with newer local edits are flagged as conflicts instead of overwriting data.
- **Production habits:** background jobs, metrics, Docker, CI and automated tests.

## Screenshots

These are real screenshots of the running API: Swagger UI (`/docs`) calling the endpoints against seeded demo data (Claude is not configured, so AI fields come from the built-in fallbacks).

| API overview (Swagger UI) | Daily account recommendations |
| --- | --- |
| ![API overview (Swagger UI)](docs/screenshots/api-overview.webp) | ![Daily account recommendations](docs/screenshots/recommendations.webp) |

| Explainable lead score | AI company research |
| --- | --- |
| ![Explainable lead score](docs/screenshots/lead-score.webp) | ![AI company research](docs/screenshots/ai-research.webp) |

| Outreach email and talking points | Duplicate company detection |
| --- | --- |
| ![Outreach email and talking points](docs/screenshots/outreach.webp) | ![Duplicate company detection](docs/screenshots/duplicates.webp) |

| Prometheus metrics | |
| --- | --- |
| ![Prometheus metrics](docs/screenshots/metrics.webp) | |

## Features

| Area | What it does |
| --- | --- |
| **Multi-source ingestion** | CSV (`/ingest/csv`), JSON records (`/ingest/records`), paginated HubSpot pull with retry and 429 handling (`/integrations/hubspot/pull`), HubSpot webhooks |
| **Cleaning and matching** | Name, domain, email and number normalisation; duplicates found by domain, exact name and fuzzy name; two different domains never merge |
| **Enrichment** | Fields missing in one source are filled from another; every record keeps its list of sources |
| **Data-quality metrics** | `/quality/report`: completeness per company, field fill rates, decision-maker coverage, companies without contacts, duplicate candidates; invalid emails are counted at ingest |
| **AI research (Claude)** | `app/ai/research.py` calls Claude and **validates the answer with a Pydantic model** (`CompanyResearch`). Invalid output is discarded and the heuristic is used (`ai_error` explains why) |
| **Semantic search (pgvector)** | Companies have a `vector(64)` column on PostgreSQL. `/companies/{id}/lookalikes` and `/search?q=` rank by cosine distance with the pgvector `<=>` operator inside the database. Embeddings are deterministic feature hashes, not a learned model (swap `embed_text` for a hosted model) |
| **Lead scoring** | Configurable weights for size, industry, funding recency, hiring and engagement, with a reason for every rule and a stored score history |
| **Prioritisation** | `/recommendations/daily`: ranked accounts, score change since the last run, top driver, best contact |
| **HubSpot sync** | Upsert with retry and backoff, webhook receiver with **v3 signature verification**, conflict detection against newer local edits, `/sync/history` |
| **Workflows** | Prefect flow `nexusiq-daily` (ingest → embed → recommend) with task retries and a cron deployment (`python -m app.flows --serve`, default 07:00 daily); Celery beat task |
| **Sales intelligence** | Outreach email, talking points and a proposal outline per account |

## How it works

This section explains the system with diagrams. GitHub renders them automatically.

### 1. The big picture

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

Data from every source goes through one ingestion pipeline. Records are cleaned, matched against existing companies and merged. The scoring engine and Claude research read the merged data, and prioritisation turns the scores into a daily list.

### 2. The life of a record

```mermaid
sequenceDiagram
    participant Src as Source (CSV / API)
    participant P as Pipeline
    participant M as Matcher
    participant DB as Database
    Src->>P: raw record
    P->>P: normalise name, domain, numbers
    P->>M: find match (domain, then name)
    alt match found
        M->>DB: fill missing fields, add source
    else no match
        M->>DB: create company + contacts
    end
    DB-->>P: company id
```

## Quick start

Requires Python 3.12 or newer. No API keys are needed for the offline mode.

```bash
pip install -r requirements-dev.txt
pytest -q
uvicorn app.main:app --reload
curl -F file=@data/sample_companies.csv localhost:8000/ingest/csv
curl localhost:8000/recommendations/daily
```

Interactive API docs are served at `http://localhost:8000/docs`. To require a key, start with `API_KEY=mysecret` and send `-H 'X-API-Key: mysecret'`.

## API reference

Interactive docs: `/docs` (Swagger UI) and `/openapi.json`. Send `X-API-Key` when `API_KEY` is set.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/health`, `/metrics` | Liveness and Prometheus metrics (public) |
| POST | `/ingest/csv` | Upload a CSV (multipart `file`) |
| POST | `/ingest/records` | Ingest JSON company records |
| POST | `/integrations/hubspot/pull` | Pull companies from HubSpot (needs `HUBSPOT_TOKEN`) |
| GET | `/companies`, `/companies/{id}`, `/companies/duplicates` | List, read, duplicate candidates |
| POST | `/companies/{id}/research` | Claude research (validated), heuristic fallback |
| POST | `/companies/{id}/score` | Compute an explainable score |
| GET | `/companies/{id}/score/history` | Score history |
| GET | `/recommendations/daily` | Ranked accounts with reasons and best contact |
| GET | `/companies/{id}/lookalikes`, `/search?q=` | pgvector similarity search |
| POST | `/embeddings/refresh` | Recompute all embeddings |
| GET | `/quality/report` | Data-quality metrics |
| GET | `/companies/{id}/outreach`, `/companies/{id}/proposal` | Outreach and proposal drafts |
| POST | `/companies/{id}/sync` | Push a company to HubSpot |
| POST | `/webhooks/hubspot` | Receive HubSpot property changes (signed) |
| GET | `/sync/history` | Sync log including conflicts |

```bash
# ingest, then ask who to call today
curl -F file=@data/sample_companies.csv localhost:8000/ingest/csv
curl localhost:8000/recommendations/daily

# semantic search and lookalikes
curl 'localhost:8000/search?q=fintech+payments+uk&limit=3'
curl localhost:8000/companies/1/lookalikes

# with authentication enabled (API_KEY=mysecret)
curl -H 'X-API-Key: mysecret' localhost:8000/quality/report
```

## Scripts

| Command | Description |
| --- | --- |
| `pytest -q` | Run all tests (Postgres tests skip unless `TEST_POSTGRES_URL` is set) |
| `uvicorn app.main:app --reload` | Start the API (SQLite by default) |
| `python -m app.flows` | Run the Prefect flow once |
| `python -m app.flows --serve` | Serve the flow on its cron schedule |
| `celery -A app.tasks.celery worker --beat` | Background worker with the beat schedule |
| `docker compose up --build` | API, worker, Postgres + pgvector, Redis, Prometheus, Grafana |

## Project structure

```text
app/main.py                # FastAPI routes and Prometheus metrics
app/models.py              # SQLAlchemy models (companies with a vector column)
app/vectortype.py          # `vector(64)` on PostgreSQL, JSON elsewhere
app/embeddings.py          # Deterministic embeddings and cosine similarity
app/search.py              # pgvector search (SQL `<=>`) with a Python fallback
app/ingestion/pipeline.py  # CSV and record ingestion, upsert and merge
app/processing/            # Normalisation and duplicate detection
app/quality.py             # Data-quality metrics
app/ai/                    # Claude wrapper, Pydantic output schema, research
app/scoring/engine.py      # Configurable, explainable scoring
app/prioritization.py      # Daily recommendations
app/sync/hubspot.py        # HubSpot client, pull, push, retries, signature check, webhook handler
app/resilience.py          # Retry with exponential backoff
app/flows.py               # Prefect flow, retries and cron deployment
app/tasks.py               # Celery tasks
app/security.py            # API-key authentication
tests                      # Pytest suite (Postgres tests in `tests/test_postgres.py`)
```

## Architecture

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

More detail, including the reasoning behind the main choices, is in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) and [`docs/DECISIONS.md`](docs/DECISIONS.md).

## Testing

**30 automated tests**: 28 run in the main CI job, 2 needs PostgreSQL, each in its own CI job.

| Layer | What is checked |
| --- | --- |
| **Normalisation and matching** | Names, domains, money values; domain and fuzzy matching; enrichment across sources |
| **Ingestion** | CSV with contacts, invalid rows, invalid email counting |
| **Data quality** | Completeness, fill rates, decision-maker coverage, least complete companies |
| **Semantic search** | Embeddings are deterministic and normalised; lookalikes rank the same segment first; endpoints |
| **Claude path** (fake client) | Valid JSON accepted; empty summary, wrong types and non-JSON all rejected and replaced by the fallback |
| **HubSpot** (mock HTTP transport) | Pagination, `Authorization` header, retry on 429 then success, no retry on 400, v3 signature accepted / tampered / expired, webhook needs a valid signature |
| **Workflows** (real Prefect test harness) | Flow runs end to end, ingest task retries then recovers, cron is `0 7 * * *`, Celery task runs against the database |
| **Scoring and API** | Bounded explainable scores, daily ranking, outreach, conflicts |
| **Authentication** | Off by default; 401 for a missing or wrong key; public paths stay public |
| **PostgreSQL + pgvector** (CI job) | The column is a real `vector(64)`, `<=>` ranks lookalikes in the database |

```bash
pytest -q
```

Tests run offline against in-memory SQLite. Claude is replaced by a fake client and HubSpot, Slack and Gmail by mock HTTP transports; nothing in the suite calls a real external service.

## Verification status

What has been proven, and how. Anything marked "never run" works against fakes only.

| Area | Status |
| --- | --- |
| Ingestion, dedupe, scoring, quality, API | Tests pass locally and in CI |
| Prefect retries and schedule | Tested locally with Prefect's test harness; the deployment has not been served against a Prefect server |
| pgvector on PostgreSQL | Tested in the CI `postgres` job against the `pgvector/pgvector` image; the generated DDL was also checked against the PostgreSQL dialect locally |
| Claude API | Request wiring and output validation tested with a fake client; never called with a real API key |
| HubSpot | Requests, pagination, retries and signatures tested with a mock HTTP transport; never run against a real HubSpot account |

## Security

- Secrets come from environment variables (`.env.example` lists them); none are committed.
- **API key authentication:** set `API_KEY` and every route except `/health`, `/metrics` and the docs requires an `X-API-Key` header (constant-time comparison). Off by default. Use **Authorize** in Swagger UI.
- **HubSpot webhook signatures:** when `HUBSPOT_WEBHOOK_SECRET` is set, `/webhooks/hubspot` verifies the v3 signature (HMAC-SHA256, 5-minute replay window) and then does not need the API key. Set `PUBLIC_BASE_URL` when running behind a proxy.
- SQLAlchemy parameterised queries; request bodies validated by FastAPI and Pydantic; AI output validated before it is stored.
- HubSpot failures never crash a request and are stored in `sync_log`.
- **Not included yet:** per-user accounts and roles.

## Configuration

All configuration is read from environment variables in `app/config.py`. Copy `.env.example` to `.env` to start.

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./nexusiq.db` | Database. Use PostgreSQL for pgvector in the database |
| `API_KEY` | _(empty)_ | Empty = no authentication |
| `ANTHROPIC_API_KEY` | _(empty)_ | Empty = heuristic fallbacks; set for Claude |
| `CLAUDE_MODEL` | `claude-sonnet-5-5` | Model used for research and outreach |
| `HUBSPOT_TOKEN` | _(empty)_ | HubSpot private-app token |
| `HUBSPOT_WEBHOOK_SECRET` | _(empty)_ | Enables webhook signature verification |
| `PUBLIC_BASE_URL` | _(empty)_ | Public URL used to verify signatures behind a proxy |
| `NEXUSIQ_CRON` | `0 7 * * *` | Schedule for `python -m app.flows --serve` |
| `REDIS_URL` | `redis://localhost:6379/0` | Celery broker |

## Deployment

- **Docker:** `docker build -t nexusiq .` builds the API image; `docker compose up --build` starts the full stack.
- **AWS:** the same image runs on ECS Fargate or App Runner. Use RDS PostgreSQL for `DATABASE_URL` and ElastiCache Redis for `REDIS_URL`, and run the worker as a second service from the same image.
- **Monitoring:** Prometheus scrapes `/metrics` (see `monitoring/prometheus.yml`); add it as a Grafana data source.
- **CI:** `.github/workflows/ci.yml` runs the tests and builds the Docker image.

## Extending the project

- **New scoring rule:** add it to the configurable engine in `app/scoring/engine.py`.
- **New data source:** extend `app/ingestion/pipeline.py` (CSV and record ingestion already share it).
- **New CRM or sync target:** add a client beside `app/sync/hubspot.py`, reusing the retry helper in `app/resilience.py`.

## Future improvements

1. **Per-user authentication and roles** (JWT or SSO) and per-rep ownership of accounts.
2. **Learned embeddings** from a hosted embedding model instead of feature hashing, with an HNSW index on the vector column.
3. **LangGraph research agent** that browses public sources and cites them.
4. **Slack digest** of the daily recommendations.
5. **Alembic migrations** instead of `create_all`.
6. **Learned scoring weights** fitted from won and lost deals.

## Further documentation

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md): layers, data flow and the main design choices
- [`docs/DECISIONS.md`](docs/DECISIONS.md): architecture decision records
- [`CONTRIBUTING.md`](CONTRIBUTING.md): workflow and pull request checklist
- [`CHANGELOG.md`](CHANGELOG.md)
