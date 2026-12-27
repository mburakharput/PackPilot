import json
import pytest
from project_icon_discovery import discover


def reader(files):
    return lambda name: files[name].encode()


@pytest.mark.parametrize('files,expected',[
 ({'App.csproj':'<Project><PropertyGroup><ApplicationIcon>assets/icon.ico</ApplicationIcon></PropertyGroup></Project>','assets/icon.ico':''},'assets/icon.ico'),
 ({'src/app.rc':'IDI_APP ICON "app.ico"','src/app.ico':''},'src/app.ico'),
 ({'package.json':json.dumps({'build':{'win':{'icon':'brand.png'},'directories':{'buildResources':'art'}}}),'art/brand.png':''},'art/brand.png'),
 ({'src/main/resources/icon.png':''},'src/main/resources/icon.png'),
 ({'pilotage-package.json':'{"icon":"branding/custom.svg"}','branding/custom.svg':'','icon.ico':''},'branding/custom.svg'),
 ({'manifest.json':'{"icons":{"16":"icons/mini.png","128":"icons/main.png"}}','icons/mini.png':'','icons/main.png':''},'icons/main.png'),
 ({'src-tauri/tauri.conf.json':'{"bundle":{"icon":["icons/logo.ico"]}}','src-tauri/icons/logo.ico':''},'src-tauri/icons/logo.ico'),
])
def test_declared_project_icons_across_technologies(files,expected):
    assert discover(files,reader(files))==expected


def test_unrelated_extension_and_framework_icons_are_not_application_icons():
    files={'extensions/addon/icon.ico':'','app/favicon.ico':'','node_modules/pkg/icon.png':''}
    assert discover(files,reader(files)) is None


def test_ambiguous_native_icons_need_explicit_choice():
    files={'a.rc':'A ICON "a.ico"\nB ICON "b.ico"','a.ico':'','b.ico':''}
    with pytest.raises(ValueError,match='Birden fazla'):
        discover(files,reader(files))


def test_svg_logo_candidate_in_public_and_src_assets():
    assert discover({'public/logo.svg'}, reader({'public/logo.svg': ''})) == 'public/logo.svg'
    assert discover({'src/assets/brand.svg'}, reader({'src/assets/brand.svg': ''})) == 'src/assets/brand.svg'


def test_multi_component_icons_do_not_cross_owner():
    from project_icon_discovery import discover_component
    files = {'desktop/package.json': '{"build":{"win":{"icon":"assets/app.svg"}}}',
             'desktop/assets/app.svg': '', 'api/assets/logo.svg': '',
             'extensions/icon.svg': ''}
    assert discover_component(files, reader(files), 'desktop') == 'desktop/assets/app.svg'
    assert discover_component(files, reader(files), 'api') == 'api/assets/logo.svg'
    assert discover(files, reader(files)) is None


def test_multiple_logo_candidates_choose_product_icon_by_priority():
    # An authored icon is more likely to be app artwork than generic branding.
    files = {'assets/logo.svg': '', 'public/icon.svg': ''}
    assert discover(files, reader(files)) == 'public/icon.svg'


def test_equal_strength_logo_candidates_still_require_explicit_selection():
    files = {'assets/icon.svg': '', 'public/icon.svg': ''}
    with pytest.raises(ValueError, match='birden fazla'):
        discover(files, reader(files))


def test_png_ico_same_identity_prefers_ico():
    files = {'assets/logo.png': '', 'assets/logo.ico': '', 'assets/logo.svg': ''}
    assert discover(files, reader(files)) == 'assets/logo.ico'


def test_icon_candidate_rejects_linklike_paths_and_nonproduct_assets():
    from project_icon_discovery import icon_candidates
    paths = {'../logo.svg', 'extensions/icon.svg', 'node_modules/x/logo.svg',
             'assets/icon.svg', 'src/assets/../logo.svg', 'https://x/logo.svg'}
    assert icon_candidates(paths) == ['assets/icon.svg']


def test_local_icon_can_target_a_component_safely(tmp_path):
    from project_icon_discovery import local_icon
    for name in ('desktop/public/logo.svg', 'api/assets/logo.svg'):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
    assert local_icon(tmp_path, component='desktop') == tmp_path / 'desktop/public/logo.svg'
    assert local_icon(tmp_path, component='api') == tmp_path / 'api/assets/logo.svg'
    assert local_icon(tmp_path) is None
