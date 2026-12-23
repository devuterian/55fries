.PHONY: bootstrap build verify test

PYTHON ?= python3

# make build test verify를 함께 실행하면 두 목표가 bootstrap 한 번을 공유한다.
bootstrap:
	$(PYTHON) scripts/manage_db.py bootstrap

build: bootstrap
	$(PYTHON) scripts/manage_db.py build

verify: bootstrap
	$(PYTHON) scripts/validate_json.py
	$(PYTHON) scripts/manage_db.py verify

test:
	$(PYTHON) -m unittest discover -s tests -v
