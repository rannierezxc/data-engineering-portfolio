"""phase4: copy curated parquet from the lake into warehouse raw layer, for dbt.

Two interchangeable targets (pick one with WAREHOUSE_TARGET in .env)
        bigquery -> <project>.raw.weather_readings (google bigquery, cloud)
        duckdb   -> data/warehouse.duckdb, raw.weather_readings (local file, no account)

both loads are idempotent: re-loading a day replaces that day.
"""

import io
import logging
from datetime import date
from pathlib import Path
from typing import Any

import duckdb
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.dataset as ds
import pyarrow.parquet as pq
from pyarrow import fs

from weather_pipeline.lake import CURATED_PREFIX, LAKE_SCHEMA
from weather_pipeline.settings import Settings

logger = logging.getLogger(__name__)

RAW_TABLE = "weather_readings"

# tell pyarrow the types of the folder-name columns (otherwise both come back as text)
PARTITIONING = ds.partitioning(pa.schema([("reading_date", pa.date32()), ("city", pa.string())]), flavor="hive")


def read_lake_days(dates: list[date], *, filesystem: fs.FileSystem, bucket: str) -> pa.Table:
    """All curated rows for the given dates, with exactly the LAKE_SCHEMA columns and types"""
    root = f"{bucket}/{CURATED_PREFIX}"
    if filesystem.get_file_info(root).type == fs.FileType.NotFound:
        return LAKE_SCHEMA.empty_table()
    dataset = ds.dataset(root, filesystem=filesystem, format="parquet", partitioning=PARTITIONING)
    table = dataset.to_table(filter=ds.field("reading_date").isin(dates))
    return table.select(LAKE_SCHEMA.names).cast(LAKE_SCHEMA)


def load_to_duckdb(table: pa.Table, database_path: str) -> int:
    """local warehouse: delete the days we're loading, then insert them, in one transaction"""
    Path(database_path).parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(database_path) as con:
        con.register("incoming", table)  # lets sql see the arrow tabel as a view
        con.execute("CREATE SCHEMA IF NOT EXISTS raw")
        con.execute(f"CREATE TABLE IF NOT EXISTS raw.{RAW_TABLE} as SELECT * FROM incoming WHERE false")
        con.execute("BEGIN TRANSACTION")
        con.execute(f"DELETE FROM raw.{RAW_TABLE} WHERE reading_date in (SELECT DISTINCT reading_date FROM incoming)")
        con.execute(f"INSERT INTO raw.{RAW_TABLE} SELECT * FROM incoming")
        con.execute("COMMIT")
        row = con.execute(f"SELECT  count(*) FROM raw.{RAW_TABLE}").fetchone()
    return int(row[0]) if row else 0


def to_parquet_bytes(table: pa.Table) -> io.BytesIO:
    buffer = io.BytesIO()
    pq.write_table(table, buffer)
    buffer.seek(0)
    return buffer


def load_to_bigquery(table: pa.Table, settings: Settings, client: Any = None) -> int:
    """Cloud warehouse: one load per day, overwriting just that day's partition"""
    from google.cloud import bigquery  # imported here so local-only users dont need it

    if not settings.gcp_project_id:
        raise SystemExit("Set GCP_PROJECT_ID in .env to load into BigQuery")
    client = client or bigquery.Client(project=settings.gcp_project_id)

    dataset_id = f"{settings.gcp_project_id}.{settings.bq_raw_dataset}"
    dataset = bigquery.Dataset(dataset_id)
    dataset.location = settings.bq_location
    client.create_dataset(dataset, exists_ok=True)

    # create the table once, with an explicit schema, partitioned by day on reading_date
    raw_table = bigquery.Table(f"{dataset_id}.{RAW_TABLE}", schema=bigquery_schema(bigquery))
    raw_table.time_partitioning = bigquery.TimePartitioning(field="reading_date")
    client.create_table(raw_table, exists_ok=True)

    loaded = 0
    for day in sorted(set(table.column("reading_date").to_pylist())):
        day_table = table.filter(pc.equal(table["reading_date"], pa.scalar(day, pa.date32())))
        # "table$20261110" = just the 2026-11-10 partition. WRITE_TRUNCATE replaces only it.
        table_id = f"{dataset_id}.{RAW_TABLE}${day:%Y%m%d}"
        job_config = bigquery.LoadJobConfig(
            source_format=bigquery.SourceFormat.PARQUET,
            write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
        )
        job = client.load_table_from_file(to_parquet_bytes(day_table), table_id, job_config=job_config)
        job.result()  # wait, and raise if BigQuery rejected the data
        loaded += day_table.num_rows
        logger.info("BigQuery: loaded %d rows into %s", day_table.num_rows, table_id)
    return loaded


def bigquery_schema(bigquery: Any) -> list[Any]:
    """the lake contract (LAKE_SCHEMA) translated into bigquery column types
    All colmns are nullable because parquet columns written by pyarrow are nullable;
    NOT NULL rules are enforced by pydantic before the lake and by dbt tests after it.
    """

    types = {"city": "STRING", "reading_date": "DATE"}
    types |= {"reading_time": "TIMESTAMP", "ingested_at": "TIMESTAMP"}
    return [bigquery.SchemaField(name, types.get(name, "FLOAT64")) for name in LAKE_SCHEMA.names]
