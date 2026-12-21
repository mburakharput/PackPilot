"""r130: standalone source profile & source-owned Inno publisher binding."""
import ast
import hashlib
from pathlib import Path
from types import SimpleNamespace
import pytest
from source_windows_recipe import discover, retarget_release, retarget_identity

ROOT=Path(__file__).resolve().parents[1]
GUI=(ROOT/'src/ui/package_customization_panel.py').read_text('utf8')
GENERIC=(ROOT/'src/packaging/generic_exe.py').read_text('utf8')


def _source_identity_functions():
    """Extract pure widget-free functions without importing unavailable Qt."""
    tree=ast.parse(GUI)
    funcs=[node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in ('_app_id','load','save')]
    module=ast.Module(body=funcs, type_ignores=[])
    mod={'Path':Path,'hashlib':hashlib}
    from package_customization_rules import merged_preferences
    mod.update({'merged_preferences':merged_preferences,'DEFAULTS':__import__('package_customization_rules').DEFAULTS})
    exec(compile(ast.fix_missing_locations(module),str(ROOT/'src/ui/package_customization_panel.py'),'exec'),mod)
    return mod


def test_standalone_local_zip_is_a_stable_application_key(tmp_path):
    api=_source_identity_functions()
    source=tmp_path/'Sample Project.zip';source.write_bytes(b'example')
    config={}
    host=SimpleNamespace(
        _expert_profile_context=lambda: ('','computer',str(source)),
        selected_application_id=lambda:None, config=config,
        _save_config=lambda:None)
    key=api['_app_id'](host)
    assert key.startswith('source-') and len(key)==71
    assert str(source) not in key
    values={'version':'0.4.0','publisher':'mburakharput','name':'Kapcatch'}
    api['save'](host,values)
    assert api['load'](host)['publisher']=='mburakharput'
    assert api['load'](host)['version']=='0.4.0'
    assert key==api['_app_id'](host)
    source.unlink()
    assert api['_app_id'](host)==''


def test_catalog_identity_keeps_original_key(tmp_path):
    api=_source_identity_functions()
    source=tmp_path/'src';source.mkdir()
    host=SimpleNamespace(_expert_profile_context=lambda: ('kapcatch','computer',str(source)),selected_application_id=lambda: 'kapcatch')
    assert api['_app_id'](host)=='kapcatch'


def _installer(tmp_path):
    root=tmp_path/'project'; installer=root/'installer';installer.mkdir(parents=True)
    (installer/'build-windows.ps1').write_text('Write-Output "Build"',encoding='utf8')
    (installer/'Example.iss').write_text(
        '#define Product "Old App"\n'
        '[Setup]\nAppName={#Product}\nAppPublisher=Old Company\n'
        'AppVersion=1.2.4\nAppId={{7B3EA4F8-B6B6-45D5-AB29-9DE4F1E26518}\n'
        'AppVerName=Old App 1.2.4\nDefaultGroupName=Old App\n'
        'UninstallDisplayName=Old App\nVersionInfoCompany=Old Company\n'
        'OutputDir=..\\release\nOutputBaseFilename=Old-1.2.4\n',encoding='utf8')
    return root


def test_user_version_name_and_publisher_reach_inno_setup(tmp_path):
    original=_installer(tmp_path)
    from shutil import copytree
    copied=tmp_path/'copy';copytree(original,copied)
    untouched=(original/'installer/Example.iss').read_bytes()
    plan=discover(copied)
    plan,env=retarget_release(copied,plan,'3.6',{})
    plan=retarget_identity(copied,plan,'New App','mburakharput',env)
    assert (plan['version'],plan['name'],plan['publisher'])==('3.6','New App','mburakharput')
    assert plan['artifact']=='release/Old-3.6.exe'
    text=(copied/'installer/Example.iss').read_text()
    for item in ('AppName=New App','AppPublisher=mburakharput','AppVersion=3.6',
                 'UninstallDisplayName=New App','DefaultGroupName=New App',
                 'VersionInfoCompany=mburakharput','AppVerName=New App 3.6'):
        assert item in text
    assert (original/'installer/Example.iss').read_bytes()==untouched
    assert plan['app_id']=='7B3EA4F8-B6B6-45D5-AB29-9DE4F1E26518'


def test_invalid_identity_fails_closed_without_source_modification(tmp_path):
    source=_installer(tmp_path);plan=discover(source)
    original=(source/'installer/Example.iss').read_bytes()
    with pytest.raises(ValueError,match='Yayıncı'):
        retarget_identity(source,plan,'New App','evil\n[Run]',{})
    assert (source/'installer/Example.iss').read_bytes()==original


def test_generic_pipeline_does_not_reimpose_source_publisher():
    assert "args.publisher = args.publisher or custom_recipe['publisher']" in GENERIC
    assert 'custom_recipe = retarget_identity(' in GENERIC
    assert "args.name = package_name(args.name or custom_recipe['name'])" in GENERIC
    assert 'synchronize_package_identity(host, saved_values)' in GUI
    confirmation = (ROOT / 'src/packaging/expert_profile_confirmation.py').read_text('utf8')
    assert 'host._edit_expert_profile(key, value)' in confirmation


def test_saved_identity_is_restored_after_read_only_source_inspection():
    main=(ROOT/'src/packaging/expert_profile_actions.py').read_text('utf8')
    assert "saved_identity = saved_profiles.get(key, {})" in main
    from expert_profile_state import inspected_profile
    _, values = inspected_profile({'name': 'Source', 'publisher': 'Original'},
                                  ('app', 'computer', '/source'),
                                  {'name': 'Explicit'},
                                  {'name': 'Saved', 'publisher': 'Saved Publisher'})
    assert values['name'] == 'Explicit'
    assert values['publisher'] == 'Saved Publisher'
