# Changelog

## 0.1.0

- Initial release: multi-source ingestion; cleaning and matching; enrichment; ai research; lead scoring, and more. See the README for the full feature list.

## 0.2.0

- Added screenshots of the running API.
- Added optional API-key authentication (`API_KEY`, `X-API-Key` header).

## 0.3.0

- Added pgvector semantic search (lookalikes, `/search`), Pydantic-validated AI output, data-quality metrics, HubSpot pull with retries and v3 signature verification, and a scheduled Prefect flow with retries.
- Added tests for the Claude path, HubSpot over HTTP, Prefect and Celery, plus a PostgreSQL + pgvector CI job.
