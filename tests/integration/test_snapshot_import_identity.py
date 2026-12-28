"""Package-aware signed snapshots and the first backwards-compatible core move."""
import hashlib
import importlib
import io
import json
from pathlib import Path
import sys
import zipfile

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from signed_code_overlay import (PACKAGE_SCHEMA, SCHEMA, _CodeFinder, _valid_modules,
    _inventory, create_code_archive, verify_code_overlay, install_code_overlay,
    package_python_files)


@pytest.fixture
def snapshot(tmp_path):
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'main.py').write_text('from packpilot_core import VALUE\n')
    package = source / 'packpilot_core'
    package.mkdir()
    (package / '__init__.py').write_text('from .logic import VALUE\n')
    (package / 'logic.py').write_text('VALUE = 42\n')
    key = Ed25519PrivateKey.generate()
    private = tmp_path / 'private.pem'
    private.write_bytes(key.private_bytes(serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    public = key.public_key()
    (tmp_path / 'trusted.pub').write_bytes(public.public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    policy = tmp_path / 'policy.json'
    policy.write_text(json.dumps(dict(schema=1, app='PackPilot', repository='owner/repo',
        public_key='trusted.pub', key_sha256=hashlib.sha256(public.public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)).hexdigest())))
    target = tmp_path / 'code-updates' / 'active'
    def build(schema=PACKAGE_SCHEMA, runtime_base='1.3.25'):
        return create_code_archive(source, target, policy, private, runtime_base=runtime_base,
                                   version='1.3.26', schema=schema)
    return source, target, policy, build


def test_flat_imports_retain_object_identity():
    import core_workflow_evidence as legacy
    from packpilot_core import workflow_evidence as current
    assert legacy.TestState is current.TestState
    assert legacy.matching_release_receipt is current.matching_release_receipt
    assert legacy.ROUTES is current.ROUTES


def test_package_snapshot_roundtrip_and_relative_import(snapshot):
    source, target, policy, build = snapshot
    doc = build()
    verified, sources = verify_code_overlay(target.parent.parent, policy, min_version='1.3.25')
    assert verified == doc
    assert set(sources) == {'main', 'packpilot_core', 'packpilot_core.logic'}
    # Isolate the package names: the current runtime already imports the core.
    names = [n for n in sys.modules if n == 'main' or n.startswith('packpilot_core')]
    saved = {n: sys.modules.pop(n) for n in names}
    try:
        assert install_code_overlay(target.parent.parent, policy, min_version='1.3.25') == '1.3.26'
        package = importlib.import_module('packpilot_core')
        assert package.VALUE == 42
        assert Path(package.__file__) == target.parent.parent / 'packpilot_core' / '__init__.py'
        assert importlib.import_module('packpilot_core.logic').VALUE == 42
        # The current source/frozen package contains workflow_evidence, but the
        # signed snapshot doesn't. Do not silently fall back to that old code.
        with pytest.raises(ModuleNotFoundError):
            importlib.import_module('packpilot_core.workflow_evidence')
    finally:
        sys.meta_path[:] = [f for f in sys.meta_path if not isinstance(f, _CodeFinder)]
        for n in list(sys.modules):
            if n == 'main' or n.startswith('packpilot_core'):
                del sys.modules[n]
        sys.modules.update(saved)


def test_new_layout_cannot_emit_legacy_snapshot(snapshot):
    _, target, _, build = snapshot
    with pytest.raises(ValueError, match='şema 2'):
        build(SCHEMA)
    assert not target.exists()


def test_loaded_package_denies_late_overlay(snapshot):
    _, target, policy, build = snapshot
    import packpilot_core
    build()
    with pytest.raises(ValueError, match='çok geç'):
        install_code_overlay(target.parent.parent, policy, min_version='1.3.25')


@pytest.mark.parametrize('name', ['../main.py', 'packpilot_core/../evil.py',
    'packpilot_core\\evil.py', 'packpilot_core/CON.py', 'SIGNED_CODE_OVERLAY.py',
    'packpilot_core.py', 'other_namespace/__init__.py', 'packpilot_core/noinit/leaf.py',
    'packpilot_core/LOGIC.py', 'packpilot_core/logic/__init__.py'])
def test_manifest_rejects_path_and_module_aliases(name):
    files = {p: 'a'*64 for p in ('main.py', 'packpilot_core/__init__.py', 'packpilot_core/logic.py', name)}
    with pytest.raises(ValueError):
        _valid_modules(files, PACKAGE_SCHEMA)


def test_legacy_manifest_cannot_contain_package_paths():
    with pytest.raises(ValueError):
        _valid_modules({'main.py': 'a'*64, 'packpilot_core/__init__.py': 'b'*64}, SCHEMA)


def test_inventory_requires_exact_signed_entries():
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w') as archive:
        archive.writestr('main.py', 'pass')
        archive.writestr('packpilot_core/__init__.py', 'pass')
        archive.writestr('unsigned.py', 'pass')
    with pytest.raises(ValueError, match='listesiyle'):
        _inventory(stream.getvalue(), {n: hashlib.sha256(b'pass').hexdigest()
            for n in ('main.py', 'packpilot_core/__init__.py')})


def test_package_scan_rejects_link(snapshot):
    source, _, _, _ = snapshot
    (source / 'packpilot_core' / 'link.py').symlink_to(source / 'main.py')
    with pytest.raises(ValueError):
        package_python_files(source)


def test_package_scan_rejects_missing_init(snapshot):
    source, _, _, _ = snapshot
    (source / 'packpilot_core' / 'sub').mkdir()
    (source / 'packpilot_core' / 'sub' / 'leaf.py').write_text('pass')
    with pytest.raises(ValueError, match='__init__'):
        package_python_files(source)


def test_package_scan_ignores_bytecode(snapshot):
    source, _, _, _ = snapshot
    cache = source / 'packpilot_core' / '__pycache__'
    cache.mkdir()
    (cache / 'logic.pyc').write_bytes(b'not source')
    assert {p.name for p in package_python_files(source)} == {'__init__.py', 'logic.py'}


def test_real_source_package_contains_moved_core(tmp_path):
    from packpilot_package import package, verify_archive, archive_name
    root = Path(__file__).resolve().parents[2]
    version = (root / 'metadata' / 'VERSION.txt').read_text().strip()
    package(root, tmp_path, version)
    path = tmp_path / archive_name(version)
    verify_archive(path, version)
    with zipfile.ZipFile(path) as archive:
        assert {'packpilot_core/core_workflow_evidence.py', 'packpilot_core/__init__.py',
                'packpilot_core/workflow_evidence.py'}.issubset(archive.namelist())
        assert not any(n.startswith('packpilot_core/__pycache__/') for n in archive.namelist())


def test_schema_two_requires_a_new_setup_version(snapshot):
    _, target, _, build = snapshot
    with pytest.raises(ValueError, match='yeni Setup'):
        build(runtime_base='1.3.24')
    assert not target.exists()


def test_package_root_cannot_be_shadowed_by_flat_module(snapshot):
    source, _, _, _ = snapshot
    (source / 'PackPilot_Core.py').write_text('pass')
    with pytest.raises(ValueError, match='çakışıyor'):
        package_python_files(source)


def test_signed_child_does_not_execute_stale_disk_script(tmp_path, monkeypatch):
    from frozen_cli import dispatch_child
    script = tmp_path / 'worker.py'
    script.write_text('raise SystemExit(99)')
    finder = _CodeFinder({'worker': b'import sys\nassert sys.argv[1] == "arg"\nraise SystemExit(7)'}, tmp_path)
    monkeypatch.setattr(sys, 'meta_path', [finder, *sys.meta_path])
    argv, main = sys.argv, sys.modules['__main__']
    assert dispatch_child(['worker.py', 'arg'], tmp_path) == 7
    assert sys.argv is argv and sys.modules['__main__'] is main
    (tmp_path / 'missing.py').write_text('raise SystemExit(0)')
    with pytest.raises(ValueError, match='imzalı kod'):
        dispatch_child(['missing.py'], tmp_path)


def test_baseline_child_still_runs_without_overlay(tmp_path):
    from frozen_cli import dispatch_child
    (tmp_path / 'worker.py').write_text('raise SystemExit(9)')
    assert dispatch_child(['worker.py'], tmp_path) == 9


def test_static_inventory_follows_owned_package_relative_imports(snapshot):
    from tools.audit_module_dependencies import inspect_modules
    source, _, _, _ = snapshot
    report = inspect_modules(source)
    assert report['modules']['main']['local_imports'] == ['packpilot_core']
    assert report['modules']['packpilot_core']['local_imports'] == ['packpilot_core.logic']
    assert report['modules']['packpilot_core.logic']['imported_by'] == ['packpilot_core']
    assert not report['deletion_authorized']


def test_generic_output_uses_full_verifier(snapshot, tmp_path):
    from signed_code_overlay import verify_code_directory
    import shutil
    _, target, policy, build = snapshot
    expected = build()
    output = tmp_path / 'offline-output'
    shutil.copytree(target, output)
    assert verify_code_directory(output, policy, min_version='1.3.25')[0] == expected
    (output / 'manifest.sig').write_bytes(b'0'*64)
    with pytest.raises(ValueError, match='Ed25519'):
        verify_code_directory(output, policy, min_version='1.3.25')


def test_entire_real_source_snapshot_verifies_with_disposable_key(snapshot):
    from signed_code_overlay import verify_code_directory
    _, target, policy, _ = snapshot
    root = Path(__file__).resolve().parents[2]
    doc = create_code_archive(root, target, policy, policy.parent / 'private.pem',
                              runtime_base='1.3.25', version='1.3.26', schema=PACKAGE_SCHEMA)
    checked, sources = verify_code_directory(target, policy, min_version='1.3.25')
    assert checked == doc
    assert 'packpilot_core.workflow_evidence' in sources
    assert 'packpilot_core.core_workflow_evidence' in sources
    assert 'signed_code_overlay' not in sources and 'frozen_bootstrap' not in sources
    assert len(sources) > 400
    assert 'src.release.version_suggestion_cli' in sources
    from signed_code_overlay import EXCLUDED
    assert not any(path.split('/')[-1].casefold() in EXCLUDED for path in doc['files'])
    finder = _CodeFinder(sources, root, packages={'src', 'src.release'})
    spec = finder.find_spec('version_suggestion_cli')
    assert Path(spec.origin) == root / 'src/release/version_suggestion_cli.py'
    assert spec.loader.source == sources['src.release.version_suggestion_cli']


def test_nested_bootstrap_cannot_be_replaced():
    files = {name: 'a' * 64 for name in (
        'main.py', 'src/__init__.py', 'src/signing/__init__.py',
        'src/signing/SIGNED_CODE_OVERLAY.py')}
    with pytest.raises(ValueError):
        _valid_modules(files, PACKAGE_SCHEMA)
