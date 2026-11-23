"""Rust/Cargo/Tauri evidence: source, safety, multi-project and parity."""
import json
from pathlib import Path
from zipfile import ZipFile

from source_intelligence_catalog import catalogue
from source_intelligence import inspect_local_identity, inspect_zip_identity


def scan(mapping):
    return catalogue(mapping, lambda name: mapping[name])


def values(data, group, key):
    return [item['value'] for item in data['groups'][group] if item['field'] == key]


def test_cargo_package_and_workspace_dependencies():
    data = scan({
        'Cargo.toml': '''[workspace]\nmembers = ["apps/*", "crates/core"]\n[workspace.package]\nversion="2.0"\n[workspace.dependencies]\nserde="1"\n''',
        'apps/gui/Cargo.toml': '''[package]\nname="dashboard"\nversion="1.2.3"\nauthors=["Team"]\nedition="2024"\n[dependencies]\ntauri = {version="2", features=["tray-icon"]}\nslint="1.8"\nserde={workspace=true}\n[dev-dependencies]\nproptest="1.5"\n[target.'cfg(windows)'.dependencies]\nwindows="0.60"\n''',
        'crates/core/Cargo.toml': '''[package]\nname="core"\nversion="0.1"\n[lib]\nname="core_lib"\n'''
    })
    assert 'apps/*' in values(data, 'structure', 'workspace_members')
    assert 'serde@1' in values(data, 'dependencies', 'rust_workspace')
    assert 'serde' in values(data, 'dependencies', 'workspace_inherited')
    assert 'tauri@2' in values(data, 'dependencies', 'rust_dependencies')
    assert 'Tauri' in values(data, 'architecture', 'framework')
    assert 'Slint' in values(data, 'architecture', 'framework')
    assert 'proptest' in values(data, 'quality', 'test_tool')
    assert "cfg(windows):windows" in values(data, 'dependencies', 'rust_target_scoped')
    assert 'core_lib' in values(data, 'build', 'cargo_lib')
    assert not data['execution_authorized']
    assert not data['publish_authorized']


def test_tauri_v2_icon_nsis_and_wix():
    config = {'productName': 'My Desktop', 'version':'3.0.1', 'identifier':'com.example.desktop',
              'bundle':{'active':True, 'targets':['nsis','msi'],
                        'icon':['icons/app.ico','../outside.ico','https://site/icon.png'],
                        'windows':{'nsis':{}, 'wix':{}}},
              'build':{'frontendDist':'../dist'}}
    data = scan({'src-tauri/tauri.conf.json': json.dumps(config),
                 'src-tauri/icons/app.ico': None, 'outside.ico': None})
    assert 'My Desktop' in values(data,'architecture','tauri_productname')
    assert 'src-tauri/icons/app.ico' in values(data,'visuals','desktop_icon')
    assert 'outside.ico' not in values(data,'visuals','desktop_icon')
    assert 'Tauri NSIS' in values(data,'installer','system')
    assert 'Tauri WIX' in values(data,'installer','system')
    assert 'nsis' in values(data,'installer','bundle_target')
    assert '../dist' in values(data,'build','frontend_location_declared')


def test_tauri_v1_and_untrusted_manifest():
    v1 = {'tauri':{'bundle':{'active':True, 'icon':['icons/old.ico']}}}
    data = scan({'app/tauri.conf.json':v1, 'app/icons/old.ico':None,
                 'Cargo.toml':'[package]\nname="safe"\nversion="1"\n',
                 'apps/bad/Cargo.toml':'[package\ninvalid'} )
    assert 'app/icons/old.ico' in values(data,'visuals','desktop_icon')
    assert 'safe' in values(data,'architecture','declared_name')
    assert not any(item['rule'].startswith('cargo.') and item['source'] == 'apps/bad/Cargo.toml' for group in data['groups'].values() for item in group)


def test_rust_toolchain_script_and_unsafe_icon_path():
    data = scan({'rust-toolchain.toml': '[toolchain]\nchannel="stable"\nprofile="minimal"',
                 'build.rs': 'std::process::Command::new("curl");',
                 'src-tauri/tauri.conf.json': {'bundle':{'icon':['../secrets.ico','C:/x.ico']}},
                 'secrets.ico': None,
                 'clippy.toml': 'warn = []', 'Cargo.lock': 'lock'})
    assert 'stable' in values(data,'dependencies','rust_toolchain_channel')
    assert 'build.rs' in values(data,'build','build_script_candidate')
    assert not values(data,'visuals','desktop_icon')
    assert not any('curl' in str(item) for group in data['groups'].values() for item in group)
    assert 'Cargo.lock' in values(data,'dependencies','lockfile')


def test_local_zip_parity_rust(tmp_path: Path):
    root = tmp_path/'repo'
    (root/'src-tauri'/'icons').mkdir(parents=True)
    (root/'Cargo.toml').write_text('[workspace]\nmembers=["src-tauri"]', encoding='utf8')
    (root/'src-tauri'/'Cargo.toml').write_text('[package]\nname="rust-ui"\nversion="1.0"\n[dependencies]\ntauri="2"', encoding='utf8')
    (root/'src-tauri'/'tauri.conf.json').write_text(json.dumps({'productName':'Rust UI','bundle':{'icon':['icons/app.ico']}}))
    (root/'src-tauri'/'icons'/'app.ico').write_bytes(b'icon')
    archive = tmp_path/'source.zip'
    with ZipFile(archive, 'w') as z:
        for item in root.rglob('*'):
            if item.is_file():
                z.write(item, item.relative_to(root).as_posix())
    a = inspect_local_identity(root)
    b = inspect_zip_identity(archive)
    assert a['capabilities'] == b['capabilities']
    assert 'src-tauri/icons/app.ico' in values(a['capabilities'],'visuals','desktop_icon')
    assert 'Tauri' in values(a['capabilities'],'architecture','framework')


def test_tauri_identity_evidence_without_authorizing_build(tmp_path: Path):
    root = tmp_path/'demo'
    root.mkdir()
    (root/'Cargo.toml').write_text('[package]\nname="technical-name"\nversion="1.4.0"')
    (root/'tauri.conf.json').write_text(json.dumps({'productName':'Friendly Desktop',
                                                    'version':'1.4.0',
                                                    'identifier':'org.example.friendly'}))
    result = inspect_local_identity(root)
    assert any(e['value'] == 'Friendly Desktop' and e['rule'] == 'tauri.productName'
               for e in result['evidence'])
    assert any(e['value'] == 'technical-name' and e['rule'] == 'cargo.package.name'
               for e in result['evidence'])
    assert result['execution_authorized'] is False
