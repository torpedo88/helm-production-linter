"""Rule framework for production readiness checks."""

from __future__ import annotations

import importlib
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, ClassVar, Dict, List, Optional, Type

import yaml

from helm_linter.parser import Resource


class Severity(Enum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


@dataclass
class LintFinding:
    """A single finding from a rule check."""

    rule_id: str
    rule_name: str
    severity: Severity
    resource: str
    message: str


class Rule(ABC):
    """Base class for all lint rules."""

    id: ClassVar[str]
    name: ClassVar[str]
    description: ClassVar[str] = ""
    default_severity: ClassVar[Severity] = Severity.ERROR
    resource_types: ClassVar[List[str]] = []

    def __init__(self, severity: Optional[Severity] = None) -> None:
        self.severity = severity or self.default_severity

    @abstractmethod
    def check(self, resources: List[Resource]) -> List[LintFinding]:
        ...

    def _applicable(self, resource: Resource) -> bool:
        if not self.resource_types:
            return True
        return resource.kind in self.resource_types

    def _finding(self, resource: Resource, message: str) -> LintFinding:
        return LintFinding(
            rule_id=self.id,
            rule_name=self.name,
            severity=self.severity,
            resource=resource.qualified_name,
            message=message,
        )


# ---------------------------------------------------------------------------
# Built-in rules
# ---------------------------------------------------------------------------

_WORKLOAD_KINDS = ["Deployment", "StatefulSet", "DaemonSet"]


class ProbesDefinedRule(Rule):
    id = "probes-defined"
    name = "Liveness and Readiness Probes"
    description = "All containers must define liveness and readiness probes"
    default_severity = Severity.ERROR
    resource_types = _WORKLOAD_KINDS

    def check(self, resources: List[Resource]) -> List[LintFinding]:
        findings: List[LintFinding] = []
        for r in resources:
            if not self._applicable(r):
                continue
            for c in r.get_containers():
                name = c.get("name", "<unnamed>")
                if "livenessProbe" not in c:
                    findings.append(
                        self._finding(r, f"Container '{name}' missing livenessProbe")
                    )
                if "readinessProbe" not in c:
                    findings.append(
                        self._finding(r, f"Container '{name}' missing readinessProbe")
                    )
        return findings


class ResourceLimitsRule(Rule):
    id = "resource-limits"
    name = "Resource Requests and Limits"
    description = "All containers must define CPU and memory requests and limits"
    default_severity = Severity.ERROR
    resource_types = _WORKLOAD_KINDS

    def check(self, resources: List[Resource]) -> List[LintFinding]:
        findings: List[LintFinding] = []
        for r in resources:
            if not self._applicable(r):
                continue
            for c in r.get_containers():
                name = c.get("name", "<unnamed>")
                res = c.get("resources", {})
                requests = res.get("requests", {})
                limits = res.get("limits", {})
                for section_name, section in [("requests", requests), ("limits", limits)]:
                    for key in ("cpu", "memory"):
                        if key not in section:
                            findings.append(
                                self._finding(
                                    r,
                                    f"Container '{name}' missing resources.{section_name}.{key}",
                                )
                            )
        return findings


class SecurityContextRule(Rule):
    id = "security-context"
    name = "Security Context"
    description = "Pods and containers should define securityContext"
    default_severity = Severity.WARNING
    resource_types = _WORKLOAD_KINDS

    def check(self, resources: List[Resource]) -> List[LintFinding]:
        findings: List[LintFinding] = []
        for r in resources:
            if not self._applicable(r):
                continue
            pod_spec = r.get_pod_spec()
            if pod_spec is None:
                continue
            if "securityContext" not in pod_spec:
                findings.append(self._finding(r, "Pod-level securityContext not defined"))
            for c in pod_spec.get("containers", []):
                name = c.get("name", "<unnamed>")
                if "securityContext" not in c:
                    findings.append(
                        self._finding(
                            r, f"Container '{name}' missing securityContext"
                        )
                    )
        return findings


class NoLatestTagRule(Rule):
    id = "no-latest-tag"
    name = "No Latest Image Tag"
    description = "Container images must not use the 'latest' tag or omit the tag"
    default_severity = Severity.ERROR
    resource_types = _WORKLOAD_KINDS

    def check(self, resources: List[Resource]) -> List[LintFinding]:
        findings: List[LintFinding] = []
        for r in resources:
            if not self._applicable(r):
                continue
            for c in r.get_containers():
                name = c.get("name", "<unnamed>")
                image: str = c.get("image", "")
                if ":" not in image or image.endswith(":latest"):
                    findings.append(
                        self._finding(
                            r,
                            f"Container '{name}' uses image '{image}' without a pinned tag",
                        )
                    )
        return findings


class HPAExistsRule(Rule):
    id = "hpa-exists"
    name = "HPA Defined"
    description = "Deployments should have a HorizontalPodAutoscaler"
    default_severity = Severity.WARNING
    resource_types = ["Deployment"]

    def check(self, resources: List[Resource]) -> List[LintFinding]:
        findings: List[LintFinding] = []
        hpa_targets: set[str] = set()
        for r in resources:
            if r.kind == "HorizontalPodAutoscaler":
                ref = r.spec.get("scaleTargetRef", {})
                hpa_targets.add(ref.get("name", ""))
        for r in resources:
            if r.kind == "Deployment" and r.name not in hpa_targets:
                findings.append(
                    self._finding(r, f"Deployment '{r.name}' has no HorizontalPodAutoscaler")
                )
        return findings


class PDBExistsRule(Rule):
    id = "pdb-exists"
    name = "PDB Defined"
    description = "Deployments and StatefulSets should have a PodDisruptionBudget"
    default_severity = Severity.WARNING
    resource_types = ["Deployment", "StatefulSet"]

    def check(self, resources: List[Resource]) -> List[LintFinding]:
        findings: List[LintFinding] = []
        pdb_selectors: List[Dict[str, str]] = []
        for r in resources:
            if r.kind == "PodDisruptionBudget":
                sel = r.spec.get("selector", {}).get("matchLabels", {})
                pdb_selectors.append(sel)

        for r in resources:
            if not self._applicable(r):
                continue
            pod_labels = r.spec.get("template", {}).get("metadata", {}).get("labels", {})
            covered = any(
                all(pod_labels.get(k) == v for k, v in sel.items())
                for sel in pdb_selectors
                if sel
            )
            if not covered:
                findings.append(
                    self._finding(r, f"{r.kind} '{r.name}' has no matching PodDisruptionBudget")
                )
        return findings


class AntiAffinityRule(Rule):
    id = "anti-affinity"
    name = "Pod Anti-Affinity"
    description = "Workloads should configure podAntiAffinity for high availability"
    default_severity = Severity.INFO
    resource_types = _WORKLOAD_KINDS

    def check(self, resources: List[Resource]) -> List[LintFinding]:
        findings: List[LintFinding] = []
        for r in resources:
            if not self._applicable(r):
                continue
            pod_spec = r.get_pod_spec()
            if pod_spec is None:
                continue
            affinity = pod_spec.get("affinity", {})
            if "podAntiAffinity" not in affinity:
                findings.append(
                    self._finding(r, f"{r.kind} '{r.name}' has no podAntiAffinity configured")
                )
        return findings


class NamespaceDefinedRule(Rule):
    id = "namespace-defined"
    name = "Namespace Defined"
    description = "Resources should not target the default namespace"
    default_severity = Severity.WARNING
    resource_types = []

    def check(self, resources: List[Resource]) -> List[LintFinding]:
        findings: List[LintFinding] = []
        for r in resources:
            if r.namespace is None or r.namespace == "default":
                findings.append(
                    self._finding(
                        r,
                        f"Resource '{r.name}' has no namespace or uses 'default'",
                    )
                )
        return findings


# ---------------------------------------------------------------------------
# Rule registry
# ---------------------------------------------------------------------------

BUILTIN_RULES: Dict[str, Type[Rule]] = {
    cls.id: cls
    for cls in [
        ProbesDefinedRule,
        ResourceLimitsRule,
        SecurityContextRule,
        NoLatestTagRule,
        HPAExistsRule,
        PDBExistsRule,
        AntiAffinityRule,
        NamespaceDefinedRule,
    ]
}


@dataclass
class RuleConfig:
    """Configuration for a single rule loaded from YAML."""

    id: str
    name: str
    description: str
    severity: Severity
    resource_types: List[str]
    check: str

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> RuleConfig:
        return cls(
            id=data["id"],
            name=data.get("name", data["id"]),
            description=data.get("description", ""),
            severity=Severity(data.get("severity", "error")),
            resource_types=data.get("resource_types", []),
            check=data["check"],
        )


def load_rules_from_yaml(path: str) -> List[Rule]:
    """Load rule configs from a YAML file and instantiate Rule objects."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Rules file not found: {path}")

    data = yaml.safe_load(p.read_text())
    rules_data = data.get("rules", [])
    rules: List[Rule] = []

    for rd in rules_data:
        cfg = RuleConfig.from_dict(rd)
        check_name = cfg.check.replace("-", "_")
        rule_cls = BUILTIN_RULES.get(cfg.id) or BUILTIN_RULES.get(check_name)
        if rule_cls is None:
            # Try matching by check field mapped to rule id
            for rid, rcls in BUILTIN_RULES.items():
                if rid.replace("-", "_") == check_name:
                    rule_cls = rcls
                    break
        if rule_cls is None:
            continue
        instance = rule_cls(severity=cfg.severity)
        rules.append(instance)

    return rules


def load_default_rules() -> List[Rule]:
    """Load rules from the bundled default-rules.yaml."""
    default_path = Path(__file__).parent.parent / "rules" / "default-rules.yaml"
    if default_path.exists():
        return load_rules_from_yaml(str(default_path))
    # Fallback: instantiate all builtin rules with default severity
    return [cls() for cls in BUILTIN_RULES.values()]
