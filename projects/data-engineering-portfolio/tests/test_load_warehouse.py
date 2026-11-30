"""warehouse loader tests: real duckdb in a temp file, and a fake bigquery client (no acc)."""

from datetime import date

import pytest
from pyarrow import fs

from weather_pipeline.lake import LAKE_SCHEMA, readings_to_table, write_curated_parquet
from weather_pipeline.load_warehouse import load_to_bigquery, load_to_duckdb, read_lake_days
from weather_pipeline.models import WeatherResponse
from weather_pipeline.settings import Settings
from weather_pipeline.transform import to_readings

DAY = date(2026, 11, 10)
LOCAL = fs.LocalFileSystem()


@pytest.fixture
def lake(tmp_path, manila, sample_payload) -> str:
    """a temp-folder lake holding one city-day (3 readings)"""
    bucket = tmp_path.as_posix()
    readings = to_readings(manila, WeatherResponse.model_validate(sample_payload))
    write_curated_parquet(readings_to_table(readings, DAY), filesystem=LOCAL, bucket=bucket)
    return bucket


def test_read_lake_days_restores_partition_columns(lake):
    table = read_lake_days([DAY], filesystem=LOCAL, bucket=lake)
    assert table.schema == LAKE_SCHEMA
    assert table.num_rows == 3
    assert set(table.column("city").to_pylist()) == {"Manila"}


def test_read_lake_days_ignores_other_dates(lake, tmp_path):
    assert read_lake_days([date(2026, 1, 1)], filesystem=LOCAL, bucket=lake).num_rows == 0
    empty = (tmp_path / "nothing").as_posix()
    assert read_lake_days([DAY], filesystem=LOCAL, bucket=empty).num_rows == 0


def test_duckdb_load_is_idempotent(lake, tmp_path):
    table = read_lake_days([DAY], filesystem=LOCAL, bucket=lake)
    db = (tmp_path / "new_folder" / "warehouse.duckdb").as_posix()  # folder doesnt exist yet
    assert load_to_duckdb(table, db) == 3
    assert load_to_duckdb(table, db) == 3  # same day again:replaced not doubled, thus idempotent


class FakeJob:
    def result(self) -> None:
        return None


class FakeBigQueryClient:
    """records what our code asked bigquery to do, instead of calling google"""

    def __init__(self) -> None:
        self.datasets: list[str] = []
        self.tables: list[tuple[str, str, int]] = []
        self.loads: list[tuple[str, str]] = []

    def create_dataset(self, dataset, exists_ok: bool) -> None:
        self.datasets.append(f"{dataset.project}.{dataset.dataset_id}")

    def create_table(self, table, exists_ok: bool) -> None:
        self.tables.append((table.table_id, table.time_partitioning.field, len(table.schema)))

    def load_table_from_file(self, file_obj, table_id, job_config) -> FakeJob:
        self.loads.append((table_id, job_config.write_disposition))
        return FakeJob()


def test_bigquery_overwrites_one_partition_per_day(lake):
    table = read_lake_days([DAY], filesystem=LOCAL, bucket=lake)
    settings = Settings(postgres_password="x", s3_secret_key="x", gcp_project_id="my-proj")
    client = FakeBigQueryClient()

    assert load_to_bigquery(table, settings, client=client) == 3
    assert client.datasets == ["my-proj.raw"]
    assert client.tables == [("weather_readings", "reading_date", 10)]
    assert client.loads == [("my-proj.raw.weather_readings$20261110", "WRITE_TRUNCATE")]


def test_bigquery_needs_a_project(lake):
    table = read_lake_days([DAY], filesystem=LOCAL, bucket=lake)
    settings = Settings(postgres_password="x", s3_secret_key="x", gcp_project_id=None)
    with pytest.raises(SystemExit):
        load_to_bigquery(table, settings, client=FakeBigQueryClient())
