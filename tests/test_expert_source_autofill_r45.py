"""r45: local, ZIP and GitHub source metadata parity without executing source."""
import json
from zipfile import ZipFile
from expert_project_profile import inspect_profile, merge_edits
from github_repository_preview import _identity_from_files


def manifest():
    return {'name': 'desk-app', 'version': '2.4.1', 'author': 'Editor',
            'main': 'desktop/main.js',
            'scripts': {'build': 'next build', 'dist': 'electron-builder'},
            'dependencies': {'next': '^15'}, 'devDependencies': {'electron': '^35'}}


def test_local_and_github_declarative_hints_match(tmp_path):
    (tmp_path / 'desktop').mkdir()
    (tmp_path / 'desktop/main.js').write_text('throw Error("do not run")', encoding='utf-8')
    (tmp_path / 'package.json').write_text(json.dumps(manifest()), encoding='utf-8')
    local = inspect_profile(str(tmp_path))
    remote = _identity_from_files('owner/desk-app', {'package.json', 'desktop/main.js'},
                                  lambda name: manifest())
    assert local['entry'] == remote['entry'] == 'desktop/main.js'
    assert local['recipe'] == remote['recipe'] == 'npm run dist'
    assert local['version'] == remote['version'] == '2.4.1'
    assert local['publisher'] == remote['publisher'] == 'Editor'
    assert local['technology'] == remote['technology'] == 'Next.js + Electron'


def test_local_archive_also_exposes_entry_and_recipe(tmp_path):
    archive = tmp_path / 'source.zip'
    with ZipFile(archive, 'w') as z:
        z.writestr('wrapped/package.json', json.dumps(manifest()))
        z.writestr('wrapped/desktop/main.js', 'do not run')
    data = inspect_profile(str(archive))
    assert data['entry'] == 'desktop/main.js'
    assert data['recipe'] == 'npm run dist'


def test_unconfirmed_script_and_untrusted_entry_are_not_invented():
    remote = _identity_from_files('owner/demo', {'package.json'},
                                  lambda name: {'main': '../outside.js', 'scripts': {}})
    assert remote['entry'] == ''
    assert remote['recipe'] == ''
    assert merge_edits({'recipe': 'npm run build'}, {'recipe': 'manual profile'})['recipe'] == 'manual profile'


def test_remote_builder_manifest_exposes_app_id_and_icon_without_execution():
    files = {'package.json', 'electron-builder.json', 'assets/app.ico'}
    manifests = {
        'package.json': {'name': 'demo'},
        'electron-builder.json': {'productName': 'Demo Desktop',
                                  'appId': 'tr.demo.desktop', 'icon': 'assets/app.ico'},
    }
    data = _identity_from_files('owner/demo', files, manifests.__getitem__)
    assert data['name'] == 'Demo Desktop'
    assert data['app_id'] == 'tr.demo.desktop'
    assert data['icon'] == 'assets/app.ico'

def test_nested_electron_yaml_uses_equivalent_next_display_title(tmp_path):
    files = {
        'package.json': json.dumps({'name': 'ogretmen-asistani', 'dependencies': {'next': '*'}}),
        'desktop/electron-builder.yml': 'productName: OgretmenAsistani\ndirectories:\n  app: desktop/electron\n',
        'desktop/electron/package.json': '{"name":"desktop","version":"1.0.17","main":"main.cjs"}',
        'desktop/electron/main.cjs': 'throw Error("must not run");',
        'app/layout.tsx': 'export const metadata: Metadata = { title: "Öğretmen Asistanı" };',
    }
    archive = tmp_path / 'source.zip'
    with ZipFile(archive, 'w') as z:
        for name, data in files.items():
            z.writestr(name, data)
            target = tmp_path / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(data, encoding='utf-8')
    for source in (tmp_path, archive):
        profile = inspect_profile(str(source), include_icon=True)
        assert profile['name'] == 'Öğretmen Asistanı'
        assert profile['_native_name'] == 'OgretmenAsistani'
        assert profile['technology'] == 'Next.js + Electron'
