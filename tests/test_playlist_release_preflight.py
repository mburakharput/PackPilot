import json
from pathlib import Path
from playlist_release_preflight import inspect


def fixture(tmp_path):
    for entry in ('app.py', 'assets/playlist-studio.ico', 'packaging/setup.iss', 'packaging/build_windows.py'):
        p = tmp_path / entry
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text('', encoding='utf-8')
    (tmp_path/'release-config.json').write_text(json.dumps({'version':'4.3.4','repository':'mburakharput/uygulama-guncellemeleri','asset_prefix':'PlaylistStudio','install_scope':'machine'}))
    (tmp_path/'packaging/setup.iss').write_text('AppId=PlaylistStudio.Desktop\nAppVersion={#AppVersion}\nDefaultDirName={autopf}\\PlaylistStudio\nSetupIconFile=..\\assets\\playlist-studio.ico\nSource: "..\\dist\\PlaylistStudio\\*"; DestDir: "{app}"\n')
    (tmp_path/'packaging/build_windows.py').write_text("run(compiler,'/DAppVersion='+version,'packaging/setup.iss')")
    return tmp_path


def test_accepts_valid_contract_without_claiming_real_release(tmp_path):
    result = inspect(fixture(tmp_path))
    assert result['ready_for_local_build_trial']
    assert not result['ready_for_release']
    assert not result['real_windows_tested']


def test_refuses_changed_installer_identity(tmp_path):
    root = fixture(tmp_path)
    p = root/'packaging/setup.iss'
    p.write_text(p.read_text().replace('PlaylistStudio.Desktop','PlaylistStudio.Other'))
    assert any('AppId' in issue for issue in inspect(root)['issues'])


def test_refuses_wrong_release_repository(tmp_path):
    root = fixture(tmp_path)
    p = root/'release-config.json'
    d=json.loads(p.read_text()); d['repository']='someone/other';p.write_text(json.dumps(d))
    assert any('deposu' in i for i in inspect(root)['issues'])


def test_blocks_missing_build_files(tmp_path):
    result = inspect(tmp_path)
    assert result['missing']
    assert result['issues']
