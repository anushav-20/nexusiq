# NexusIQ — Autonomous GTM Intelligence Platform

[![CI](https://github.com/anushav-20/nexusiq/actions/workflows/ci.yml/badge.svg)](https://github.com/anushav-20/nexusiq/actions/workflows/ci.yml)
![Tests](https://img.shields.io/badge/tests-11%20passing-brightgreen)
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

> **Stack:** Python 3.12 · FastAPI · SQLAlchemy 2 · PostgreSQL (+ pgvector image) · Pandas · RapidFuzz · Celery + Redis · Prefect · Claude API · HubSpot API · Prometheus + Grafana · Docker · Pytest · GitHub Actions

**Two ways to run it:**

| Mode | What runs | Use it for |
| --- | --- | --- |
| **Offline mode** (default) | SQLite, deterministic heuristics instead of Claude, fake HubSpot in tests | Reviewers: clone, `pytest`, run the API, no keys needed |
| **Live mode** | Postgres, Redis, Celery worker, Claude and HubSpot via env vars | The real architecture: `docker compose up` |

---

## Contents

- [Why I built this](#why-i-built-this)
- [Screenshots](#screenshots)
- [Features](#features)
- [How it works (diagrams)](#how-it-works)
- [Quick start](#quick-start)
- [Scripts](#scripts)
- [Project structure](#project-structure)
- [Testing](#testing)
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
| **Multi-source ingestion** | CSV (`/ingest/csv`), JSON records (`/ingest/records`), HubSpot push/pull, Prefect flow (`app/flows.py`) |
| **Cleaning and matching** | Name, domain, email and number normalisation; duplicate detection by domain, exact name and fuzzy name; conflicting domains block a merge |
| **Enrichment** | Fields missing in one source are filled from another; sources are tracked per company |
| **AI research** | Summary, opportunities and decision makers via Claude, with a heuristic fallback (`app/ai/research.py`) |
| **Lead scoring** | Configurable weights for size, industry, funding recency, hiring and engagement; per-rule reasons; stored score history |
| **Prioritisation** | `/recommendations/daily`: ranked accounts, score change since the last run, top driver, best contact |
| **CRM sync** | HubSpot upsert, webhook receiver, conflict detection, `/sync/history` |
| **Sales intelligence** | Outreach email, talking points and a proposal outline per account |

## How it works

This section explains the system with diagrams. GitHub renders them automatically.

### 1. The big picture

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

## Scripts

| Command | Description |
| --- | --- |
| `pytest -q` | Run all tests |
| `uvicorn app.main:app --reload` | Start the API (SQLite by default) |
| `python -m app.flows` | Run the Prefect ingest → recommend flow |
| `celery -A app.tasks.celery worker` | Start the background worker |
| `docker compose up --build` | API, worker, Postgres, Redis, Prometheus, Grafana |

## Project structure

```text
app/main.py                  # FastAPI routes and Prometheus metrics
app/models.py                # SQLAlchemy models
app/ingestion/pipeline.py    # CSV and record ingestion, upsert and merge
app/processing/normalize.py  # Name, domain, email and number normalisation
app/processing/dedupe.py     # Duplicate detection
app/ai/research.py           # Claude research with fallback
app/scoring/engine.py        # Configurable, explainable scoring
app/prioritization.py        # Daily recommendations
app/sync/hubspot.py          # HubSpot client, push and webhook handler
app/sales_intel.py           # Outreach and proposal generation
app/flows.py                 # Prefect flow
app/tasks.py                 # Celery tasks
data/sample_companies.csv    # Demo dataset
tests                        # Pytest suite
```

## Testing

**11 automated tests** run in CI on every push and pull request.

| Layer | Examples |
| --- | --- |
| **Normalisation** | Company names, domains, money values (`$20M`) |
| **Matching** | Domain match, fuzzy name match, different domains stay separate, enrichment across sources |
| **Ingestion** | CSV with contacts, invalid rows counted as failed, email cleaning |
| **Scoring** | Score bounded 0-100, every rule has a reason |
| **API** | Daily ranking, offline research/outreach/proposal, HubSpot push, conflict detection, 404s, metrics |
| **Authentication** | Off by default; 401 for a missing or wrong key; `/health`, `/metrics` and docs stay public |

```bash
pytest -q
```

Tests run fully offline against in-memory SQLite. External services (Claude, HubSpot, Slack) are replaced by fakes or by the built-in fallbacks.

## Security

- Secrets come from environment variables (`.env.example` lists them); none are committed.
- SQLAlchemy parameterised queries throughout; request bodies validated by FastAPI/Pydantic.
- HubSpot failures never crash a request and are stored in `sync_log`.
- **API key authentication:** set `API_KEY` and every route except `/health`, `/metrics` and the docs requires an `X-API-Key` header (constant-time comparison). It is off by default for local development. In Swagger UI use the **Authorize** button.
- **Not included yet:** per-user accounts and HubSpot webhook signature verification (see Future improvements).

## Configuration

All configuration is read from environment variables in `app/config.py`. Copy `.env.example` to `.env` to start.

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./nexusiq.db` | Database connection |
| `API_KEY` | _(empty)_ | Empty = no authentication; set to require the `X-API-Key` header |
| `ANTHROPIC_API_KEY` | _(empty)_ | Empty = heuristic fallbacks; set for Claude |
| `CLAUDE_MODEL` | `claude-sonnet-5-5` | Model used for research and outreach |
| `HUBSPOT_TOKEN` | _(empty)_ | HubSpot private-app token |
| `REDIS_URL` | `redis://localhost:6379/0` | Celery broker |

## Deployment

- **Docker:** `docker build -t nexusiq .` builds the API image; `docker compose up --build` starts the full stack.
- **AWS:** the same image runs on ECS Fargate or App Runner. Use RDS PostgreSQL for `DATABASE_URL` and ElastiCache Redis for `REDIS_URL`, and run the worker as a second service from the same image.
- **Monitoring:** Prometheus scrapes `/metrics` (see `monitoring/prometheus.yml`); add it as a Grafana data source.
- **CI:** `.github/workflows/ci.yml` runs the tests and builds the Docker image.

## Future improvements

1. **Per-user authentication and roles** (JWT or SSO) on top of the API key, and per-rep ownership of accounts.
2. **HubSpot webhook signature verification** and a polling reconciler for missed events.
3. **pgvector similarity search** to find lookalike accounts (the Postgres image already ships the extension).
4. **LangGraph research agent** that browses public sources and cites them.
5. **Slack digest** of the daily recommendations.
6. **Alembic migrations** instead of `create_all`.
7. **Learned scoring weights** fitted from won/lost deals.

## Further documentation

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md): layers, data flow and the main design choices
- [`docs/DECISIONS.md`](docs/DECISIONS.md): architecture decision records
- [`CONTRIBUTING.md`](CONTRIBUTING.md): workflow and pull request checklist
- [`CHANGELOG.md`](CHANGELOG.md)
