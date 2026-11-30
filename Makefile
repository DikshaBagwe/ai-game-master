PYTHON ?= python

.PHONY: install run test

install:
	$(PYTHON) -m pip install -r requirements.txt

run:
	$(PYTHON) -m app

test:
	MOCK_LLM=1 $(PYTHON) -m unittest
