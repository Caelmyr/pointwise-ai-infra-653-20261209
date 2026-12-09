PYTHON ?= python3.11
.PHONY: test session

test:
	$(PYTHON) -B -m unittest discover -s tests -v

session:
	$(PYTHON) -B split_cli.py --catalog cases/catalog.ndjson
