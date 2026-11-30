FROM apache/airflow:3.4.0

USER root
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

#create the empty folders as root and hand ownership to 'airflow' before installing
# so we never run a slow 'chown -R' across thousands of virtualenv files.

ENV UV_COMPILE_BYTECODE=1 \
	UV_LINK_MODE=copy \
	UV_PROJECT_ENVIRONMENT=/opt/project-venv

RUN mkdir -p /opt/project-venv /opt/project && \
	chown -R airflow:0 /opt/project-venv /opt/project

USER airflow
WORKDIR /opt/project
COPY --chown=airflow:0 pyproject.toml uv.lock ./
RUN uv sync --frozen --python 3.12 --group dbt --no-install-project


