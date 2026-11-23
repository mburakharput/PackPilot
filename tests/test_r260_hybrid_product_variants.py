"""Multi-technology product ownership is independent of the source adapter."""
import json
from pathlib import Path
from zipfile import ZipFile

from source_product_variants import product_variants, select_product_icon
from source_manifest_readers import decode_manifest
from source_profile_pipeline import resolve_card_profile


def reader(files):
    def read(path):
        value = files[path]
        return decode_manifest(path, value.encode() if isinstance(value, str) else value)
    return read


def test_dotnet_desktop_and_web_frontend_reject_unowned_web_icon():
    files = {
        'package.json': json.dumps({'name': 'dashboard', 'dependencies': {'next': '15'}}),
        'public/icon.png': b'web icon',
        'desktop/App.csproj': '<Project><PropertyGroup><ApplicationIcon>assets/product.ico</ApplicationIcon></PropertyGroup></Project>',
        'desktop/assets/product.ico': b'ico',
    }
    value, variants, ambiguous = select_product_icon(files, reader(files))
    assert value == 'desktop/assets/product.ico'
    assert not ambiguous
    assert {'dotnet', 'web'} <= {v['kind'] for v in variants}
    assert resolve_card_profile(files, reader(files))['icon'] == value


def test_competing_desktop_variants_cannot_borrow_each_others_artwork():
    files = {
        'package.json': json.dumps({'dependencies': {'next': '15'}}),
        'desktop-one/App.csproj': '<Project><PropertyGroup><ApplicationIcon>assets/one.ico</ApplicationIcon></PropertyGroup></Project>',
        'desktop-one/assets/one.ico': b'a',
        'desktop-two/App.csproj': '<Project><PropertyGroup><ApplicationIcon>assets/two.ico</ApplicationIcon></PropertyGroup></Project>',
        'desktop-two/assets/two.ico': b'b',
        'public/icon.png': b'w',
    }
    selected, _, ambiguous = select_product_icon(files, reader(files))
    assert selected == '' and ambiguous
    assert resolve_card_profile(files, reader(files))['icon'] == ''


def test_mixed_dotnet_inno_same_owner_not_two_products():
    files = {
        'package.json': json.dumps({'dependencies': {'next': '15'}}),
        'desktop/App.csproj': '<Project><PropertyGroup><ApplicationIcon>assets/app.ico</ApplicationIcon></PropertyGroup></Project>',
        'desktop/assets/app.ico': b'ico',
        'desktop/installer/setup.iss': '[Setup]\nAppName=Desktop\nSetupIconFile=../assets/app.ico',
    }
    selected, variants, ambiguous = select_product_icon(files, reader(files))
    assert not ambiguous
    assert selected == 'desktop/assets/app.ico'
    assert 'windows-installer' in {v['kind'] for v in variants}


def test_variants_stable_independent_of_file_listing_order():
    files = {'package.json': json.dumps({'dependencies': {'next': '15'}}),
             'desktop/App.csproj': '<Project><PropertyGroup><ApplicationIcon>icon.ico</ApplicationIcon></PropertyGroup></Project>',
             'desktop/icon.ico': b'i'}
    asc = product_variants(list(files), reader(files))
    desc = product_variants(list(reversed(list(files))), reader(files))
    assert asc == desc


def test_dotnet_hybrid_icon_parity_folder_zip_github(tmp_path, monkeypatch):
    from expert_project_profile import inspect_profile
    from tests.test_r255_unified_card_adapters import _github
    files = {
        'package.json': json.dumps({'name':'web', 'dependencies':{'next':'15'}}),
        'public/icon.png': b'web-icon',
        'desktop/App.csproj': '<Project><PropertyGroup><Product>Desktop</Product><Version>3.2.1</Version><ApplicationIcon>assets/app.ico</ApplicationIcon></PropertyGroup></Project>',
        'desktop/assets/app.ico': b'\x00\x00\x01\x00'+b'\0'*24,
    }
    folder = tmp_path / 'source'; folder.mkdir()
    archive = tmp_path / 'source.zip'
    with ZipFile(archive, 'w') as z:
        for name, value in files.items():
            data = value.encode() if isinstance(value, str) else value
            target = folder / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            z.writestr(name, data)
    _github(monkeypatch, files)
    profiles = (inspect_profile(str(folder)), inspect_profile(str(archive)),
                inspect_profile('test/product', mode='github'))
    assert Path(profiles[0]['icon']).resolve() == (folder/'desktop/assets/app.ico').resolve()
    assert profiles[1]['icon'] == profiles[2]['icon'] == 'desktop/assets/app.ico'


def test_tauri_desktop_and_web_assets_choose_declared_tauri_bundle_icon():
    files = {
        'package.json': json.dumps({'name':'frontend','dependencies':{'vite':'6'}}),
        'public/logo.png': b'web',
        'src-tauri/tauri.conf.json': json.dumps({'bundle':{'icon':['icons/desktop.ico']}}),
        'src-tauri/icons/desktop.ico': b'ico',
    }
    selected, variants, ambiguous = select_product_icon(files, reader(files))
    assert selected == 'src-tauri/icons/desktop.ico'
    assert not ambiguous
    assert 'tauri' in {v['kind'] for v in variants}


def test_extension_and_web_frontend_use_extension_owned_declared_icon():
    files = {
        'package.json': json.dumps({'dependencies':{'next':'15'}}),
        'public/icon.png': b'web',
        'extension/manifest.json': json.dumps({'manifest_version':3, 'name':'Extension',
                                                'icons':{'128':'icons/extension.png'}}),
        'extension/icons/extension.png': b'icon',
    }
    selected, variants, ambiguous = select_product_icon(files, reader(files))
    assert selected == 'extension/icons/extension.png'
    assert not ambiguous
    assert 'browser-extension' in {v['kind'] for v in variants}
