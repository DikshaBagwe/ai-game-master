PYTHON ?= python

.PHONY: install run test eval

install:
	$(PYTHON) -m pip install -r requirements.txt

run:
	$(PYTHON) -m app

test:
	MOCK_LLM=1 $(PYTHON) -m unittest

# Needs the app to be running (make run) in another terminal.
eval:
	$(PYTHON) -m eval.run_eval
