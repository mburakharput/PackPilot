from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_builder_sources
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
    source = read_builder_sources(contract_anchor(__file__))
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



def test_generated_runtime_has_no_source_count_limit(tmp_path, monkeypatch):
    import runtime_payload_adapters as adapter
    build = tmp_path / '.next'
    (build / 'standalone').mkdir(parents=True)
    (build / 'static').mkdir()
    (build / 'standalone/server.js').write_text('server')
    (build / 'standalone/dependency.js').write_text('dependency')
    monkeypatch.setattr(adapter, 'MAX_RESOURCE_FILES', 1)
    with pytest.raises(RuntimePayloadError, match='içerik sınırı'):
        adapter._safe_dir(build, 'standalone')
    assert adapter.prepare_nextjs_standalone(tmp_path, build, tmp_path/'stage').is_dir()


def test_setup_payload_keeps_next_and_dependencies(tmp_path):
    from runtime_payload_adapters import copy_runtime_payload
    source = tmp_path/'compiled'
    expected = {'resources/server/node_modules/next/package.json': b'{"name":"next"}',
                'resources/server/.next/server/page.js': b'page',
                'resources/server/.next/static/chunk.js': b'chunk',
                'resources/app.asar': b'asar', 'App.exe': b'exe'}
    for relative, data in expected.items():
        path = source/relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    target = copy_runtime_payload(source, tmp_path/'dist')
    assert {p.relative_to(target).as_posix(): p.read_bytes() for p in target.rglob('*') if p.is_file()} == expected


def test_runtime_copy_checks_cancel(tmp_path):
    from runtime_payload_adapters import copy_runtime_payload
    source = tmp_path/'compiled'
    source.mkdir()
    (source/'file').write_bytes(b'data')
    with pytest.raises(InterruptedError):
        copy_runtime_payload(source, tmp_path/'dist', cancelled=lambda: True)
    assert not (tmp_path/'dist').exists()


def test_runtime_copy_rejects_corrupt_transfer(tmp_path, monkeypatch):
    import shutil
    from runtime_payload_adapters import copy_runtime_payload
    source = tmp_path/'compiled'
    source.mkdir()
    (source/'file').write_bytes(b'data')
    monkeypatch.setattr(shutil, 'copy2', lambda a,b: b.write_bytes(b'corrupt'))
    with pytest.raises(RuntimePayloadError, match='dosya değişti'):
        copy_runtime_payload(source, tmp_path/'dist')


def test_generic_setup_staging_preserves_runtime_before_compiler(tmp_path, monkeypatch):
    import generic_windows_setup as setup
    import packaging_contract
    import process_tree
    import windows_icon
    source=tmp_path/'payload'
    (source/'resources/server/node_modules/next').mkdir(parents=True)
    (source/'resources/server/.next/static').mkdir(parents=True)
    (source/'App.exe').write_bytes(b'fixture')
    (source/'resources/server/node_modules/next/package.json').write_bytes(b'{"name":"next"}')
    (source/'resources/server/.next/static/chunk.js').write_bytes(b'chunk')
    work=tmp_path/'work'
    work.mkdir()
    monkeypatch.setattr(setup,'verify_windows_pe',lambda p:None)
    monkeypatch.setattr(packaging_contract,'pe_architecture',lambda p:'x64')
    monkeypatch.setattr(packaging_contract,'verify_pe_metadata',lambda *a: {})
    monkeypatch.setattr(windows_icon,'prepare_icon',lambda a,b: b.write_bytes(b'icon'))
    monkeypatch.setattr('native_metadata.icon_matches',lambda *a:True)
    def compile(command, **options):
        dist=work/'installer/dist'
        assert (dist/'resources/server/node_modules/next/package.json').read_bytes()==b'{"name":"next"}'
        assert (dist/'resources/server/.next/static/chunk.js').read_bytes()==b'chunk'
        (work/'installer/output/App-1.0.0-Setup-x64.exe').write_bytes(b'setup fixture')
    monkeypatch.setattr(process_tree,'run_owned_command',compile)
    result=setup.create_installer(work,source/'App.exe',source,'App','1.0.0','Owner',tmp_path/'icon.ico','ISCC.exe')
    assert result.is_file()
