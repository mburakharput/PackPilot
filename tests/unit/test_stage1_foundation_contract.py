"""Unit tests for Roadmap Phase 1 (Ortak sözleşme ve temel güvenilirlik)."""
from __future__ import annotations

from pathlib import Path
import pytest

from packpilot_core.adapters.contract import (
    ADAPTER_STAGES,
    AdapterExecutionRecord,
    AdapterTarget,
    DeliveryInventory,
)
from packpilot_core.adapters.registry import (
    ADAPTER_SPECS,
    COMMON_GATES,
    DELIVERY_PROFILE_DECLARATIONS,
    STATUS_BADGES,
    capability_declaration,
    list_capability_specs,
)
from packpilot_core.errors import AdapterError
from packpilot_core.modules.packaging_contract import capabilities
from packpilot_core.modules.path_safety import (
    normalize_relative_parts,
    validate_upload_relative_path,
)
from packpilot_core.modules.safe_cancel_policy import can_cancel
from packpilot_core.modules.verified_source_snapshot import source_content_identity
from src.packaging.frozen_cli import _child_relative, adapt_child_command


def test_single_capability_registry_covers_all_roadmap_families():
    expected = {
        'python', 'javascript', 'dotnet', 'rust', 'cpp', 'java', 'go', 'flutter',
        'browser-extension', 'web', 'mobile', 'apple', 'games', 'other',
    }
    specs = {spec.technology: spec for spec in list_capability_specs()}
    assert expected == set(specs.keys())
    for spec in specs.values():
        assert spec.support_status in STATUS_BADGES
        assert spec.packaging_policy in {
            'inno-setup', 'conditional-recipe', 'native-archive', 'platform-specific'
        }


def test_packaging_contract_capabilities_delegates_to_single_registry():
    for key in (*ADAPTER_SPECS.keys(), *DELIVERY_PROFILE_DECLARATIONS.keys(), 'unknown-tech'):
        via_contract = capabilities(key)
        via_registry = capability_declaration(key)
        assert via_contract == via_registry
        assert via_contract['common_gates'] == list(COMMON_GATES)
        assert via_contract['installation_requires_consent'] is True
        assert via_contract['release_eligible'] is False


def test_non_desktop_families_do_not_require_windows_setup():
    for tech in ('browser-extension', 'web', 'mobile', 'apple', 'games'):
        spec = ADAPTER_SPECS[tech]
        assert spec.supports_setup_exe is False
        assert spec.supports_portable_exe is False


def test_adapter_target_validates_identity_output_and_architecture():
    target = AdapterTarget(
        app_id='app-sample-1',
        name='Sample App',
        version='1.2.3',
        technology='python',
        output_kind='inno-setup',
        architecture='x64',
        entrypoint='SampleApp.exe',
        runtime_files=('python312.dll',),
    )
    assert target.support_status == 'green'
    assert target.support_badge == '🟢'
    assert target.to_dict()['output_kind'] == 'inno-setup'

    with pytest.raises(AdapterError):
        AdapterTarget(
            app_id='bad id with spaces',
            name='Sample App',
            version='1.2.3',
            technology='python',
            output_kind='inno-setup',
        )

    with pytest.raises(AdapterError):
        AdapterTarget(
            app_id='app-sample-1',
            name='Sample App',
            version='1.2.3',
            technology='python',
            output_kind='apk-aab',
        )

    with pytest.raises(AdapterError):
        AdapterTarget(
            app_id='app-sample-1',
            name='Sample App',
            version='1.2.3',
            technology='python',
            output_kind='inno-setup',
            architecture='arm64',
        )

    with pytest.raises(AdapterError):
        AdapterTarget(
            app_id='app-sample-1',
            name='Sample App',
            version='1.2.3',
            technology='python',
            output_kind='inno-setup',
            entrypoint='../escape.exe',
        )


