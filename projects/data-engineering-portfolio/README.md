# 🌦️ Weather Data Platform
![CI](https://github.com/YOUR_USERNAME/data-engineering-portfolio/actions/workflows/ci.yml/badge.svg)

An end-to-end data engineering portfolio project, built in phases.

Resilient API extraction with Pydantic v2 data contracts and tenacity exponential backoff.

Medallion Data Lake on S3-compatible storage (MinIO): untouched Bronze JSON + Hive-partitioned Silver Parquet with explicit PyArrow schemas and idempotent partition overwrite.

Kimball Dimensional Modeling in PostgreSQL (Star Schema + hand-written SCD Type 2 point-in-time joins) and in dbt Core (staging → intermediate → marts, snapshots, seeds, source freshness, and 34 data tests).

Apache Airflow 3 daily orchestration with dependency isolation (/opt/project-venv), XComs, and parallel task branches.

CI/CD with GitHub Actions running Ruff, strict mypy, 37 pytest tests (against a live Postgres service container), and a full 44-node dbt build on every push.


## Phase 1: Resilient Python Ingestion
"I built a modular ingestion pipeline for a weather API. I separated the API's response contract from my internal row model using Pydantic, so schema changes upstream fail loudly at the boundary instead of corrupting downstream tables. The client retries only transient errors (429 and 5xx) using exponential backoff with jitter, and fails fast on 4xx. Storage is date-partitioned and idempotent, so backfills are safe. Everything's covered by unit tests that mock HTTP, including the retry behavior."

- Fetches hourly weather for 5 Asian cities from the Open-Meteo API
- Retries temporary failures with exponential backoff + jitter (tenacity)
- Validates every payload and row with Pydantic data contracts
- Idempotent, date-partitioned raw (JSON) and processed (CSV) storage
- Rotating log files; CLI for daily runs and backfills
- 17 unit tests (pytest + mocked HTTP), Ruff, strict mypy

## Run it
```bash
uv sync
uv run python -m weather_pipeline.main --date 2026-11-09
uv run pytest
```
## Phase 2: SQL Modeling
"I modeled hourly weather data as a Kimball star schema with a grain of one city per hour. The location dimension is SCD Type 2 with surrogate keys, valid-from/valid-to ranges and a partial unique index guaranteeing one current row per city. Facts are loaded with a point-in-time join, so each reading links to the dimension version that was valid when it was observed. Loads are idempotent: raw data is upserted, and facts are delete-and-insert per day inside a single transaction. I verified both SCD2 behavior and idempotency with integration tests against a real PostgreSQL instance. I also know which measures are additive: precipitation is summed, temperature is averaged."


![alt text](download.svg)

![alt text](download-1.svg)


## Phase 3: Docker Lake
"I containerized the pipeline with a multi-stage Dockerfile using uv, running as a non-root user, with dependency layers ordered for build caching. Docker Compose runs PostgreSQL, MinIO as S3-compatible object storage, and the pipeline as an on-demand job that waits on healthchecks. The pipeline writes a medallion-style lake: raw API JSON in a bronze layer, and validated data as Parquet with an explicit Arrow schema in a silver layer, Hive-partitioned by date and city. Writes use partition overwrite, so backfills are idempotent. The warehouse load reads from the lake, not the API, so stages are decoupled and the warehouse can be rebuilt at any time. For ad-hoc analysis I query the Parquet directly from S3 with DuckDB. Lake tests run against PyArrow's local filesystem, so they need no external services in CI."


## Phase 4: Clout Warehouse and DBT
"I followed an ELT pattern. A Python loader copies validated Parquet from my S3-compatible lake into a raw layer in BigQuery using load jobs. The table is partitioned by day, and each load overwrites only its own partition through a partition decorator, so backfills are idempotent and it works within the Sandbox's no-DML limits. Transformations are in dbt Core with staging, intermediate and marts layers: staging de-duplicates and adds surrogate keys, intermediate does joins and aggregations, and marts expose an hourly fact, a daily fact with rolling averages, and SCD1 and SCD2 location dimensions, the SCD2 one built with a dbt snapshot. I have 34 data tests, including generic tests, dbt_utils range and composite-key tests, a custom generic test, and singular tests such as a reconciliation between the hourly and daily facts. Source freshness alerts me if ingestion stops. The same project also runs against a local DuckDB target, which I use for development and CI."

![alt text](dbt_lineage_graph.png)

![alt text](google_cloud_bigquery.png)


## Phase 5: Airflow & CI/CD
"I orchestrated the platform with Apache Airflow 3 in Docker using LocalExecutor. To avoid dependency conflicts between Airflow and my project's packages—especially dbt and Pydantic—I extended the Airflow image with a multi-environment setup where uv installs the pipeline and dbt into an isolated /opt/project-venv from my lockfile. The daily DAG uses a TaskFlow @task to resolve the logical date and pass it via XCom to BashOperator tasks: it ingests to the MinIO Parquet lake first, fans out in parallel to load both the PostgreSQL star schema and the analytical warehouse raw layer, and then runs dbt build (8 models, seed, SCD2 snapshot, and 34 data tests) followed by dbt source freshness. Every stage is idempotent by date, so backfills and task retries never duplicate data. Finally, a GitHub Actions CI pipeline runs Ruff, strict mypy, 37 pytest tests against a live Postgres service container, and a full dbt build on every push and Pull Request."

![alt text](airflow_graph.png)



