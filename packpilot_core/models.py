"""Typed, immutable domain models shared across PackPilot layers."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class TechnologyCapability:
    """Eight-level capability declaration bound to real verification evidence."""

    technology: str
    ecosystems: tuple[str, ...]
    packagers: tuple[str, ...]
    architectures: tuple[str, ...]
    level_1_detected: bool = False
    level_2_analyzed: bool = False
    level_3_toolchain_ready: bool = False
    level_4_tests_verified: bool = False
    level_5_build_verified: bool = False
    level_6_package_verified: bool = False
    level_7_install_launch_verified: bool = False
    level_8_release_update_verified: bool = False
    supports_portable_exe: bool = False
    supports_setup_exe: bool = False
    runtime_dependencies: tuple[str, ...] = ()
    evidence_notes: tuple[str, ...] = ()

    @property
    def verified_level(self) -> int:
        flags = (
            self.level_1_detected,
            self.level_2_analyzed,
            self.level_3_toolchain_ready,
            self.level_4_tests_verified,
            self.level_5_build_verified,
            self.level_6_package_verified,
            self.level_7_install_launch_verified,
            self.level_8_release_update_verified,
        )
        level = 0
        for flag in flags:
            if not flag:
                break
            level += 1
        return level

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data['verified_level'] = self.verified_level
        return data


@dataclass(frozen=True)
class ProjectNode:
    """One typed node in a project's static/runtime dependency graph."""

    node_id: str
    role: str
    name: str
    relative_path: str
    technology: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class DependencyEdge:
    """Directed relationship between two nodes in a ProjectGraph."""

    source_id: str
    target_id: str
    relation: str
    transitive: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ProjectGraph:
    """Typed multi-root project relationship model (read-only, no script execution)."""

    source_root: str
    nodes: tuple[ProjectNode, ...]
    edges: tuple[DependencyEdge, ...]
    delivery_units: tuple[str, ...]
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            'source_root': self.source_root,
            'nodes': [node.to_dict() for node in self.nodes],
            'edges': [edge.to_dict() for edge in self.edges],
            'delivery_units': list(self.delivery_units),
            'warnings': list(self.warnings),
        }


@dataclass(frozen=True)
class ToolchainProbe:
    """Observed status of a single SDK, compiler, or packaging tool."""

    tool: str
    installed: bool
    path: str | None
    version: str | None
    architectures: tuple[str, ...]
    health_checked: bool
    healthy: bool
    detail: str = ''

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class CacheEntry:
    """Integrity-checked smart build cache record."""

    key: str
    ecosystem: str
    artifact_sha256: str
    size_bytes: int
    created_at: str
    last_used_at: str
    architecture: str
    profile: str
    verified: bool
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class SecurityFinding:
    """Single security finding (secret, unsafe path, CVE status, ACL issue)."""

    category: str
    severity: str
    path: str
    message: str
    blocking: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class SecurityReport:
    """Aggregated security & provenance audit result."""

    findings: tuple[SecurityFinding, ...]
    offline_mode: bool
    cve_scan_completed: bool
    sbom_format: str | None = None
    licenses: tuple[str, ...] = ()

    @property
    def blocked(self) -> bool:
        return any(f.blocking for f in self.findings)

    def to_dict(self) -> dict[str, Any]:
        return {
            'findings': [f.to_dict() for f in self.findings],
            'blocked': self.blocked,
            'offline_mode': self.offline_mode,
            'cve_scan_completed': self.cve_scan_completed,
            'sbom_format': self.sbom_format,
            'licenses': list(self.licenses),
        }


@dataclass(frozen=True)
class ExecutionStageState:
    """State of one stage in PackPilot's shared 8-stage execution engine."""

    route: str
    title: str
    status: str  # pending | running | paused | completed | skipped | failed | cancelled
    detail: str = ''
    duration_seconds: float | None = None
    evidence_sha256: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
