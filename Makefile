SHELL := /bin/bash
PYTHON ?= .venv/bin/python

.PHONY: help test hooks local-sync-index local-search local-ask local-cli local-eval

help:
	@echo "make test             - pytest con el .venv del Acer"
	@echo "make hooks            - instala el hook que bloquea push directo a main"
	@echo "make local-sync-index - copia .chroma/ del Lenovo al Acer (solo lectura en el servidor)"
	@echo "make local-search Q=… - retrieval sin LLM contra el índice local"
	@echo "make local-ask Q=…    - RAG completo (Ollama de hp) contra el índice local"
	@echo "make local-cli        - REPL local sin Telegram"
	@echo "make local-eval       - evaluación de retrieval (tests/evals/queries.json)"

test:
	$(PYTHON) -m pytest -q

hooks:
	@mkdir -p .git/hooks
	@printf '%s\n' '#!/usr/bin/env bash' 'guard="$$(git rev-parse --show-toplevel)/scripts/pre-push-guard.sh"' '[ -x "$$guard" ] || exit 0' 'exec "$$guard" "$$@"' > .git/hooks/pre-push
	@chmod +x .git/hooks/pre-push scripts/pre-push-guard.sh
	@echo "Hook pre-push instalado: main solo acepta commits que ya están en dev."

local-sync-index:
	./scripts/sync_index.sh

local-search:
	@test -n "$(Q)" || (echo 'Uso: make local-search Q="pregunta"'; exit 1)
	$(PYTHON) scripts/search.py "$(Q)"

local-ask:
	@test -n "$(Q)" || (echo 'Uso: make local-ask Q="pregunta"'; exit 1)
	$(PYTHON) -m manual_taller_rag.interfaces.cli "$(Q)"

local-cli:
	$(PYTHON) -m manual_taller_rag.interfaces.cli

local-eval:
	$(PYTHON) scripts/evaluate.py $(if $(ARGS),$(ARGS),--min-hit 0.90)
