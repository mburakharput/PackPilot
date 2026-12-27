import json
from zipfile import ZipFile

import pytest

from source_intelligence import inspect_local_identity, inspect_zip_identity, inspect_identity
from source_intelligence_catalog import catalogue
from source_manifest_readers import decode_manifest
from expert_project_profile import inspect_profile

SAMPLES = [
    ('Godot', {
        'project.godot': 'config_version=5\n[application]\nconfig/name="River Game"\nconfig/version="1.2.3"\nconfig/icon="res://icon.svg"\nrun/main_scene="res://main.tscn"\n',
        'icon.svg': '', 'main.tscn': '',
        'export_presets.cfg': '[preset.0]\nplatform="Windows Desktop"\nexport_path="release/River.exe"\n[preset.0.options]\ncodesign/enable=true\ncodesign/password="do-not-leak"\n',
    }, 'River Game'),
    ('Unreal Engine', {
        'Example.uproject': '{"FileVersion":3,"EngineAssociation":"5.4","Modules":[{"Name":"Game","Type":"Runtime"}]}',
        'Config/DefaultGame.ini': '[/Script/EngineSettings.GeneralProjectSettings]\nProjectName=River Game\nProjectVersion=1.2.3\nCompanyName=Example Studio\nProjectID=123\n',
    }, 'River Game'),
    ('Unity', {
        'ProjectSettings/ProjectSettings.asset': '%YAML 1.1\n%TAG !u! tag:unity3d.com,2011:\n--- !u!129 &1\nPlayerSettings:\n  productName: River Game\n  companyName: Example Studio\n  bundleVersion: 1.2.3\n  applicationIdentifier:\n    Standalone: org.example.game\n  AndroidKeystorePass: do-not-leak\n',
        'ProjectSettings/ProjectVersion.txt': 'm_EditorVersion: 6000.0.1f1\n',
        'Packages/manifest.json': '{"dependencies":{"com.unity.test-framework":"1.1.33","private":"https://SECRET@repo/"}}',
    }, 'River Game'),
    ('GameMaker', {
        'Example.yyp': '{"$GMProject":"","%Name":"technical-name","resourceType":"GMProject","MetaData":{"IDEVersion":"2024.0"},}',
        'options/windows/options_windows.yy': '{"resourceType":"GMWindowsOptions","option_windows_display_name":"River Game",'
                                             '"option_windows_company_info":"Example Studio","option_windows_version":"1.2.3",'
                                             '"option_windows_icon":"icon.ico", "option_windows_executable_name":"River.exe",}',
        'icon.ico': '',
    }, 'River Game'),
]


@pytest.mark.parametrize('engine, files, product', SAMPLES)
def test_game_engines_use_same_sourced_metadata_for_folder_and_zip(tmp_path, engine, files, product):
    root = tmp_path / 'source'
    root.mkdir()
    archive = tmp_path / 'source.zip'
    with ZipFile(archive, 'w') as zipped:
        for name, content in files.items():
            local = root / name
            local.parent.mkdir(exist_ok=True, parents=True)
            local.write_text(content, encoding='utf-8')
            zipped.writestr('wrapped/' + name, content)
    folder = inspect_local_identity(root)
    zipped = inspect_zip_identity(archive)
    assert folder['identity']['name'] == zipped['identity']['name'] == product
    assert folder['identity']['version'] == zipped['identity']['version'] == '1.2.3'
    assert folder['technology'] == zipped['technology'] == engine
    assert folder['capabilities'] == zipped['capabilities']
    for profile in (inspect_profile(root), inspect_profile(archive)):
        assert profile['name'] == product
        assert profile['version'] == '1.2.3'
        assert profile['technology'] == engine
    assert folder['capabilities']['routing']['deep_readers_invoked'] == ['games']
    reports = folder['capabilities']['family_coverage']['game_subtechnologies']
    assert all(len(item['groups']) == 12 for item in reports.values())
    assert reports[engine]['groups']['identity']['evidence_found']
    assert all(not record['detected'] for name, record in reports.items() if name != engine)
    assert not reports[engine]['groups']['installer']['evidence_found']
    assert 'do-not-leak' not in str(folder)
    assert 'SECRET' not in str(folder)


def test_mixed_engines_do_not_borrow_names_or_export_presets():
    files = {'web/package.json': '{"name":"web","dependencies":{"react":"19"}}',
             'game/project.godot': '[application]\nconfig/name="Game One"\n',
             'game/export_presets.cfg': '[preset.0]\nplatform="Windows Desktop"\nexport_path="game.exe"',
             'unrelated/Other.uproject': '{"FileVersion":3}'}
    report = inspect_identity(files, lambda name: decode_manifest(name, files[name].encode()))
    engines = report['capabilities']['family_coverage']['game_subtechnologies']
    assert engines['Godot']['groups']['build']['evidence_found']
    assert not engines['Unreal Engine']['groups']['build']['evidence_found']
    assert not engines['Unity']['detected']


@pytest.mark.parametrize('path, content', [
    ('project.godot', '[application]\nconfig/name=load("secret")\nconfig/icon="../secret.ico"'),
    ('project.godot', '[application]\nconfig/name="One"\nconfig/name="Two"'),
    ('Other.uproject', '{"FileVersion": false}'),
    ('Other.yyp', '{"resourceType":"GMSprite","name":"Wrong"}'),
    ('ProjectSettings/ProjectSettings.asset', '!!python/object/apply:os.system ["bad"]'),
    ('ProjectSettings/ProjectSettings.asset', 'PlayerSettings: &a {productName: Bad}\nother: *a'),
])
def test_malformed_or_dynamic_games_have_no_verified_name(path, content):
    result = inspect_identity([path, 'secret.ico'], lambda name: decode_manifest(name, content.encode()))
    assert not result['identity'].get('name')
    assert not result['execution_authorized']


@pytest.mark.parametrize('engine, files, product', SAMPLES)
def test_github_game_preview_matches_source_identity(monkeypatch, engine, files, product):
    import github_repository_preview as github

    sha = 'b' * 40
    responses = iter(({'full_name': 'owner/game', 'default_branch': 'main'},
                      {'sha': sha}, {'tree': [{'path': name, 'type': 'blob'} for name in files]}))
    monkeypatch.setattr(github, '_api', lambda *args, **kwargs: next(responses))
    requests = []

    def read(repository, commit, name):
        assert (repository, commit) == ('owner/game', sha)
        requests.append(name)
        return decode_manifest(name, files[name].encode())

    monkeypatch.setattr(github, '_read_manifest', read)
    preview = github.preview_repository('owner/game')
    assert preview['name'] == product
    assert preview['version'] == '1.2.3'
    assert preview['technology'] == engine
    assert len(requests) == len(set(requests))
