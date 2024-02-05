"""Lint engine: orchestrates parsing, rule loading, and execution."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from helm_linter.parser import Resource, load_chart
from helm_linter.rules import (
    LintFinding,
    Rule,
    Severity,
    load_default_rules,
    load_rules_from_yaml,
)


@dataclass
class LintReport:
    """Aggregated results from a lint run."""

    findings: List[LintFinding] = field(default_factory=list)
    resources_checked: int = 0
    rules_evaluated: int = 0

    @property
    def errors(self) -> List[LintFinding]:
        return [f for f in self.findings if f.severity == Severity.ERROR]

    @property
    def warnings(self) -> List[LintFinding]:
        return [f for f in self.findings if f.severity == Severity.WARNING]

    @property
    def infos(self) -> List[LintFinding]:
        return [f for f in self.findings if f.severity == Severity.INFO]

    @property
    def passed(self) -> bool:
        return len(self.errors) == 0

    def passed_strict(self) -> bool:
        return len(self.errors) == 0 and len(self.warnings) == 0

    def summary(self) -> Dict[str, int]:
        return {
            "resources": self.resources_checked,
            "rules": self.rules_evaluated,
            "errors": len(self.errors),
            "warnings": len(self.warnings),
            "info": len(self.infos),
        }


class LintEngine:
    """Core engine that loads rules, parses charts, and runs checks."""

    def __init__(
        self,
        rules: Optional[List[Rule]] = None,
        rules_dir: Optional[str] = None,
    ) -> None:
        self.rules: List[Rule] = []

        if rules is not None:
            self.rules = rules
        else:
            self.rules = load_default_rules()

        if rules_dir is not None:
            self._load_custom_rules(rules_dir)

    def _load_custom_rules(self, rules_dir: str) -> None:
        import os
        from pathlib import Path

        p = Path(rules_dir)
        if p.is_file():
            self.rules.extend(load_rules_from_yaml(str(p)))
        elif p.is_dir():
            for fname in sorted(os.listdir(p)):
                if fname.endswith((".yaml", ".yml")):
                    self.rules.extend(load_rules_from_yaml(str(p / fname)))

    def lint(self, chart_path: str) -> LintReport:
        """Run all rules against a rendered chart and return a report."""
        resources = load_chart(chart_path)
        report = LintReport(resources_checked=len(resources), rules_evaluated=len(self.rules))

        for rule in self.rules:
            findings = rule.check(resources)
            report.findings.extend(findings)

        return report

    def lint_resources(self, resources: List[Resource]) -> LintReport:
        """Run all rules against pre-parsed resources."""
        report = LintReport(resources_checked=len(resources), rules_evaluated=len(self.rules))

        for rule in self.rules:
            findings = rule.check(resources)
            report.findings.extend(findings)

        return report
