"""Integration tests for the lint engine."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from helm_linter.engine import LintEngine
from helm_linter.rules import Severity

FIXTURES = Path(__file__).parent / "fixtures"


class TestLintEnginePassingChart:
    def test_no_errors(self):
        engine = LintEngine()
        report = engine.lint(str(FIXTURES / "passing-chart.yaml"))
        assert len(report.errors) == 0, [f.message for f in report.errors]

    def test_resources_counted(self):
        engine = LintEngine()
        report = engine.lint(str(FIXTURES / "passing-chart.yaml"))
        assert report.resources_checked == 3  # Deployment + HPA + PDB

    def test_passed_flag(self):
        engine = LintEngine()
        report = engine.lint(str(FIXTURES / "passing-chart.yaml"))
        assert report.passed is True


class TestLintEngineFailingChart:
    def test_has_errors(self):
        engine = LintEngine()
        report = engine.lint(str(FIXTURES / "failing-chart.yaml"))
        assert len(report.errors) > 0

    def test_passed_flag(self):
        engine = LintEngine()
        report = engine.lint(str(FIXTURES / "failing-chart.yaml"))
        assert report.passed is False

    def test_multiple_rule_failures(self):
        engine = LintEngine()
        report = engine.lint(str(FIXTURES / "failing-chart.yaml"))
        failed_rule_ids = {f.rule_id for f in report.findings}
        # Should fail probes, resources, latest tag, namespace, etc.
        assert "probes-defined" in failed_rule_ids
        assert "resource-limits" in failed_rule_ids
        assert "no-latest-tag" in failed_rule_ids


class TestLintEngineStrict:
    def test_strict_fails_on_warnings(self):
        engine = LintEngine()
        report = engine.lint(str(FIXTURES / "failing-chart.yaml"))
        assert report.passed_strict() is False


class TestLintEngineFormatters:
    """Smoke tests to ensure formatters don't crash."""

    def test_table(self):
        from helm_linter.formatters import TableFormatter
        engine = LintEngine()
        report = engine.lint(str(FIXTURES / "failing-chart.yaml"))
        output = TableFormatter().format(report)
        assert "ERROR" in output

    def test_json(self):
        import json
        from helm_linter.formatters import JSONFormatter
        engine = LintEngine()
        report = engine.lint(str(FIXTURES / "failing-chart.yaml"))
        output = JSONFormatter().format(report)
        data = json.loads(output)
        assert "findings" in data
        assert data["passed"] is False

    def test_markdown(self):
        from helm_linter.formatters import MarkdownFormatter
        engine = LintEngine()
        report = engine.lint(str(FIXTURES / "failing-chart.yaml"))
        output = MarkdownFormatter().format(report)
        assert "FAILED" in output

    def test_junit(self):
        from helm_linter.formatters import JUnitFormatter
        engine = LintEngine()
        report = engine.lint(str(FIXTURES / "failing-chart.yaml"))
        output = JUnitFormatter().format(report)
        assert "<testsuites>" in output
