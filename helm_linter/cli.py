"""CLI interface for helm-production-linter."""

from __future__ import annotations

import sys
from typing import Optional

import click

from helm_linter import __version__
from helm_linter.engine import LintEngine
from helm_linter.formatters import FORMATTERS
from helm_linter.rules import BUILTIN_RULES, Severity


@click.group()
@click.version_option(version=__version__)
def main() -> None:
    """Validate Helm charts against production readiness standards."""


@main.command()
@click.option(
    "--chart-path",
    required=True,
    type=click.Path(exists=True),
    help="Path to rendered YAML file or directory.",
)
@click.option(
    "--rules-dir",
    default=None,
    type=click.Path(exists=True),
    help="Path to custom rules YAML file or directory.",
)
@click.option(
    "--output-format",
    type=click.Choice(["table", "json", "markdown", "junit"]),
    default="table",
    help="Output format.",
)
@click.option(
    "--strict",
    is_flag=True,
    default=False,
    help="Treat warnings as errors (exit 1 on warnings).",
)
@click.option(
    "--quiet",
    is_flag=True,
    default=False,
    help="Only show errors (suppress warnings and info).",
)
def lint(
    chart_path: str,
    rules_dir: Optional[str],
    output_format: str,
    strict: bool,
    quiet: bool,
) -> None:
    """Lint a rendered Helm chart against production readiness rules."""
    engine = LintEngine(rules_dir=rules_dir)
    report = engine.lint(chart_path)

    if quiet:
        report.findings = [f for f in report.findings if f.severity == Severity.ERROR]

    formatter = FORMATTERS[output_format]()
    output = formatter.format(report)
    click.echo(output)

    if strict:
        if not report.passed_strict():
            sys.exit(1)
    else:
        if not report.passed:
            sys.exit(1)


@main.command("list-rules")
def list_rules() -> None:
    """Show all available built-in rules."""
    click.echo(f"{'ID':<22} {'SEVERITY':<10} {'NAME'}")
    click.echo("-" * 60)
    for rule_id, rule_cls in BUILTIN_RULES.items():
        sev = rule_cls.default_severity.value.upper()
        click.echo(f"{rule_id:<22} {sev:<10} {rule_cls.name}")


if __name__ == "__main__":
    main()
