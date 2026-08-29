.PHONY: install test demo validate clean

install:
	pip install -e ".[dev,mcp]"

test:
	python -m pytest -q

# aplica o projeto-demo num diretório temporário e mostra o status
demo:
	rm -rf /tmp/harness-demo
	python -m harness.cli --project /tmp/harness-demo init
	python -m harness.cli --project /tmp/harness-demo apply --auto-approve
	python -m harness.cli --project /tmp/harness-demo status

# valida o catálogo canônico (../components.yaml)
validate:
	python -m harness.cli --project .. validate

clean:
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
	rm -rf .pytest_cache *.egg-info
