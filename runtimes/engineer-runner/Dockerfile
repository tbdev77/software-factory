FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends git curl && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/software-factory
COPY factory-core /opt/software-factory/factory-core
COPY runtimes/engineer-runner/entrypoint.py /opt/software-factory/entrypoint.py

RUN pip install --no-cache-dir /opt/software-factory/factory-core

ENTRYPOINT ["python", "/opt/software-factory/entrypoint.py"]
