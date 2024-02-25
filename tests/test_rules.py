"""Tests for each built-in lint rule."""

from __future__ import annotations

import pytest

from helm_linter.parser import Resource, parse_yaml_string
from helm_linter.rules import (
    AntiAffinityRule,
    HPAExistsRule,
    NamespaceDefinedRule,
    NoLatestTagRule,
    PDBExistsRule,
    ProbesDefinedRule,
    ResourceLimitsRule,
    SecurityContextRule,
    Severity,
)


def _deployment(containers: list, pod_spec_extra: dict | None = None, **meta_kw) -> list[Resource]:
    pod_spec: dict = {"containers": containers}
    if pod_spec_extra:
        pod_spec.update(pod_spec_extra)
    raw = {
        "apiVersion": "apps/v1",
        "kind": "Deployment",
        "metadata": {"name": "test-deploy", "namespace": "prod", **meta_kw},
        "spec": {
            "template": {
                "metadata": {"labels": {"app": "test"}},
                "spec": pod_spec,
            }
        },
    }
    return [Resource.from_dict(raw)]


# ---------- ProbesDefinedRule ----------


class TestProbesDefinedRule:
    def test_pass(self):
        resources = _deployment([{
            "name": "web",
            "image": "app:v1",
            "livenessProbe": {"httpGet": {"path": "/", "port": 80}},
            "readinessProbe": {"httpGet": {"path": "/", "port": 80}},
        }])
        findings = ProbesDefinedRule().check(resources)
        assert len(findings) == 0

    def test_fail_missing_both(self):
        resources = _deployment([{"name": "web", "image": "app:v1"}])
        findings = ProbesDefinedRule().check(resources)
        assert len(findings) == 2
        assert all(f.severity == Severity.ERROR for f in findings)

    def test_fail_missing_liveness(self):
        resources = _deployment([{
            "name": "web",
            "image": "app:v1",
            "readinessProbe": {"httpGet": {"path": "/", "port": 80}},
        }])
        findings = ProbesDefinedRule().check(resources)
        assert len(findings) == 1
        assert "livenessProbe" in findings[0].message


# ---------- ResourceLimitsRule ----------


class TestResourceLimitsRule:
    def test_pass(self):
        resources = _deployment([{
            "name": "web",
            "image": "app:v1",
            "resources": {
                "requests": {"cpu": "100m", "memory": "128Mi"},
                "limits": {"cpu": "500m", "memory": "256Mi"},
            },
        }])
        findings = ResourceLimitsRule().check(resources)
        assert len(findings) == 0

    def test_fail_no_resources(self):
        resources = _deployment([{"name": "web", "image": "app:v1"}])
        findings = ResourceLimitsRule().check(resources)
        # Missing: requests.cpu, requests.memory, limits.cpu, limits.memory
        assert len(findings) == 4

    def test_fail_partial(self):
        resources = _deployment([{
            "name": "web",
            "image": "app:v1",
            "resources": {"requests": {"cpu": "100m"}},
        }])
        findings = ResourceLimitsRule().check(resources)
        # Missing: requests.memory, limits.cpu, limits.memory
        assert len(findings) == 3


# ---------- SecurityContextRule ----------


class TestSecurityContextRule:
    def test_pass(self):
        resources = _deployment(
            [{"name": "web", "image": "app:v1", "securityContext": {"runAsUser": 1000}}],
            pod_spec_extra={"securityContext": {"runAsNonRoot": True}},
        )
        findings = SecurityContextRule().check(resources)
        assert len(findings) == 0

    def test_fail_both_missing(self):
        resources = _deployment([{"name": "web", "image": "app:v1"}])
        findings = SecurityContextRule().check(resources)
        assert len(findings) == 2  # pod-level + container-level


# ---------- NoLatestTagRule ----------


class TestNoLatestTagRule:
    def test_pass(self):
        resources = _deployment([{"name": "web", "image": "app:v1.2.3"}])
        findings = NoLatestTagRule().check(resources)
        assert len(findings) == 0

    def test_fail_latest(self):
        resources = _deployment([{"name": "web", "image": "app:latest"}])
        findings = NoLatestTagRule().check(resources)
        assert len(findings) == 1

    def test_fail_no_tag(self):
        resources = _deployment([{"name": "web", "image": "app"}])
        findings = NoLatestTagRule().check(resources)
        assert len(findings) == 1


# ---------- HPAExistsRule ----------


class TestHPAExistsRule:
    def test_pass(self):
        resources = _deployment([{"name": "web", "image": "app:v1"}])
        hpa = Resource.from_dict({
            "apiVersion": "autoscaling/v2",
            "kind": "HorizontalPodAutoscaler",
            "metadata": {"name": "test-hpa", "namespace": "prod"},
            "spec": {"scaleTargetRef": {"name": "test-deploy"}},
        })
        resources.append(hpa)
        findings = HPAExistsRule().check(resources)
        assert len(findings) == 0

    def test_fail(self):
        resources = _deployment([{"name": "web", "image": "app:v1"}])
        findings = HPAExistsRule().check(resources)
        assert len(findings) == 1


# ---------- PDBExistsRule ----------


class TestPDBExistsRule:
    def test_pass(self):
        resources = _deployment([{"name": "web", "image": "app:v1"}])
        pdb = Resource.from_dict({
            "apiVersion": "policy/v1",
            "kind": "PodDisruptionBudget",
            "metadata": {"name": "test-pdb", "namespace": "prod"},
            "spec": {"selector": {"matchLabels": {"app": "test"}}},
        })
        resources.append(pdb)
        findings = PDBExistsRule().check(resources)
        assert len(findings) == 0

    def test_fail(self):
        resources = _deployment([{"name": "web", "image": "app:v1"}])
        findings = PDBExistsRule().check(resources)
        assert len(findings) == 1


# ---------- AntiAffinityRule ----------


class TestAntiAffinityRule:
    def test_pass(self):
        resources = _deployment(
            [{"name": "web", "image": "app:v1"}],
            pod_spec_extra={"affinity": {"podAntiAffinity": {"preferredDuringSchedulingIgnoredDuringExecution": []}}},
        )
        findings = AntiAffinityRule().check(resources)
        assert len(findings) == 0

    def test_fail(self):
        resources = _deployment([{"name": "web", "image": "app:v1"}])
        findings = AntiAffinityRule().check(resources)
        assert len(findings) == 1


# ---------- NamespaceDefinedRule ----------


class TestNamespaceDefinedRule:
    def test_pass(self):
        resources = _deployment([{"name": "web", "image": "app:v1"}])
        # The helper sets namespace="prod"
        findings = NamespaceDefinedRule().check(resources)
        assert len(findings) == 0

    def test_fail_default(self):
        raw = {
            "apiVersion": "apps/v1",
            "kind": "Deployment",
            "metadata": {"name": "test", "namespace": "default"},
            "spec": {},
        }
        findings = NamespaceDefinedRule().check([Resource.from_dict(raw)])
        assert len(findings) == 1

    def test_fail_missing(self):
        raw = {
            "apiVersion": "apps/v1",
            "kind": "Deployment",
            "metadata": {"name": "test"},
            "spec": {},
        }
        findings = NamespaceDefinedRule().check([Resource.from_dict(raw)])
        assert len(findings) == 1
