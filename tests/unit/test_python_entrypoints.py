"""Static Python console and GUI entry points, without importing project code."""
from source_intelligence_catalog import catalogue


def inspect(docs):
    return catalogue(docs, docs.__getitem__)['groups']


def test_pep621_console_and_gui_declarations_preserve_names():
    docs = {'pyproject.toml': {'project': {
        'name': 'ornek', 'scripts': {'özel': 'tool:main', 'run-cli': 'tool.cli:main'},
        'gui-scripts': {'MediAsist': 'media.app:start', 'qt-app': 'main:run'}}}}
    groups = inspect(docs)
    assert any(x['value'] == 'run-cli=tool.cli:main' for x in groups['architecture'])
    assert any(x['value'] == 'qt-app=main:run' for x in groups['architecture'])
    assert any(x['field'] == 'python_gui_script' and x['value'] == 'qt-app' for x in groups['build'])
    assert not any(x['value'] == 'özel' for x in groups['build'])


def test_setup_cfg_multiline_entrypoints():
    docs = {'setup.cfg': '[metadata]\nname = sample\n[options.entry_points]\n'
                         'console_scripts =\n    cli = package.main:run\n'
                         'gui_scripts =\n    desktop = package.ui:start\n'}
    groups = inspect(docs)
    assert any(x['value'] == 'cli=package.main:run' for x in groups['architecture'])
    assert any(x['value'] == 'desktop=package.ui:start' for x in groups['architecture'])


def test_dynamic_and_shell_entrypoints_rejected():
    docs = {'pyproject.toml': {'project': {'name': 'demo', 'scripts': {
        'shell': 'os.system("rm -rf /tmp")', 'traversal': '../secrets:run',
        'env': '${ENV}:run', 'valid': 'app:main',
        'too-long-' + ('x'*100): 'app:main'}}}}
    raw = str(inspect(docs))
    assert 'valid=app:main' in raw
    assert 'rm -rf' not in raw
    assert '../secrets' not in raw
    assert '${ENV}' not in raw


def test_non_python_sources_not_exposed():
    groups = inspect({'Cargo.toml': {'package': {'name': 'rust'}}})
    assert not any(x.get('rule', '').startswith('python.distribution.')
                   for entries in groups.values() for x in entries)
