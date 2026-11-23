"""Python family declarations: no execution, no fabricated build authorization."""
from source_intelligence_catalog import catalogue
from source_manifest_readers import relevant_manifests, decode_manifest


def inspect(mapping):
    return catalogue(set(mapping), lambda p: mapping[p])


def values(report, group, field):
    return [e['value'] for e in report['groups'][group] if e['field'] == field]


def test_setup_cfg_metadata_and_framework():
    source = {'setup.cfg': '[metadata]\nname = Readable App\nversion = 1.4\nauthor = Example\n'
                          '[options]\ninstall_requires =\n  PySide6>=6\n  requests>=2\n'}
    result = inspect(source)
    assert 'Readable App' in values(result, 'architecture', 'declared_name')
    assert 'PySide6>=6' in values(result, 'dependencies', 'python')
    assert 'PySide6 / Qt' in values(result, 'architecture', 'framework')
    assert result['execution_authorized'] is False


def test_pipfile_optional_deps_and_poetry():
    result = inspect({'Pipfile': {'packages': {'fastapi': '*'}, 'dev-packages': {'pytest': '*'}},
                      'pyproject.toml': {'project': {'optional-dependencies': {'gui': ['Kivy>=2']}},
                                         'tool': {'poetry': {'name': 'x'}, 'ruff': {}}}})
    assert 'fastapi' in values(result, 'dependencies', 'packages')
    assert 'Kivy>=2' in values(result, 'dependencies', 'python_extra_gui')
    assert 'Kivy' in values(result, 'architecture', 'framework')
    assert 'poetry' in values(result, 'architecture', 'python_tool')
    assert 'ruff' in values(result, 'quality', 'python_tool')


def test_requirements_no_untrusted_include_or_url():
    result = inspect({'requirements-dev.txt': 'pyside6>=6\n-r secrets.txt\n-e git+https://example.com/repo\nrequests==2.31.0 # pinned\n'})
    assert values(result, 'dependencies', 'python') == ['pyside6>=6', 'requests==2.31.0']
    assert result['publish_authorized'] is False


def test_tox_and_bad_config_isolated():
    result = inspect({'tox.ini': '[tox]\nenvlist = py311,py312\n',
                      'setup.cfg': '[bad]\nx=y\nx=z\n'})
    assert values(result, 'quality', 'test_environments') == ['py311,py312']
    assert not values(result, 'dependencies', 'python')


def test_nested_manifest_and_dangerous_script_not_executed():
    called = []
    mapping = {'apps/desktop/setup.cfg': '[metadata]\nname=Desktop\n',
               'apps/desktop/app.spec': 'raise RuntimeError("executed")',
               'apps/desktop/setup.py': 'raise RuntimeError("executed")'}
    def reader(path):
        called.append(path)
        return mapping[path]
    result = catalogue(set(mapping), reader)
    assert 'Desktop' in values(result, 'architecture', 'declared_name')
    # Manifest inspection may read bounded untrusted code for AST-only hints.
    # It must never grant permission to execute that code.
    assert all(path in mapping for path in called)
    assert result['publish_authorized'] is False
    assert result['execution_authorized'] is False


def test_manifest_adapter_pipfile_cfg_and_requirements():
    inventory = {'Pipfile', 'setup.cfg', 'requirements-dev.txt'}
    assert inventory <= relevant_manifests(inventory)
    assert decode_manifest('Pipfile', b'[packages]\nfastapi="*"')['packages']['fastapi'] == '*'
    assert decode_manifest('setup.cfg', b'[metadata]\nname=Demo').startswith('[metadata]')
    assert decode_manifest('requirements-dev.txt', b'pytest>=8') == 'pytest>=8'
