"""Representative Python family evidence + fail-closed security cases."""
from source_intelligence_catalog import catalogue
from source_intelligence_python_coverage import GROUPS, REGISTRY


def inspect(docs):
    return catalogue(docs, docs.__getitem__)


def test_all_16_python_components_keep_twelve_independent_groups():
    assert len(REGISTRY) == 16
    for slug, info in REGISTRY.items():
        if slug == 'tkinter':
            docs = {'main.py': 'import tkinter\n'}
        elif slug == 'pyinstaller':
            docs = {'demo.spec': 'EXE(name="Demo")', 'pyproject.toml': {'project': {'name':'demo'}}}
        else:
            docs = {'requirements.txt': info['dependencies'][0]}
        report = inspect(docs)['python_subtechnology_coverage']
        row = next(record for record in report['subtechnologies'] if record['id'] == slug)
        assert set(row['groups']) == set(GROUPS)
        assert row['all_groups_verified'] is False


def test_pep621_build_requirements_links_and_classifiers():
    docs = {'pyproject.toml': {'project': {'name': 'ornek-proje', 'version': '1.2.3',
        'urls': {'Homepage': 'https://example.org/home'},
        'classifiers': ['Programming Language :: Python :: 3.12', 'Private :: Secret']},
        'build-system': {'build-backend': 'hatchling.build',
                         'requires': ['hatchling>=1.0', 'wheel']}}}
    groups = inspect(docs)['groups']
    assert any(x['field'] == 'python_distribution_name' and x['value'] == 'ornek-proje'
               for x in groups['architecture'])
    assert any(x['value'] == 'https://example.org/home' for x in groups['source'])
    assert any(x['value'] == 'hatchling.build' for x in groups['build'])
    assert any(x['value'] == 'wheel' for x in groups['dependencies'])
    assert 'Private :: Secret' not in str(groups)


def test_distribution_rejects_urls_with_credentials_or_tokens():
    docs = {'pyproject.toml': {'project': {'name': 'demo',
        'urls': {'secret': 'https://user:password@example.org/',
                 'token': 'https://example.org/?token=ABC123',
                 'fragment': 'https://example.org/#SECRET',
                 'local': 'file:///etc/passwd',
                 'safe': 'https://example.org/project'}}}}
    evidence = inspect(docs)['groups']
    assert 'ABC123' not in str(evidence)
    assert 'password' not in str(evidence)
    assert 'SECRET' not in str(evidence)
    assert any(x['value'] == 'https://example.org/project' for x in evidence['source'])


def test_legacy_setup_cfg_metadata_and_options():
    docs = {'setup.cfg': '[metadata]\nname = demo-package\nversion = 2.0\nurl = https://example.org\n'
                         '[options]\npython_requires = >=3.10\nzip_safe = False\n'}
    groups = inspect(docs)['groups']
    assert any(x['value'] == 'demo-package' for x in groups['architecture'])
    assert any(x['field'] == 'python_setuptools_python_requires' for x in groups['build'])


def test_pyinstaller_literal_analysis_and_dynamic_code_not_evaluated():
    spec = (
        'a=Analysis(["app.py"], hiddenimports=["json", "pack.sub"], '
        'datas=[("assets/logo.ico", "assets")], '
        'binaries=[("bin/helper.dll", "bin")])\n'
        'b=Analysis(["app.py"], hiddenimports=__import__("os").system("false"))\n'
        'exe=EXE(a, name="Demo.exe", icon="assets/logo.ico")\n'
    )
    docs = {'requirements.txt': 'pyinstaller', 'demo.spec': spec,
            'assets/logo.ico': 'binary', 'bin/helper.dll': 'binary'}
    groups = inspect(docs)['groups']
    assert any(x['field'] == 'pyinstaller_hidden_import' and x['value'] == 'pack.sub'
               for x in groups['dependencies'])
    assert any(x['field'] == 'pyinstaller_datas' for x in groups['build'])
    assert any(x['field'] == 'pyinstaller_binaries' for x in groups['build'])
    assert 'false' not in str(groups)
    assert any(x['field'] == 'pyinstaller_icon' for x in groups['visuals'])
    row = next(x for x in inspect(docs)['python_subtechnology_coverage']['subtechnologies']
               if x['id'] == 'pyinstaller')
    assert any(x['value'] == 'pack.sub' for x in row['groups']['dependencies']['specific_evidence'])


def test_spec_rejects_unsafe_destinations_and_dynamic_inputs():
    spec = (
        'a=Analysis([],datas=[("../private.txt", "data"), '
        '("assets/a.png", "../out"), ("assets/b.png", "safe")], '
        'hiddenimports=["os", "bad;execute"])\n'
    )
    docs = {'requirements.txt': 'pyinstaller', 'evil.spec': spec}
    groups = inspect(docs)['groups']
    assert not any('private' in x['value'] or '../' in x['value']
                   for x in groups['build'])
    assert any(x['value'] == 'assets/b.png -> safe' for x in groups['build'])
    assert not any(x['value'] == 'bad;execute' for x in groups['dependencies'])


def test_non_python_project_skips_python_reader():
    docs = {'Cargo.toml': {'package': {'name': 'rust-only'}}}
    groups = inspect(docs)['groups']
    assert not any(x['rule'].startswith('python.distribution.')
                   for group in groups.values() for x in group)
