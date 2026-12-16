FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DAGSTER_HOME=/opt/dagster/dagster_home

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt
# Pre-install DuckDB extensions so the stack runs offline after the image is built.
RUN python -c "import duckdb; con = duckdb.connect(); con.execute('INSTALL httpfs'); con.execute('INSTALL postgres'); con.close()"

COPY . /app

RUN mkdir -p /opt/dagster/dagster_home \
    && cp /app/docker/dagster/dagster.yaml /opt/dagster/dagster_home/dagster.yaml \
    && cp /app/docker/dagster/workspace.yaml /opt/dagster/dagster_home/workspace.yaml

EXPOSE 3000

CMD ["dagster", "dev", "-m", "orchestrator", "-h", "0.0.0.0", "-p", "3000"]
