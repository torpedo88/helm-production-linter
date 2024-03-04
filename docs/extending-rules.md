# Extending Rules

This guide walks through adding custom production readiness rules.

## How Rules Work

Every rule is a Python class that inherits from `Rule` and implements `check()`. The method receives all parsed resources from the chart and returns a list of `LintFinding` objects.

Rules are registered in the `BUILTIN_RULES` dict by their `id` class variable, and configured via YAML.

## Writing a Custom Rule

### Step 1: Create the Python class

```python
# my_rules/replicas_rule.py
from helm_linter.rules import Rule, LintFinding, Severity
from helm_linter.parser import Resource

class MinReplicasRule(Rule):
    id = "min-replicas"
    name = "Minimum Replicas"
    description = "Deployments must have at least 2 replicas"
    default_severity = Severity.ERROR
    resource_types = ["Deployment"]

    def check(self, resources: list[Resource]) -> list[LintFinding]:
        findings = []
        for r in resources:
            if not self._applicable(r):
                continue
            replicas = r.spec.get("replicas", 1)
            if replicas < 2:
                findings.append(
                    self._finding(r, f"Deployment '{r.name}' has {replicas} replica(s), minimum is 2")
                )
        return findings
```

### Step 2: Register it

Add to the `BUILTIN_RULES` dict in `helm_linter/rules.py`:

```python
BUILTIN_RULES["min-replicas"] = MinReplicasRule
```

Or, for rules that live outside the core package, add an entry to a custom rules YAML:

```yaml
# my-rules/custom.yaml
rules:
  - id: min-replicas
    name: "Minimum Replicas"
    severity: error
    resource_types: ["Deployment"]
    check: min_replicas
```

Then pass `--rules-dir my-rules/` to the CLI.

### Step 3: Write tests

```python
def test_min_replicas_pass():
    resources = [Resource.from_dict({
        "apiVersion": "apps/v1",
        "kind": "Deployment",
        "metadata": {"name": "web", "namespace": "prod"},
        "spec": {"replicas": 3, "template": {"spec": {"containers": []}}},
    })]
    assert len(MinReplicasRule().check(resources)) == 0

def test_min_replicas_fail():
    resources = [Resource.from_dict({
        "apiVersion": "apps/v1",
        "kind": "Deployment",
        "metadata": {"name": "web", "namespace": "prod"},
        "spec": {"replicas": 1, "template": {"spec": {"containers": []}}},
    })]
    assert len(MinReplicasRule().check(resources)) == 1
```

## Rule Design Guidelines

1. **Receive all resources.** Your `check()` gets the full list, enabling cross-resource validation (e.g., "every Deployment needs an HPA").

2. **Use `self._applicable(r)`** to filter by `resource_types`. Skip resources your rule does not apply to.

3. **Use `self._finding(r, message)`** to build findings with consistent structure.

4. **Be specific in messages.** Include the container name, resource name, and what is missing. Vague messages waste the operator's time.

5. **Choose severity carefully:**
   - `error`: Will cause production incidents if not addressed.
   - `warning`: Best practice that improves reliability.
   - `info`: Nice to have, may not apply to all workloads.
