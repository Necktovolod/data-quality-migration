.PHONY: install generate validate dry-run migrate ai-rules test pipeline clean

PY ?= python

install:
	$(PY) -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt

generate:
	$(PY) -m src.generate_data --clients 500 --seed 42

validate:
	$(PY) -m src.validate

dry-run:
	$(PY) -m src.migrate --dry-run

migrate:
	$(PY) -m src.migrate

ai-rules:
	$(PY) -m src.ai_rules --schema old --out docs/data_quality_rules_ai.md

test:
	$(PY) -m pytest

# Полный сценарий: данные -> профилирование -> сухой прогон -> миграция
pipeline: generate validate dry-run migrate

clean:
	rm -f data/*.db data/*.csv data/*.json
