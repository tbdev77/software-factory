.PHONY: setup test lint build-web run demo clean

PYTHON := .venv/bin/python
PYTEST := .venv/bin/pytest
RUFF := .venv/bin/ruff

setup:
	uv venv --python 3.12 .venv
	uv pip install --python $(PYTHON) -e "./factory-core[dev]"
	npm --prefix dashboard/web install

test:
	$(PYTEST) -v factory-core/tests

lint:
	$(RUFF) check --config factory-core/pyproject.toml factory-core/src factory-core/tests dashboard/api runtimes

build-web:
	npm --prefix dashboard/web run build

run:
	./scripts/run-local.sh

demo:
	$(PYTHON) -m factory.cli demo --root .

clean:
	rm -rf .factory_data .pytest_cache dashboard/web/dist
