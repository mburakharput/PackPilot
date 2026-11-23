"""Selective source-reader dispatch must not read irrelevant manifests."""
from source_intelligence_router import detect_families
from source_intelligence_catalog import catalogue


def test_unknown_project_runs_no_deep_readers():
    called = []
    result = catalogue({'README.md', 'assets/logo.png'}, lambda name: called.append(name))
    assert called == []
    assert result['routing']['deep_readers_invoked'] == []
    assert result['execution_authorized'] is False


def test_python_only_dispatch():
    paths = {'pyproject.toml', 'requirements-dev.txt', 'README.md'}
    reads = []
    docs = {'pyproject.toml': {'project': {'name': 'Sample', 'dependencies': ['PySide6>=6']}},
            'requirements-dev.txt': 'pytest>=8\n'}
    result = catalogue(paths, lambda p: reads.append(p) or docs.get(p))
    assert result['routing']['detected_families'] == ['python']
    assert 'javascript' not in result['routing']['deep_readers_invoked']
    assert all(p in docs for p in reads)
    assert any(i['value'] == 'PySide6 / Qt' for i in result['groups']['architecture'])


def test_tauri_react_combined_project_dispatches_both():
    docs = {'src-tauri/Cargo.toml': '[package]\nname="shell"\nversion="1.0.0"\n',
            'ui/package.json': {'name': 'react-ui', 'dependencies': {'react': '^19'}}}
    result = catalogue(docs, docs.get)
    assert result['routing']['detected_families'] == ['javascript', 'rust']
    assert result['routing']['deep_readers_invoked'] == ['javascript', 'rust']
    assert result['routing']['evidence']['rust'] == ['src-tauri/Cargo.toml']


def test_dotnet_cpp_combined_source_dispatches_both():
    paths = {'host/Host.csproj', 'native/CMakeLists.txt'}
    result = catalogue(paths, lambda _: None)
    assert result['routing']['deep_readers_invoked'] == ['cpp', 'dotnet']


def test_unrelated_indicators_do_not_choose_family():
    selected = detect_families({'Cargo.md', 'docs/package.json.example',
                                'src/notes.py', 'assets/app.ico'})
    assert selected == {}


def test_no_special_application_name_required():
    a = detect_families({'project-a/package.json'})
    b = detect_families({'different-name/package.json'})
    assert list(a) == list(b) == ['javascript']
