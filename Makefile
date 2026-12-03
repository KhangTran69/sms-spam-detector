# Developer entry points for the Philippine SMS spam/scam detector.
#
#   make install        install runtime dependencies
#   make dev-install    install runtime + dev/CI tooling
#   make redis-install  install optional shared rate-limit client
#   make test           run the pytest suite
#   make lint           ruff lint + format check
#   make format         apply ruff formatting
#   make typecheck      mypy on src/ + api/
#   make train          train and save models/spam_detector_v1.pkl
#   make evaluate       held-out evaluation + threshold sweep + PH holdout
#   make benchmark      validate, train, and report in one isolated output directory
#   make datasets       download and normalize an approved Kaggle corpus locally
#   make eval           evaluate a model on a normalized external CSV
#   make split-consented create private development and sealed evaluation CSVs
#   make rehearse-consented run a disposable synthetic consent/evaluation rehearsal
#   make feedback-summary summarize the anonymous feedback queue
#   make triage-feedback rank feedback by error category for human review
#   make demo           train/evaluate using tracked synthetic fixtures only
#   make serve          run the FastAPI service with reload
#   make macos-install  install persistent per-user macOS service
#   make macos-status   inspect service, API, and model readiness
#   make docker-build   build the container image
#   make docker-run     run the image with ./models mounted read-only
#   make clean          remove caches (never touches data/ or models/)
#   make pilot-preflight dry-run the donation intake flow with synthetic fixtures
#   make check-headlines check public copy for unsupported performance claims
#   make check-docs      verify every docs page is reachable from docs/README.md
#   make check-model-card verify MODEL_CARD.md matches the code and served model
#   make check-docs-drift run all three documentation drift guards
#   make constraints   regenerate all Python constraint tiers together
#   make check-constraints verify checked-in tiers match pyproject.toml
#   make upgrade-constraints refresh all tiers to newest allowed versions
#   make check-api-contract verify the HTTP API contract (schemas, error envelope, UI paths)
#   make check-program-status verify the program gate index against PROGRAM_18M.md
#   make g1b-status          report the nine pending G1b decision fields
#   make check-g1b          refuse until the G1b slate is signed and applied
#   make apply-g1b DECISIONS=... TEMPLATE=... OUTPUT=...  write a new private candidate draft
#   make rehearse-backup     run the timed synthetic backup/recovery drill

PYTHON ?= .venv/bin/python
PIP ?= $(PYTHON) -m pip
IMAGE ?= philippine-sms-spam-detector:local
PORT ?= 8000
DEMO_MODEL ?= models/demo_synthetic.pkl
DEMO_EVALUATION ?= data/processed/demo-synthetic.json
BENCHMARK_DIR ?= data/processed/benchmark-run
OPERATING_FPR ?= 0.05
DATASET ?= ph-spam-marketing-sms
PREFLIGHT_OUTPUT ?= data/donations/pilot-preflight.json
PREFLIGHT_CONTACT ?= pilot-preflight@example.test

.PHONY: help install dev-install package-install redis-install test lint format typecheck doctor check-headlines check-docs check-model-card check-docs-drift constraints check-constraints upgrade-constraints train evaluate datasets eval split-consented rehearse-consented export-donations pilot-preflight benchmark benchmark-perf demo serve macos-install macos-status macos-stop macos-restart macos-uninstall docker-build docker-run clean feedback-summary triage-feedback check-api-contract program-status check-program-status g1b-status check-g1b apply-g1b rehearse-backup

help:
	@sed -n '1,41p' Makefile
install:
	$(PIP) install -r requirements.txt

dev-install:
	$(PIP) install -r requirements.txt -r requirements-dev.txt

package-install:
	$(PIP) install -e ".[dev]"

redis-install:
	$(PIP) install -e ".[redis]"

test:
	$(PYTHON) -m pytest -q

lint:
	$(PYTHON) -m ruff check .
	$(PYTHON) -m ruff format --check .

format:
	$(PYTHON) -m ruff format .

typecheck:
	$(PYTHON) -m mypy src api

doctor:
	$(PYTHON) scripts/doctor.py

train:
	$(PYTHON) -m src.train

evaluate:
	$(PYTHON) -m src.evaluate

datasets:
	PYTHONPATH="$(CURDIR)" $(PYTHON) scripts/download_datasets.py --dataset "$(DATASET)"

eval:
	@test -n "$(DATA)" || { echo "Set DATA to a normalized CSV; keep consented files in protected local storage" >&2; exit 2; }
	$(PYTHON) -m src.public_evaluation --dataset "$(DATA)" $(if $(MODEL),--model "$(MODEL)",) $(if $(OUTPUT_DIR),--output-dir "$(OUTPUT_DIR)",) $(if $(EVALUATION_PLAN),--evaluation-plan "$(EVALUATION_PLAN)",) $(if $(TRAINING_DATA),--training-data "$(TRAINING_DATA)",) $(if $(filter 1,$(REDACT_PII)),--redact-pii,) --operating-fpr "$(OPERATING_FPR)"

check-headlines:
	$(PYTHON) scripts/check_headline_claims.py

check-docs:
	$(PYTHON) scripts/check_docs_index.py

check-model-card:
	$(PYTHON) scripts/check_model_card.py

check-api-contract:
	$(PYTHON) scripts/check_api_contract.py

check-program-status:
	$(PYTHON) scripts/check_program_status.py

g1b-status:
	$(PYTHON) scripts/check_g1b_decisions.py

check-g1b:
	$(PYTHON) scripts/check_g1b_decisions.py --require-complete

