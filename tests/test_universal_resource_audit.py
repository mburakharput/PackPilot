import json
from pathlib import Path
from universal_resource_audit import inspect_source


def test_python_and_assets(tmp_path):
    (tmp_path / 'requirements.txt').write_text('pytest>=8')
    (tmp_path / 'assets').mkdir()
    (tmp_path / 'main.py').write_text('print("ok")')
    result = inspect_source(tmp_path)
    assert 'python' in result['technologies']
    assert 'assets' in result['resource_directories']
    assert result['supported_for_release'] is False


def test_electron_and_missing_entry(tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({'main': 'src/main.js', 'dependencies': {'electron': '1.0'}}))
    result = inspect_source(tmp_path)
    assert 'electron' in result['technologies']
    assert 'src/main.js' in result['declared_resources_missing']


def test_nextjs_and_present_entry(tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({'main': 'main.js', 'dependencies': {'next': '15'}}))
    (tmp_path / 'main.js').write_text('')
    result = inspect_source(tmp_path)
    assert 'nextjs' in result['technologies']
    assert 'main.js' in result['declared_resources_present']


def test_java_go_rust_flutter_dotnet(tmp_path):
    for marker in ('pom.xml', 'go.mod', 'Cargo.toml', 'pubspec.yaml', 'demo.csproj'):
        (tmp_path / marker).write_text('')
    result = inspect_source(tmp_path)
    assert {'java', 'go', 'rust', 'flutter', 'dotnet'} <= set(result['technologies'])


def test_browser_manifest_assets(tmp_path):
    (tmp_path / 'manifest.json').write_text(json.dumps({'manifest_version':3, 'icons':{'16':'icons/16.png'}}))
    result = inspect_source(tmp_path)
    assert 'browser-extension' in result['technologies']
    assert 'icons/16.png' in result['declared_resources_missing']
    (tmp_path / 'icons').mkdir()
    (tmp_path / 'icons' / '16.png').write_bytes(b'png')
    assert 'icons/16.png' in inspect_source(tmp_path)['declared_resources_present']


def test_symlink_not_followed(tmp_path):
    outer = tmp_path.parent / (tmp_path.name + '-external')
    outer.mkdir(exist_ok=True)
    (outer / 'package.json').write_text('{}')
    (tmp_path / 'linked').symlink_to(outer, target_is_directory=True)
    assert 'node' not in inspect_source(tmp_path)['technologies']


def test_no_code_execution(tmp_path):
    (tmp_path / 'setup.py').write_text('raise RuntimeError("never execute")')
    assert 'python' in inspect_source(tmp_path)['technologies']


def test_source_gate_is_wired():
    src = (Path(__file__).resolve().parents[1] / 'src/packaging/generic_exe.py').read_text(encoding='utf-8')
    assert 'SOURCE_RESOURCE_AUDIT=' in src
    assert "resource_report['declared_resources_missing']" in src
    assert "SOURCE_RESOURCE_REVIEW_REQUIRED=" in src
