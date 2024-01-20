"""Parse rendered Helm chart YAML into typed resource objects."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml


@dataclass
class Resource:
    """A single Kubernetes resource parsed from YAML."""

    api_version: str
    kind: str
    name: str
    namespace: Optional[str]
    metadata: Dict[str, Any]
    spec: Dict[str, Any]
    raw: Dict[str, Any]

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> Resource:
        metadata = data.get("metadata", {})
        return cls(
            api_version=data.get("apiVersion", ""),
            kind=data.get("kind", ""),
            name=metadata.get("name", "<unnamed>"),
            namespace=metadata.get("namespace"),
            metadata=metadata,
            spec=data.get("spec", {}),
            raw=data,
        )

    @property
    def qualified_name(self) -> str:
        ns = self.namespace or "default"
        return f"{ns}/{self.kind}/{self.name}"

    def get_pod_spec(self) -> Optional[Dict[str, Any]]:
        """Extract the pod spec from workload resources."""
        if self.kind in ("Deployment", "StatefulSet", "DaemonSet", "Job"):
            return self.spec.get("template", {}).get("spec", {})
        if self.kind == "CronJob":
            return (
                self.spec.get("jobTemplate", {})
                .get("spec", {})
                .get("template", {})
                .get("spec", {})
            )
        if self.kind == "Pod":
            return self.spec
        return None

    def get_containers(self) -> List[Dict[str, Any]]:
        """Return all containers (init + regular) from the pod spec."""
        pod_spec = self.get_pod_spec()
        if pod_spec is None:
            return []
        containers = list(pod_spec.get("containers", []))
        containers.extend(pod_spec.get("initContainers", []))
        return containers


def parse_yaml_string(content: str) -> List[Resource]:
    """Parse a multi-document YAML string into Resource objects."""
    resources: List[Resource] = []
    for doc in yaml.safe_load_all(content):
        if doc is None:
            continue
        if not isinstance(doc, dict):
            continue
        if "kind" not in doc:
            continue
        resources.append(Resource.from_dict(doc))
    return resources


def load_chart(path: str) -> List[Resource]:
    """Load resources from a file or directory of rendered YAML."""
    p = Path(path)
    if p.is_file():
        return parse_yaml_string(p.read_text())

    if p.is_dir():
        resources: List[Resource] = []
        for root, _dirs, files in os.walk(p):
            for fname in sorted(files):
                if fname.endswith((".yaml", ".yml")):
                    fpath = Path(root) / fname
                    resources.extend(parse_yaml_string(fpath.read_text()))
        return resources

    raise FileNotFoundError(f"Chart path not found: {path}")
