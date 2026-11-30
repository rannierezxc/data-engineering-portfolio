"""tests for the phase5 airflow dag and github actions CI workflow (no airflow install needed)"""

import importlib.util
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

DAG_PATH = Path("airflow/dags/weather_platform_dag.py")
CI_PATH = Path(".github/workflows/ci.yml")


class FakeNode:
    """Records 'a>>b' and 'a >> [b,c]' dependnecy arrows"""

    def __init__(self, task_id: str, edges: set[tuple[str, str]], **kwargs: Any) -> None:
        self.task_id = task_id
        self.edges = edges
        self.kwargs = kwargs

    def __rshift__(self, other: "FakeNode | list[FakeNode]") -> "FakeNode | list[FakeNode]":
        targets = other if isinstance(other, list) else [other]
        for target in targets:
            self.edges.add((self.task_id, target.task_id))
        return other


def load_dag_with_fakes() -> tuple[ModuleType, dict[str, Any], set[tuple[str, str]]]:
    """import weather_platform_dag.py with tiny fake airflow modules to inspect its graph"""
    dag_meta: dict[str, Any] = {}
    edges: set[tuple[str, str]] = set()

    sdk_mod = ModuleType("airflow.sdk")
    bash_mod = ModuleType("airflow.providers.standard.operators.bash")

    def fake_dag(**kwargs: Any):
        dag_meta.update(kwargs)
        return lambda fn: fn

    def fake_task(fn):
        def wrapper(*args: Any, **kwargs: Any) -> FakeNode:
            return FakeNode(fn.__name__, edges)

        wrapper.fn = fn
        return wrapper

    sdk_mod.dag = fake_dag  # type: ignore[attr-defined]
    sdk_mod.task = fake_task  # type: ignore[attr-defined]
    bash_mod.BashOperator = lambda task_id, **kw: FakeNode(task_id, edges, **kw)  # type: ignore[attr-defined]

    saved = {name: sys.modules.get(name) for name in ("airflow", "airflow.sdk", bash_mod.__name__)}
    try:
        sys.modules["airflow"] = ModuleType("airflow")
        sys.modules["airflow.sdk"] = sdk_mod
        sys.modules[bash_mod.__name__] = bash_mod
        spec = importlib.util.spec_from_file_location("weather_platform_dag", DAG_PATH)
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module, dag_meta, edges
    finally:
        for name, original in saved.items():
            if original is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = original


def test_resolve_target_date_handles_scheduled_and_manual_runs():
    module, _, _ = load_dag_with_fakes()
    assert module.resolve_target_date("2026-11-10") == "2026-11-10"

    yesterday = (datetime.now(UTC).date() - timedelta(days=1)).isoformat()
    assert module.resolve_target_date(None) == yesterday
    assert module.resolve_target_date("None") == yesterday


def test_dag_metadata_and_task_dependencies():
    _, dag_meta, edges = load_dag_with_fakes()
    assert dag_meta["dag_id"] == "weather_platform_daily"
    assert dag_meta["schedule"] == "0 6 * * *"
    assert dag_meta["catchup"] is False
    assert dag_meta["max_active_runs"] == 1

    assert edges == {
        ("choose_target_date", "ingest_to_lake"),
        ("ingest_to_lake", "load_postgres"),
        ("ingest_to_lake", "load_warehouse"),
        ("load_warehouse", "dbt_build"),
        ("dbt_build", "dbt_source_freshness"),
    }


def test_ci_workflow_runs_linters_tests_and_dbt():
    content = CI_PATH.read_text(encoding="utf-8")
    for required in (
        "uv sync --frozen --all-groups",
        "uv run ruff check .",
        "uv run ruff format --check .",
        "uv run mypy weather_pipeline",
        "uv run pytest",
        "dbt build",
        "dbt source freshness",
    ):
        assert required in content
