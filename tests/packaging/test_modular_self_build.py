"""Regression coverage for modular PackPilot self-build discovery."""
from pathlib import Path

import pytest

from packpilot_core.adapters.self_source import (
    has_packpilot_audit_runner,
    has_packpilot_payload_builder,
    is_packpilot_runtime_source,
    python_source_paths,
)

ROOT = Path(__file__).resolve().parents[2]


def test_current_source_uses_self_runtime_builder_and_audit_runner():
    assert is_packpilot_runtime_source(ROOT)
    assert has_packpilot_payload_builder(ROOT)
    assert has_packpilot_audit_runner(ROOT)
    paths = python_source_paths(ROOT)
    assert ROOT / 'src' / 'packaging' in paths
    assert ROOT / 'src' / 'signing' in paths
    assert ROOT / 'src' / 'ui' in paths
    assert ROOT / 'packpilot_core' / 'modules' in paths


def test_unrelated_python_is_not_a_packpilot_runtime(tmp_path):
    for path in ('main.py', 'src/packaging/generic_exe.py', 'src/ui/visual_identity.py'):
        marker = tmp_path / path
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.touch()
    assert not is_packpilot_runtime_source(tmp_path)
    assert not has_packpilot_payload_builder(tmp_path)
    assert not has_packpilot_audit_runner(tmp_path)


def test_legacy_runtime_markers_remain_supported(tmp_path):
    for path in ('main.py', 'generic_exe.py', 'visual_identity.py', 'frozen_cli.py',
                 'packpilot_package.py', 'tools/run_audit_tests.py',
                 'tools/build_packpilot_payload.py'):
        marker = tmp_path / path
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.touch()
    assert is_packpilot_runtime_source(tmp_path)
    assert has_packpilot_payload_builder(tmp_path)
    assert has_packpilot_audit_runner(tmp_path)

