import json
import pytest
from pathlib import Path
from runtime_payload_adapters import RuntimePayloadError, python_resources, verify_runtime_payload


def test_python_resource_directories(tmp_path):
    (tmp_path / 'assets').mkdir()
    (tmp_path / 'static').mkdir()
    (tmp_path / 'static' / 'index.html').write_text('ok')
    assert {name for _path, name in python_resources(tmp_path)} == {'assets', 'static'}


def test_python_link_is_rejected(tmp_path):
    outside = tmp_path.parent / (tmp_path.name + '_outside')
    outside.mkdir(exist_ok=True)
    (tmp_path / 'assets').symlink_to(outside, target_is_directory=True)
    with pytest.raises(RuntimePayloadError):
        python_resources(tmp_path)


def test_dotnet_runtime_manifest_required(tmp_path):
    (tmp_path / 'App.exe').write_bytes(b'mock exe')
    with pytest.raises(RuntimePayloadError):
        verify_runtime_payload(tmp_path, 'dotnet')
    (tmp_path / 'App.dll').write_bytes(b'dll')
    (tmp_path / 'App.deps.json').write_text('{}')
    (tmp_path / 'App.runtimeconfig.json').write_text(json.dumps({'runtimeOptions': {'tfm': 'net8.0'}}))
    result = verify_runtime_payload(tmp_path, 'dotnet')
    assert result['installation_tested'] is False
    assert 'dotnet-runtime-manifest-present' in result['checks']


def test_nextjs_static_required(tmp_path):
    root = tmp_path / '.next'
    root.mkdir()
    (root / 'BUILD_ID').write_text('id')
    (root / 'server').mkdir()
    with pytest.raises(RuntimePayloadError):
        verify_runtime_payload(root, 'nextjs')
    (root / 'static').mkdir()
    assert not verify_runtime_payload(root, 'nextjs')['release_eligible']


def test_electron_installer_not_launch_proof(tmp_path):
    (tmp_path / 'app.exe').write_bytes(b'mock exe')
    result = verify_runtime_payload(tmp_path, 'electron')
    assert 'installer-internal-resources-not-inspected' in result['checks']
    assert result['launch_tested'] is False


def test_no_silent_success_without_runtime(tmp_path):
    with pytest.raises(RuntimePayloadError):
        verify_runtime_payload(tmp_path, 'dotnet')
    with pytest.raises(RuntimePayloadError):
        verify_runtime_payload(tmp_path, 'python')


def test_engine_wires_runtime_gate():
    source = (Path(__file__).resolve().parents[1] / 'generic_exe.py').read_text('utf-8')
    assert 'python_resources(source)' in source
    assert 'verify_runtime_payload(folder, adapter, source=source)' in source


def test_standalone_copies_static_public_and_never_changes_source(tmp_path):
    from runtime_payload_adapters import prepare_nextjs_standalone
    source = tmp_path / 'source'
    build = source / '.next'
    (build / 'standalone').mkdir(parents=True)
    (build / 'static').mkdir()
    (source / 'public').mkdir()
    (build / 'standalone' / 'server.js').write_text('console.log(1)')
    (build / 'static' / 'chunk.js').write_text('chunk')
    (source / 'public' / 'logo.svg').write_text('<svg/>')
    folder = prepare_nextjs_standalone(source, build, tmp_path / 'stage')
    assert (folder / 'server.js').is_file()
    assert (folder / '.next' / 'static' / 'chunk.js').is_file()
    assert (folder / 'public' / 'logo.svg').is_file()
    assert (source / 'public' / 'logo.svg').is_file()


def test_standalone_missing_server_fails(tmp_path):
    from runtime_payload_adapters import prepare_nextjs_standalone
    build = tmp_path / '.next'
    (build / 'standalone').mkdir(parents=True)
    (build / 'static').mkdir()
    with pytest.raises(RuntimePayloadError):
        prepare_nextjs_standalone(tmp_path, build, tmp_path / 'staged')