def test_delivery_inventory_and_stage_order_enforcement(tmp_path: Path):
    payload = tmp_path / 'dist'
    payload.mkdir()
    (payload / 'SampleApp.exe').write_bytes(b'MZ-fake-exe')
    (payload / 'python312.dll').write_bytes(b'dll-bytes')

    target = AdapterTarget(
        app_id='app-sample-1',
        name='Sample App',
        version='1.0.0',
        technology='python',
        output_kind='inno-setup',
        architecture='x64',
        entrypoint='SampleApp.exe',
        runtime_files=('python312.dll',),
    )
    record = AdapterExecutionRecord(target=target)

    # Cannot jump ahead to build before detect/analyze/prepare/test pass
    with pytest.raises(AdapterError):
        record.record_stage('build', 'passed')

    for stage in ('detect', 'analyze', 'prepare', 'test', 'build'):
        record.record_stage(stage, 'passed')

    inventory = DeliveryInventory.from_directory(
        payload,
        entrypoint=target.entrypoint,
        runtime_files=target.runtime_files,
    )
    assert inventory.file_count == 2
    assert {item.role for item in inventory.items} == {'entrypoint', 'runtime'}
    record.attach_inventory(inventory)
    assert record.accepted is False  # inventory/package/verify/cleanup not yet passed

    record.record_stage('inventory', 'passed', evidence_sha256=inventory.root_sha256)
    record.record_stage('package', 'passed')
    record.record_stage('verify', 'passed')
    assert record.accepted is False  # cleanup still pending

    record.record_stage('cleanup', 'passed')
    assert record.accepted is True
    checklist = record.acceptance_checklist()
    assert len(checklist) == 8
    assert all(entry['passed'] for entry in checklist)


def test_delivery_inventory_rejects_missing_runtime_file(tmp_path: Path):
    payload = tmp_path / 'dist'
    payload.mkdir()
    (payload / 'SampleApp.exe').write_bytes(b'MZ-fake-exe')

    target = AdapterTarget(
        app_id='app-sample-2',
        name='Sample App',
        version='1.0.0',
        technology='python',
        output_kind='inno-setup',
        entrypoint='SampleApp.exe',
        runtime_files=('missing.dll',),
    )
    record = AdapterExecutionRecord(target=target)
    inventory = DeliveryInventory.from_directory(payload, entrypoint='SampleApp.exe')
    with pytest.raises(AdapterError, match='missing.dll'):
        record.attach_inventory(inventory)


def test_cleanup_allowed_after_failure():
    target = AdapterTarget(
        app_id='app-sample-3',
        name='Sample App',
        version='1.0.0',
        technology='dotnet',
        output_kind='inno-setup',
    )
    record = AdapterExecutionRecord(target=target)
    record.record_stage('detect', 'passed')
    record.record_stage('analyze', 'failed', detail='Çakışan hedef')
    record.record_stage('cleanup', 'passed', detail='Geçici klasör temizlendi')
    assert record.stages['cleanup'].status == 'passed'
    assert record.accepted is False


def test_source_snapshot_and_path_safety_checks(tmp_path: Path):
    src = tmp_path / 'project'
    src.mkdir()
    f = src / 'main.py'
    f.write_text('print("ok")\n', encoding='utf-8')
    digest_1 = source_content_identity(src)
    digest_2 = source_content_identity(src)
    assert digest_1 == digest_2
    f.write_text('print("changed")\n', encoding='utf-8')
    assert source_content_identity(src) != digest_1

    with pytest.raises(ValueError):
        normalize_relative_parts('../secret.txt')
    with pytest.raises(ValueError):
        validate_upload_relative_path('config/.env')
    with pytest.raises(ValueError):
        validate_upload_relative_path('keys/cert.pfx')


def test_safe_cancel_policy_and_frozen_cli_regressions(tmp_path: Path):
    root = Path(__file__).resolve().parents[2]
    safe_script = root / 'src' / 'packaging' / 'tool_check.py'
    assert can_cancel(['python.exe', str(safe_script)], root) is True
    assert can_cancel(['python.exe', str(root / 'main.py')], root) is False

    assert _child_relative('src/packaging/profile_build_cli.py') == 'src/packaging/profile_build_cli.py'
    assert _child_relative('src/packaging/../main.py') is None
    assert _child_relative('main.py') is None

    adapted = adapt_child_command(
        [str(root / 'PackPilot.exe'), str(root / 'src/packaging/tool_check.py'), '--json'],
        frozen=True,
        executable=str(root / 'PackPilot.exe'),
        root=root,
    )
    assert adapted == [
        str(root / 'PackPilot.exe'),
        '--pilotage-cli',
        'src/packaging/tool_check.py',
        '--json',
    ]
