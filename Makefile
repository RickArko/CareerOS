SHELL := bash

# Override on the command line, e.g.:
#   make rebuild JOB=db/jobs/Acme/Senior-Engineer
JOB     ?= db/jobs/example/role
BUCKET  ?= $(CAREEROS_SITE_BUCKET)
PROFILE ?= $(AWS_PROFILE)

.PHONY: help install ingest rebuild publish deploy test lint format

help: ## Show available targets
	@grep -E '^[a-zA-Z0-9_-]+:.*?## ' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "%-12s %s\n", $$1, $$2}'

install: ## Install dependencies via uv
	@uv sync

ingest: ## Re-ingest markdown into the SQLite catalog
	@unset VIRTUAL_ENV && uv run careeros career ingest

rebuild: ## Regenerate resume/cover_letter HTML+PDF for $(JOB)
	@unset VIRTUAL_ENV && uv run careeros career rebuild "$(JOB)" --no-auto-import --no-site

publish: ## Publish $(JOB) site to its public subdomain
	@unset VIRTUAL_ENV && AWS_PROFILE="$(PROFILE)" CAREEROS_SITE_BUCKET="$(BUCKET)" \
		uv run careeros career site publish "$(JOB)/posting.md" --bucket "$(BUCKET)"

deploy: rebuild ingest publish ## Rebuild + ingest + publish in one shot

test: ## Run pytest
	@uv run pytest

lint: ## Run ruff + mypy
	@uv run ruff check src/
	@uv run mypy src/

format: ## Format src/ with ruff
	@uv run ruff format src/
