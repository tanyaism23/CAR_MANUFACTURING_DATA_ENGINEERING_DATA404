.PHONY: test demo package validate
test:
	python -m pytest -q
demo:
	python -m scripts.demo
package:
	python -m scripts.workflow
	python -m scripts.package
	python -m analytics.quicksight_setup
validate: package
	terraform -chdir=infrastructure init -backend=false
	terraform -chdir=infrastructure validate
