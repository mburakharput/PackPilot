import json
from zipfile import ZipFile

from source_intelligence import inspect_local_identity, inspect_zip_identity
from source_intelligence_catalog import catalogue
from source_manifest_readers import decode_manifest


def _facts(report, group, field):
    return [item for item in report['groups'][group] if item['field'] == field]


def test_builder_yaml_identity_and_provenance_match_folder_and_wrapped_zip(tmp_path):
    project = tmp_path / 'project'
    project.mkdir()
    files = {
        'package.json': json.dumps({'name': 'technical-slug', 'version': '1.2.3', 'author': {'name': 'Studio'},
                                    'main': 'main.js', 'dependencies': {'electron': '30', 'electron-updater': '5'}}),
        'main.js': 'throw new Error("never run")',
        'branding/icon.ico': 'fixture',
        'electron-builder.yml': """
productName: Example Studio
appId: org.example.studio
directories:
  output: release
win:
  icon: branding/icon.ico
  target:
    - target: nsis
    - portable
  signAndEditExecutable: false
publish:
  - provider: github
    token: never-report-this
""",
    }
    archive = tmp_path / 'project.zip'
    with ZipFile(archive, 'w') as z:
        for name, content in files.items():
            path = project / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text(content, encoding='utf-8')
            z.writestr('wrapped/' + name, content)
    local = inspect_local_identity(project)
    archived = inspect_zip_identity(archive)
    assert local['identity']['name'] == archived['identity']['name'] == 'Example Studio'
    assert local['identity']['publisher'] == 'Studio'
    assert local['identity']['app_id'] == 'org.example.studio'
    assert local['capabilities'] == archived['capabilities']
    report = local['capabilities']
    assert {item['value'] for item in _facts(report, 'installer', 'windows_artifact_target')} == {'portable', 'nsis'}
    assert _facts(report, 'release', 'publish_provider')[0]['value'] == 'github'
    assert _facts(report, 'architecture', 'electron_main')[0]['value'] == 'main.js'
    assert _facts(report, 'visuals', 'desktop_icon')[0]['value'] == 'branding/icon.ico'
    assert 'never-report-this' not in str(report)
    assert report['publish_authorized'] is False
    coverage = report['javascript_subtechnology_coverage']
    assert all(len(item['groups']) == 12 for item in coverage.values())
    assert coverage['Electron']['groups']['installer']['evidence'] == []
    assert coverage['Electron Builder']['groups']['installer']['runtime_verified'] is False
    assert not coverage['Electron Forge']['detected']


def test_forge_static_and_dynamic_configs_keep_their_evidence_separate():
    files = {
        'frontend/package.json': {'dependencies': {'react': '19'}},
        'desktop/forge.config.ts': "export default { makers: [{ name: '@electron-forge/maker-squirrel', }], };",
        'dynamic/forge.config.js': 'module.exports = dangerousFunction()',
        'extension/manifest.json': {'manifest_version': 3, 'background': {'service_worker': 'worker.js'},
                                    'name': 'Example Extension', 'permissions': ['storage']},
        'extension/worker.js': '',
        'desktop/tsconfig.json': {'compilerOptions': {'outDir': 'compiled'}},
        'pnpm-lock.yaml': '',
    }
    report = catalogue(files, files.__getitem__)
    assert [item['source'] for item in _facts(report, 'installer', 'windows_artifact_target')] == ['desktop/forge.config.ts']
    assert _facts(report, 'architecture', 'extension_entry')[0]['value'] == 'extension/worker.js'
    coverage = report['javascript_subtechnology_coverage']
    assert coverage['React']['groups']['installer']['evidence'] == []
    assert coverage['TypeScript']['groups']['build']['evidence'][0]['value'] == 'compiled'
    assert coverage['pnpm']['groups']['structure']['evidence']


def test_unsafe_yaml_and_dynamic_forge_remain_filename_hints():
    files = {'electron-builder.yml': 'win: &scope {target: nsis}\nother: *scope',
             'forge.config.js': 'module.exports = require("./user-file")'}
    report = catalogue(files, files.__getitem__)
    assert _facts(report, 'installer', 'windows_artifact_target') == []
    assert all(item['confidence'] == 'candidate' for item in _facts(report, 'build', 'system'))


def test_github_preview_forwards_electron_evidence_for_the_checked_commit(monkeypatch):
    import github_repository_preview as github

    sha = 'a' * 40
    files = {'package.json': b'{"name":"slug","devDependencies":{"electron":"30"}}',
             'electron-builder.yaml': b'productName: Example App\nwin:\n  target: nsis'}
    responses = iter((
        {'full_name': 'owner/desktop', 'default_branch': 'main'},
        {'sha': sha},
        {'tree': [{'path': name, 'type': 'blob'} for name in files]},
        {},
    ))
    monkeypatch.setattr(github, '_api', lambda *args, **kwargs: next(responses))
    requested = []

    def read(repository, commit, path):
        assert (repository, commit) == ('owner/desktop', sha)
        requested.append(path)
        return decode_manifest(path, files[path])

    monkeypatch.setattr(github, '_read_manifest', read)
    result = github.preview_repository('owner/desktop')
    assert result['name'] == 'Example App'
    assert result['commit_sha'] == sha
    assert requested.count('electron-builder.yaml') == 1
