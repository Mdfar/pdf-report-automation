.PHONY: help install api run demo preview bench test lint samples clean

PY ?= python
PERIOD ?= 2026-Q2
CONCURRENCY ?= 4

help:
	@echo "install   install dependencies and the Chromium build Playwright needs"
	@echo "api       serve the mock portfolio API on :8000"
	@echo "run       generate the full batch from in-process data"
	@echo "demo      generate the full batch over the REST API (needs 'make api')"
	@echo "preview   render one client (CLIENT=CLI-0007) and keep the HTML"
	@echo "bench     concurrency sweep, writes docs/benchmark.json"
	@echo "test      full test suite; 'make test FAST=1' skips the browser tests"
	@echo "samples   refresh samples/ with committed example reports"

install:
	$(PY) -m pip install -r requirements.txt
	$(PY) -m pip install -e .
	$(PY) -m playwright install chromium

api:
	$(PY) -m uvicorn mock_api.main:app --reload --port 8000

run:
	reportgen run $(PERIOD) --concurrency $(CONCURRENCY)

demo:
	reportgen run $(PERIOD) --source api --concurrency $(CONCURRENCY)

preview:
	reportgen preview $(PERIOD) --client $(or $(CLIENT),CLI-0001)

bench:
	$(PY) scripts/benchmark.py --clients 40 --levels 1,2,4,6,8,12 --out docs/benchmark.json

test:
ifdef FAST
	$(PY) -m pytest -q -m "not slow"
else
	$(PY) -m pytest -q
endif

lint:
	$(PY) -m ruff check reportgen mock_api tests scripts

samples:
	$(PY) scripts/make_samples.py

clean:
	rm -rf output/*.pdf output/*.html output/manifest.csv output/run_summary.json
