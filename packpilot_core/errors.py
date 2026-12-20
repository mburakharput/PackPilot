"""Shared typed exception hierarchy for PackPilot core, adapters, and services."""
from __future__ import annotations


class PackPilotError(ValueError):
    """Base domain error for PackPilot; subclasses ValueError for compatibility."""

    def __init__(self, message: str, *, code: str = 'packpilot_error', stage: str | None = None,
                 recoverable: bool = False):
        super().__init__(message)
        self.code = code
        self.stage = stage
        self.recoverable = recoverable


class ValidationError(PackPilotError):
    """Invalid input, schema, manifest, or contract."""


class SecurityError(PackPilotError):
    """Trust boundary, signature, secret-leak, path-safety, or ACL violation."""


class AdapterError(PackPilotError):
    """Technology detection, build recipe, or output verification failure."""


class ToolchainError(PackPilotError):
    """Missing, incompatible, or unhealthy SDK / compiler toolchain."""


class CacheError(PackPilotError):
    """Build cache quota, lock, or integrity failure."""


class RecoveryError(PackPilotError):
    """Interrupted-job lease, state-machine, or reconciliation error."""


class ReleaseError(PackPilotError):
    """GitHub draft/release reconciliation or publication-gate failure."""


class IsolationError(PackPilotError):
    """Isolated build environment (Windows Sandbox / VM) policy error."""
