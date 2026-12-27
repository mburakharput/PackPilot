"""Python packaging manifests are static shared evidence, not inferred output."""
from source_intelligence_catalog import catalogue


def inspect(docs):
    return catalogue(docs, docs.__getitem__)


def test_manifest_in_patterns_static_no_include_execution():
    docs = {'pyproject.toml': {'project': {'dependencies': ['PySide6']}},
            'MANIFEST.in': 'include README.md\nrecursive-include assets *.png\n'
                           'include ../secret\ninclude $(cat token)\n',
            'assets/logo.png': 'image'}
    result = inspect(docs)
    evidence = result['groups']['structure']
    assert any(x['value'] == 'README.md' for x in evidence)
    assert any(x['value'] == '*.png' for x in evidence)
    assert '../secret' not in str(result)
    assert '$(cat token)' not in str(result)
    assert result['execution_authorized'] is False
    qt = next(x for x in result['python_subtechnology_coverage']['subtechnologies'] if x['id'] == 'pyside6')
    assert not any(x['rule'].startswith('python.artifacts.') for x in qt['groups']['structure']['specific_evidence'])
    assert any(x['rule'].startswith('python.artifacts.') for x in qt['groups']['structure']['project_shared_evidence'])


def test_pyproject_setuptools_hatch_poetry_all_declarative():
    docs = {'pyproject.toml': {'project': {'dependencies': ['Django']}, 'tool': {
        'setuptools': {'package-data': {'app': ['images/*.png', '../secret']}},
        'hatch': {'build': {'targets': {'wheel': {'include': ['app/**', '../etc']}, 'sdist': {}}}},
        'poetry': {'include': [{'path': 'docs/*.md'}, {'path': '/tmp/secret'}]}}}}
    result = inspect(docs)
    values = {x['value'] for x in result['groups']['structure']}
    assert {'images/*.png', 'app/**', 'docs/*.md'} <= values
    assert '../secret' not in str(result)
    assert '/tmp/secret' not in str(result)
    assert any(x['field'] == 'python_hatch_target' for x in result['groups']['build'])


def test_setup_cfg_package_data_and_invalid_format_do_not_execute():
    docs = {'setup.cfg': '[metadata]\nname = Demo\n[options]\ninclude_package_data = True\n'
                         '[options.package_data]\n* = icon/*.ico\n',
            'MANIFEST.in': 'include ../out\n'}
    result = inspect(docs)
    assert any(x['value'] == 'icon/*.ico' for x in result['groups']['structure'])
    assert any(x['field'] == 'python_include_package_data' for x in result['groups']['build'])
    assert '../out' not in str(result)


def test_unrelated_javascript_project_does_not_read_python_manifest():
    docs = {'package.json': {'name': 'demo'}, 'MANIFEST.in': 'include SECRET_VALUE'}
    calls = []
    result = catalogue(docs, lambda p: calls.append(p) or docs[p])
    assert 'MANIFEST.in' not in calls
    assert all('python.artifacts.' not in x['rule'] for g in result['groups'].values() for x in g)
