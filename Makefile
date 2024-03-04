.PHONY: install test lint clean

install:
	pip install -e ".[dev]"

test:
	pytest tests/ -v --tb=short

coverage:
	pytest tests/ -v --cov=helm_linter --cov-report=term-missing

lint-example:
	helm-lint lint --chart-path tests/fixtures/passing-chart.yaml
	helm-lint lint --chart-path tests/fixtures/failing-chart.yaml || true

list-rules:
	helm-lint list-rules

clean:
	rm -rf build/ dist/ *.egg-info __pycache__ .pytest_cache .coverage
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
