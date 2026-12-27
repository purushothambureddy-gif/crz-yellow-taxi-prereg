PY ?= py
PYTHONPATH := src

.PHONY: check-env verify-lock write-locks generate-fixtures run-synthetic test

check-env:
	PYTHONPATH=$(PYTHONPATH) $(PY) -m crz_study.cli check-env

verify-lock:
	PYTHONPATH=$(PYTHONPATH) $(PY) -m crz_study.cli verify-lock

write-locks:
	PYTHONPATH=$(PYTHONPATH) $(PY) -m crz_study.cli write-locks

generate-fixtures:
	PYTHONPATH=$(PYTHONPATH) $(PY) -m crz_study.cli generate-fixtures

run-synthetic:
	PYTHONPATH=$(PYTHONPATH) $(PY) -m crz_study.cli run-synthetic

test:
	PYTHONPATH=$(PYTHONPATH) $(PY) -m unittest discover -s tests -v
