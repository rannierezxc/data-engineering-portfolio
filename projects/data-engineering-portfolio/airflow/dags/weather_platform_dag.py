"""daily airflow DAG for the weather data platform.

Flow:
        choose_target_date -> ingest_to_lake -> [load_postgres, load_warehouse]
        load_warehouse -> dbt_build -> dbt_source_freshness
"""

from datetime import UTC, datetime, timedelta

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import dag, task

PROJECT_DIR = "/opt/project"
DBT_DIR = f"{PROJECT_DIR}/dbt/weather_dbt"
VENV_BIN = "/opt/project-venv/bin"
PYTHON = f"{VENV_BIN}/python"
DBT = f"{VENV_BIN}/dbt"

# every bashoperator task inherits this: ouir projects isolated virtualenv is first on PATH
TASK_ENV = {
    "PATH": f"{VENV_BIN}:/usr/local/bin:/usr/bin:/bin",
    "DBT_DUCKDB_PATH": f"{PROJECT_DIR}/data/warehouse.duckdb",
}


def resolve_target_date(ds: str | None) -> str:
    """use airflow's logical date (YYYY-MM-DD) when scheduled, or yesterdays on manual runs."""
    if ds and ds != "None":
        return ds
    return (datetime.now(UTC).date() - timedelta(days=1)).isoformat()


@dag(
    dag_id="weather_platform_daily",
    description="End-to-end daily pipeline: Open-Meteo -> MinIO lake -> Postgres & dbt marts",
    schedule="0 6 * * *",  # everyday at 06:00 UTC
    start_date=datetime(2026, 11, 1, tzinfo=UTC),
    catchup=False,
    max_active_runs=1,
    default_args={
        "owner": "data-engineering",
        "retries": 2,
        "retry_delay": timedelta(minutes=2),
    },
    tags=["weather", "elt", "dbt"],
)
def weather_platform_daily() -> None:
    @task
    def choose_target_date(ds: str | None = None) -> str:
        return resolve_target_date(ds)

    target_date = choose_target_date()
    date_expr = "{{ ti.xcom_pull(task_ids='choose_target_date') }}"

    ingest_to_lake = BashOperator(
        task_id="ingest_to_lake",
        cwd=PROJECT_DIR,
        env=TASK_ENV,
        append_env=True,
        bash_command=f"{PYTHON} -m weather_pipeline.pipeline ingest --date {date_expr}",
    )

    load_postgres = BashOperator(
        task_id="load_postgres",
        cwd=PROJECT_DIR,
        env=TASK_ENV,
        append_env=True,
        bash_command=f"{PYTHON} -m weather_pipeline.pipeline load-postgres --date {date_expr}",
    )

    load_warehouse = BashOperator(
        task_id="load_warehouse",
        cwd=PROJECT_DIR,
        env=TASK_ENV,
        append_env=True,
        bash_command=f"{PYTHON} -m weather_pipeline.pipeline load-warehouse --date {date_expr}",
    )

    dbt_build = BashOperator(
        task_id="dbt_build",
        cwd=DBT_DIR,
        env=TASK_ENV,
        append_env=True,
        bash_command=f"{DBT} deps && {DBT} build",
    )

    dbt_source_freshness = BashOperator(
        task_id="dbt_source_freshness",
        cwd=DBT_DIR,
        env=TASK_ENV,
        append_env=True,
        bash_command=f"{DBT} source freshness",
    )

    # dependency graph (arrows):
    # 	choose_target_date -> ingest_to_lake -> [load_postgres, load_warehouse]
    # 	load_warehouse -> dbt_build -> dbt_source_freshness
    target_date >> ingest_to_lake >> [load_postgres, load_warehouse]
    load_warehouse >> dbt_build >> dbt_source_freshness


weather_platform_daily()