apply-g1b:
	@test -n "$(DECISIONS)" && test -n "$(TEMPLATE)" && test -n "$(OUTPUT)" || (echo "Set DECISIONS, TEMPLATE and OUTPUT to private paths."; exit 2)
	$(PYTHON) scripts/check_g1b_decisions.py --decisions "$(DECISIONS)" --template "$(TEMPLATE)" --apply "$(OUTPUT)"

rehearse-backup:
	$(PYTHON) -m scripts.rehearse_donation_recovery

program-status: check-program-status

check-docs-drift: check-headlines check-docs check-model-card

constraints:
	$(PYTHON) scripts/update_constraints.py

check-constraints:
	$(PYTHON) scripts/update_constraints.py --check

upgrade-constraints:
	$(PYTHON) scripts/update_constraints.py --upgrade

split-consented:
	@test -n "$(DATA)" || { echo "Set DATA to a private consented intake CSV" >&2; exit 2; }
	@test -n "$(DEVELOPMENT_DIR)" || { echo "Set DEVELOPMENT_DIR to a new private directory for development data" >&2; exit 2; }
	@test -n "$(EVALUATION_DIR)" || { echo "Set EVALUATION_DIR to a separate private directory controlled by the test custodian" >&2; exit 2; }
	$(PYTHON) -m src.consented_split --input "$(DATA)" --development-output-dir "$(DEVELOPMENT_DIR)" --evaluation-output-dir "$(EVALUATION_DIR)" $(if $(VALIDATION_SIZE),--validation-size "$(VALIDATION_SIZE)",) $(if $(TEST_SIZE),--test-size "$(TEST_SIZE)",)

rehearse-consented:
	$(PYTHON) -m src.consented_rehearsal

export-donations:
	@test -n "$(OUTPUT)" || { echo "Set OUTPUT to a private, new CSV path outside the repository (or under ignored data/donations/)" >&2; exit 2; }
	$(PYTHON) -m scripts.export_donations $(if $(DATABASE),--database "$(DATABASE)",) --output "$(OUTPUT)"

pilot-preflight:
	SMSD_DONATIONS_ENABLED=1 SMSD_DONATIONS_OPERATOR_CONTACT="$(PREFLIGHT_CONTACT)" $(PYTHON) -m scripts.pilot_preflight --output "$(PREFLIGHT_OUTPUT)"

feedback-summary:
	$(PYTHON) -m src.feedback $(if $(FEEDBACK_PATH),--path "$(FEEDBACK_PATH)",) $(if $(OUTPUT),--output "$(OUTPUT)",)

triage-feedback:
	$(PYTHON) -m src.active_learning $(if $(FEEDBACK_PATH),--path "$(FEEDBACK_PATH)",) $(if $(OUTPUT),--output "$(OUTPUT)",)

benchmark:
	@test -n "$(DATA)" || { echo "Set DATA to an approved training CSV; see docs/BENCHMARKING.md" >&2; exit 2; }
	$(PYTHON) -m src.benchmark --data "$(DATA)" --output-dir "$(BENCHMARK_DIR)" $(if $(SUPPLEMENTS),--supplement $(SUPPLEMENTS),--no-supplements) $(if $(HOLDOUT),--holdout "$(HOLDOUT)",--holdout none)

benchmark-perf:
	$(PYTHON) scripts/benchmark_performance.py

demo:
	@mkdir -p "$(dir $(DEMO_MODEL))" "$(dir $(DEMO_EVALUATION))"
	$(PYTHON) -m src.train --data data/raw/ph_supplement.csv \
		--supplement data/raw/ph_supplement_2.csv data/raw/ph_supplement_3.csv \
		data/raw/ph_supplement_4.csv data/raw/ph_supplement_5.csv \
		--holdout data/raw/ph_holdout.csv --output "$(DEMO_MODEL)" \
		--model-version synthetic-demo --text-features combined
	$(PYTHON) -m src.evaluate --data data/raw/ph_supplement.csv \
		--supplement data/raw/ph_supplement_2.csv data/raw/ph_supplement_3.csv \
		data/raw/ph_supplement_4.csv data/raw/ph_supplement_5.csv \
		--holdout data/raw/ph_holdout.csv --model "$(DEMO_MODEL)" \
		--plot none --json-out "$(DEMO_EVALUATION)"
	$(PYTHON) scripts/demo_smoke.py --model "$(DEMO_MODEL)"

serve:
	@command -v "$(PYTHON)" >/dev/null 2>&1 || { echo "Python not found at $(PYTHON). Create .venv and run: make dev-install" >&2; exit 2; }
	$(PYTHON) -m api.cli --host 127.0.0.1 --port $(PORT) --reload

macos-install:
	$(PYTHON) -m api.macos_service install --port $(PORT) $(if $(MODEL),--model "$(MODEL)",)

macos-status:
	$(PYTHON) -m api.macos_service status

macos-stop:
	$(PYTHON) -m api.macos_service stop

macos-restart:
	$(PYTHON) -m api.macos_service restart

macos-uninstall:
	$(PYTHON) -m api.macos_service uninstall

docker-build:
	docker build -t $(IMAGE) .

docker-run:
	docker run --rm -p 127.0.0.1:$(PORT):8000 \
		-v "$(CURDIR)/models:/app/models:ro" \
		-e SMSD_MODEL_PATH=/app/models/spam_detector_v1.pkl \
		$(IMAGE)

clean:
	rm -rf .pytest_cache .ruff_cache .mypy_cache htmlcov .coverage coverage.xml build/ dist/ *.egg-info
	find . \( -name .venv -o -name venv \) -prune -o -type d -name __pycache__ -prune -exec rm -rf {} +
	find . \( -name .venv -o -name venv \) -prune -o -type f -name '*.py[cod]' -delete
