"""Output formatters for lint reports."""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from typing import List
from xml.etree.ElementTree import Element, SubElement, tostring

from helm_linter.engine import LintReport
from helm_linter.rules import LintFinding, Severity


class Formatter(ABC):
    @abstractmethod
    def format(self, report: LintReport) -> str:
        ...


class TableFormatter(Formatter):
    """ASCII table output suitable for terminal display."""

    def format(self, report: LintReport) -> str:
        lines: List[str] = []
        summary = report.summary()

        if not report.findings:
            lines.append("All checks passed.")
            lines.append("")
            lines.append(
                f"Resources: {summary['resources']}  Rules: {summary['rules']}  "
                f"Errors: 0  Warnings: 0  Info: 0"
            )
            return "\n".join(lines)

        # Column widths
        sev_w = 8
        rule_w = max((len(f.rule_name) for f in report.findings), default=10)
        res_w = max((len(f.resource) for f in report.findings), default=10)
        msg_w = max((len(f.message) for f in report.findings), default=10)

        rule_w = max(rule_w, 4)
        res_w = max(res_w, 8)
        msg_w = min(max(msg_w, 7), 80)

        header = (
            f"{'SEVERITY':<{sev_w}}  {'RULE':<{rule_w}}  "
            f"{'RESOURCE':<{res_w}}  {'MESSAGE':<{msg_w}}"
        )
        sep = "-" * len(header)

        lines.append(header)
        lines.append(sep)

        severity_order = {Severity.ERROR: 0, Severity.WARNING: 1, Severity.INFO: 2}
        sorted_findings = sorted(report.findings, key=lambda f: severity_order.get(f.severity, 9))

        for f in sorted_findings:
            sev_label = f.severity.value.upper()
            msg = f.message[:msg_w]
            lines.append(
                f"{sev_label:<{sev_w}}  {f.rule_name:<{rule_w}}  "
                f"{f.resource:<{res_w}}  {msg:<{msg_w}}"
            )

        lines.append(sep)
        lines.append(
            f"Resources: {summary['resources']}  Rules: {summary['rules']}  "
            f"Errors: {summary['errors']}  Warnings: {summary['warnings']}  "
            f"Info: {summary['info']}"
        )
        return "\n".join(lines)


class JSONFormatter(Formatter):
    """JSON output for programmatic consumption."""

    def format(self, report: LintReport) -> str:
        data = {
            "summary": report.summary(),
            "passed": report.passed,
            "findings": [
                {
                    "rule_id": f.rule_id,
                    "rule_name": f.rule_name,
                    "severity": f.severity.value,
                    "resource": f.resource,
                    "message": f.message,
                }
                for f in report.findings
            ],
        }
        return json.dumps(data, indent=2)


class MarkdownFormatter(Formatter):
    """Markdown output suitable for PR comments."""

    def format(self, report: LintReport) -> str:
        lines: List[str] = []
        summary = report.summary()

        if report.passed:
            lines.append("## Helm Production Lint: PASSED")
        else:
            lines.append("## Helm Production Lint: FAILED")

        lines.append("")
        lines.append(
            f"| Metric | Count |\n|--------|-------|\n"
            f"| Resources | {summary['resources']} |\n"
            f"| Rules | {summary['rules']} |\n"
            f"| Errors | {summary['errors']} |\n"
            f"| Warnings | {summary['warnings']} |\n"
            f"| Info | {summary['info']} |"
        )

        if report.findings:
            lines.append("")
            lines.append("### Findings")
            lines.append("")
            lines.append("| Severity | Rule | Resource | Message |")
            lines.append("|----------|------|----------|---------|")
            for f in report.findings:
                lines.append(
                    f"| {f.severity.value.upper()} | {f.rule_name} | "
                    f"`{f.resource}` | {f.message} |"
                )

        return "\n".join(lines)


class JUnitFormatter(Formatter):
    """JUnit XML output for CI test reporting."""

    def format(self, report: LintReport) -> str:
        testsuites = Element("testsuites")
        testsuite = SubElement(
            testsuites,
            "testsuite",
            name="helm-production-lint",
            tests=str(len(report.findings) or 1),
            failures=str(len(report.errors)),
            warnings=str(len(report.warnings)),
        )

        if not report.findings:
            tc = SubElement(testsuite, "testcase", name="all-checks-passed")
        else:
            for f in report.findings:
                tc = SubElement(
                    testsuite,
                    "testcase",
                    name=f"{f.rule_id}: {f.resource}",
                    classname=f.rule_id,
                )
                if f.severity == Severity.ERROR:
                    failure = SubElement(tc, "failure", message=f.message, type=f.severity.value)
                    failure.text = f.message
                elif f.severity == Severity.WARNING:
                    # Encode warnings as system-out
                    so = SubElement(tc, "system-out")
                    so.text = f"WARNING: {f.message}"

        return tostring(testsuites, encoding="unicode", xml_declaration=True)


FORMATTERS = {
    "table": TableFormatter,
    "json": JSONFormatter,
    "markdown": MarkdownFormatter,
    "junit": JUnitFormatter,
}
