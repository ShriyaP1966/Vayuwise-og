PY ?= python

.PHONY: install data train backtest test lint format typecheck audit serve docker

install:
	$(PY) -m pip install -r requirements.txt

data:
	$(PY) scripts/fetch_aqi.py
	$(PY) scripts/fetch_weather.py
	$(PY) scripts/prepare_data.py

train:
	$(PY) -m vayuwise.train

backtest:
	$(PY) -m vayuwise.backtest

test:
	$(PY) -m pytest --cov=vayuwise --cov-report=term-missing

lint:
	$(PY) -m ruff check vayuwise tests scripts
	$(PY) -m black --check vayuwise tests scripts

format:
	$(PY) -m black vayuwise tests scripts
	$(PY) -m ruff check --fix vayuwise tests scripts

typecheck:
	$(PY) -m mypy

audit:
	$(PY) -m pip_audit -r requirements.txt

serve:
	$(PY) -m uvicorn vayuwise.api:app --reload --port 8000

docker:
	docker build -t vayuwise .
	docker run --rm -p 7860:7860 vayuwise
