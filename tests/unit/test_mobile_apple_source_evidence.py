import json
import plistlib
from zipfile import ZipFile

import pytest

from source_intelligence import inspect_local_identity, inspect_zip_identity
from source_intelligence_catalog import catalogue
from source_manifest_readers import decode_manifest


@pytest.mark.parametrize('files, name, version, family', [
    ({'pubspec.yaml': 'name: example\nversion: 1.2.3+4\ndependencies:\n  flutter:\n    sdk: flutter\ndev_dependencies:\n  flutter_test:\n    sdk: flutter\nflutter_launcher_icons:\n  image_path: icon.png\n',
      'icon.png': '', 'lib/main.dart': 'throw "not run";',
      'pubspec.lock': 'packages:\n  example:\n    version: 1.0.0',
      'windows/CMakeLists.txt': ''}, 'example', '1.2.3+4', 'flutter'),
    ({'pubspec.yaml': 'name: dart_tool\nversion: 2.3.4\nenvironment:\n  sdk: ">=3.0.0 <4.0.0"\n'}, 'dart_tool', '2.3.4', 'flutter'),
    ({'Package.swift': '// swift-tools-version: 5.9\nlet package = Package(name: "Sample Apple", targets: [.testTarget(name: "Tests")])',
      'Info.plist': plistlib.dumps({'CFBundleDisplayName': 'Sample Apple', 'CFBundleShortVersionString': '3.4.5',
                                   'CFBundleIdentifier': 'org.example.app', 'NSCameraUsageDescription': 'private message'}).decode()},
     'Sample Apple', '3.4.5', 'apple'),
])
def test_new_families_share_local_archive_and_reader_evidence(tmp_path, files, name, version, family):
    project = tmp_path / 'project'
    project.mkdir()
    archive = tmp_path / 'project.zip'
    with ZipFile(archive, 'w') as zipped:
        for path, content in files.items():
            local = project / path
            local.parent.mkdir(parents=True, exist_ok=True)
            local.write_text(content, encoding='utf-8')
            zipped.writestr('wrapper/' + path, content)
    local = inspect_local_identity(project)
    zipped = inspect_zip_identity(archive)
    direct = catalogue(files, lambda path: decode_manifest(path, files[path].encode()))
    assert local['identity']['name'] == zipped['identity']['name'] == name
    assert local['identity']['version'] == zipped['identity']['version'] == version
    assert local['capabilities'] == zipped['capabilities'] == direct
    matrix = direct['family_coverage']
    assert len(matrix['families']) == 14
    assert all(len(record['groups']) == 12 for record in matrix['families'].values())
    assert matrix['families'][family]['detected']
    assert not matrix['families']['games']['detected']
    assert 'private message' not in json.dumps(direct)
    assert not direct['publish_authorized']
    if 'icon.png' in files:
        assert any(item['value'] == 'icon.png' for item in direct['groups']['visuals'])
        assert any(item['value'] == 'example@1.0.0' for item in direct['groups']['dependencies'])


def test_no_cross_component_permission_and_no_secret_values():
    files = {'apps/web/package.json': {'name': 'web', 'dependencies': {'react': '19'}},
             'apps/mobile/pubspec.yaml': 'name: mobile\ndependencies:\n  private:\n    git: https://TOKEN@private/repo\nflutter_launcher_icons:\n  image_path: ../secret.ico',
             'secret.ico': '',
             'Info.plist': plistlib.dumps({'CFBundleName': '$(PRODUCT_NAME)', 'CFBundleIdentifier': '${APP_ID}'}).decode()}
    data = catalogue(files, files.__getitem__)
    assert 'TOKEN' not in str(data)
    assert not any(item['rule'].startswith(('flutter.', 'dart.')) for item in data['groups']['visuals'])
    matrix = data['family_coverage']['families']
    assert not matrix['flutter']['groups']['installer']['evidence_found']
    assert not matrix['javascript']['groups']['installer']['evidence_found']
    assert not matrix['apple']['groups']['identity']['evidence_found']


@pytest.mark.parametrize('raw', ['name: &a example\nother: *a', '!!python/object/apply:os.system ["bad"]',
                                 'a: [' + '[' * 80 + '0' + ']' * 80 + ']'])
def test_malformed_or_executable_yaml_is_not_evidence(raw):
    report = catalogue({'pubspec.yaml': raw}, lambda path: raw)
    assert not any(item['rule'].startswith(('flutter.', 'dart.')) for items in report['groups'].values() for item in items)


def test_github_preview_reads_flutter_metadata_from_same_commit(monkeypatch):
    import github_repository_preview as github

    sha = 'a' * 40
    files = {'pubspec.yaml': b'name: sample_mobile\nversion: 1.2.3\ndependencies:\n  flutter:\n    sdk: flutter'}
    responses = iter(({'full_name': 'owner/mobile', 'default_branch': 'main'}, {'sha': sha},
                      {'tree': [{'path': name, 'type': 'blob'} for name in files]}))
    monkeypatch.setattr(github, '_api', lambda *args, **kwargs: next(responses))
    requests = []

    def read(repository, commit, path):
        assert (repository, commit) == ('owner/mobile', sha)
        requests.append(path)
        return decode_manifest(path, files[path])

    monkeypatch.setattr(github, '_read_manifest', read)
    preview = github.preview_repository('owner/mobile')
    assert preview['name'] == 'sample_mobile'
    assert preview['commit_sha'] == sha
    assert requests == ['pubspec.yaml']
    family = preview['_source_intelligence']['capabilities']['family_coverage']['families']['flutter']
    assert family['groups']['identity']['evidence_found']
