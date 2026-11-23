"""r235: declared icon conflicts must remain explicit and safe."""
import pytest
from project_icon_discovery import discover, local_icon


def reader(files):
    return lambda name: files[name].encode('utf-8')


def test_two_installers_disagree_even_with_heuristic_icon():
    files = {
        'one.iss': '[Setup]\nAppName=One\nSetupIconFile=assets/first.ico',
        'two.iss': '[Setup]\nAppName=Two\nSetupIconFile=assets/second.ico',
        'assets/first.ico': '', 'assets/second.ico': '', 'assets/icon.ico': '',
    }
    with pytest.raises(ValueError, match='çelişen'):
        discover(files, reader(files))


def test_identical_installers_do_not_conflict():
    files = {'one.iss':'[Setup]\nAppName=One\nSetupIconFile=assets/app.ico',
             'two.iss':'[Setup]\nAppName=One\nSetupIconFile=assets/app.ico',
             'assets/app.ico':''}
    assert discover(files,reader(files)) == 'assets/app.ico'


def test_two_specs_disagree():
    files = {'one.spec':"exe = EXE(name='One', icon='assets/one.ico')",
             'two.spec':"exe = EXE(name='Two', icon='assets/two.ico')",
             'assets/one.ico':'', 'assets/two.ico':''}
    with pytest.raises(ValueError,match='çelişen'):
        discover(files,reader(files))


def test_malformed_rc_does_not_hide_valid_csproj():
    files={'bad.rc':'\\udcff',
           'App.csproj':'<Project><PropertyGroup><ApplicationIcon>assets/app.ico</ApplicationIcon></PropertyGroup></Project>',
           'assets/app.ico':''}
    assert discover(files,reader(files)) == 'assets/app.ico'


def test_unrelated_virtual_environment_icon_is_ignored(tmp_path):
    (tmp_path/'.venv'/'assets').mkdir(parents=True)
    (tmp_path/'.venv'/'assets'/'icon.ico').write_bytes(b'fake')
    (tmp_path/'assets').mkdir()
    (tmp_path/'assets'/'app.ico').write_bytes(b'fake')
    assert local_icon(tmp_path) == tmp_path/'assets'/'app.ico'


def test_manifest_non_numeric_size_does_not_break_discovery():
    files={'manifest.json':'{"icons":{"not-a-size":"icons/bad.png","128":"icons/good.png"}}',
           'icons/good.png':'', 'icons/bad.png':''}
    assert discover(files,reader(files))=='icons/good.png'


def test_component_manifest_icon_beats_heuristic():
    from source_intelligence import inspect_component_identity
    files={'desktop/package.json':'{"name":"desktop","build":{"win":{"icon":"branding/custom.ico"}}}',
           'desktop/branding/custom.ico':'', 'desktop/assets/icon.ico':''}
    profile=inspect_component_identity(files,reader(files),'desktop')
    assert profile['icon_candidate']=='desktop/branding/custom.ico'
    assert profile['icon_ambiguous'] is False


def test_component_explicit_installer_conflict_stays_ambiguous():
    from source_intelligence import inspect_component_identity
    files={'desktop/one.iss':'[Setup]\nAppName=One\nSetupIconFile=assets/a.ico',
           'desktop/two.iss':'[Setup]\nAppName=Two\nSetupIconFile=assets/b.ico',
           'desktop/assets/a.ico':'','desktop/assets/b.ico':'','desktop/assets/icon.ico':''}
    profile=inspect_component_identity(files,reader(files),'desktop')
    assert profile['icon_candidate'] is None
    assert profile['icon_ambiguous'] is True
