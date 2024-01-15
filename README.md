# helm-production-linter

A CLI tool that validates Helm charts against production readiness standards before they reach your cluster.

## Why I Built This

Most Helm charts reach production without liveness probes, resource limits, security contexts, or pod disruption budgets. Teams discover these gaps during incidents -- not during code review. Existing linting tools (helm lint, kubeval, kube-score) check schema validity or best practices broadly, but none focus specifically on the "is this actually ready for production traffic?" question.

This tool encodes the hard-won lessons from operating Kubernetes in production into automated, extensible rules.

## Problem Statement

Kubernetes gives you enough rope to deploy a container with no health checks, no resource boundaries, no security hardening, running as root with the `latest` tag, into the default namespace, with no disruption budget and no anti-affinity. Every one of these is a production incident waiting to happen. This tool catches all of them before merge.

## Architecture

```
CLI (Click)
  |
  v
LintEngine
  |-- Parser: loads multi-document YAML into typed Resource objects
  |-- RuleLoader: loads built-in + custom rules from YAML definitions
  |-- Rules: each rule's check() method inspects resources and returns findings
  |
  v
LintReport --> Formatter (table / json / markdown / junit)
```

**Key design choices:**

- Rules are Python classes registered by name, but configured and toggled via YAML. This separates "what to check" (Python) from "how strictly to enforce it" (YAML).
- The parser works on rendered YAML, not raw Helm templates. Run `helm template` first, then lint the output. This avoids reimplementing the Helm template engine.
- Every rule receives the full list of resources, not just one. This allows cross-resource rules like "a Deployment must have a matching HPA."

## Usage

### Install

```bash
pip install -e .
```

### Lint a rendered chart

```bash
# Render your chart, then lint
helm template my-release ./my-chart > rendered.yaml
helm-lint lint --chart-path rendered.yaml

# Or lint a directory of rendered manifests
helm-lint lint --chart-path ./rendered/

# Strict mode: treat warnings as errors
helm-lint lint --chart-path rendered.yaml --strict

# JSON output for CI parsing
helm-lint lint --chart-path rendered.yaml --output-format json

# Quiet mode: only show failures
helm-lint lint --chart-path rendered.yaml --quiet
```

### List available rules

```bash
helm-lint list-rules
```

### Custom rules

```bash
helm-lint lint --chart-path rendered.yaml --rules-dir ./my-rules/
```

## Output Formats

| Format     | Flag                      | Use case              |
|------------|---------------------------|-----------------------|
| table      | `--output-format table`   | Local development     |
| json       | `--output-format json`    | CI parsing            |
| markdown   | `--output-format markdown`| PR comments           |
| junit      | `--output-format junit`   | CI test reporting     |

## Design Tradeoffs

1. **Rendered YAML, not raw templates.** We lint the output of `helm template`, not `.tpl` files. This means we see exactly what Kubernetes sees, but we lose the ability to warn about template logic. The tradeoff is worth it: template logic bugs are caught by `helm lint`; production readiness gaps are caught here.

2. **Rules as classes, config as YAML.** Rule logic lives in Python for full expressiveness. Rule metadata (severity, applicable resource types) lives in YAML for easy override without forking. You can disable a rule or change its severity without touching Python.

3. **Cross-resource rules require full resource list.** Rules like "HPA exists for Deployment" need to see all resources at once. This means rules are not embarrassingly parallel, but production charts are small enough that this does not matter.

4. **No auto-fix.** Generating correct Helm template patches from lint findings is fragile and context-dependent. The tool tells you what is wrong; you decide how to fix it.

## Extending

See [docs/extending-rules.md](docs/extending-rules.md) for a guide on writing custom rules.

## License

MIT
