# Needs a POSIX shell (Linux, macOS, or Git Bash on Windows) and Python 3.10+.
ifeq ($(OS),Windows_NT)
PYTHON ?= python
VENV_PYTHON := .venv/Scripts/python.exe
else
PYTHON ?= python3
VENV_PYTHON := .venv/bin/python
endif

STAMP := .venv/.installed

.PHONY: install run test eval

# Runs automatically the first time, and again when requirements change.
install: $(STAMP)

$(STAMP): requirements.txt
	$(PYTHON) -m venv .venv
	$(VENV_PYTHON) -m pip install -r requirements.txt
	$(VENV_PYTHON) -c "open('$(STAMP)', 'w').close()"

run: $(STAMP)
	$(VENV_PYTHON) -m app

test: export MOCK_LLM = 1
test: $(STAMP)
	$(VENV_PYTHON) -m unittest

# Needs the app to be running (make run) in another terminal.
eval: $(STAMP)
	$(VENV_PYTHON) -m eval.run_eval
