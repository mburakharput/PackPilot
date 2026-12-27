"""r366: arbitrary-depth trusted project artwork remains discoverable."""
from pathlib import Path
import pytest
from project_icon_discovery import discover, icon_candidates, local_icon, select_icon_candidate


def reader(files):
    return lambda n: files[n].encode()


def test_deep_windows_ico_discovered_without_known_folder_name():
    path = 'desktop/packaging/branding/delivery/program.ico'
    assert icon_candidates({path}) == [path]
    assert discover({path}, reader({path: ''})) == path


def test_product_logo_in_arbitrary_nested_folder():
    path = 'custom/theme/media/graphics/logo.webp'
    assert discover({path}, reader({path: ''})) == path


def test_windows_ico_with_project_filename():
    path = 'artwork/release/bitmaps/Kapcatch.ico'
    assert discover({path}, reader({path: ''})) == path


def test_declared_config_wins_over_random_deep_ico():
    files = {'packpilot-package.json': '{"icon":"ui/brand/final.png"}',
             'ui/brand/final.png': '', 'desktop/release/splash.ico': ''}
    assert discover(files, reader(files)) == 'ui/brand/final.png'


def test_extension_and_favicon_not_borrowed_from_app():
    paths = {'extensions/firefox/assets/app.ico', 'node_modules/a/app.ico',
             'desktop/assets/favicon.ico', 'desktop/artwork/app.ico'}
    assert icon_candidates(paths) == ['desktop/artwork/app.ico']


def test_equal_strength_deep_icons_require_selection():
    files = {'windows/brand/main-icon.ico':'', 'windows/release/main-icon.ico':''}
    with pytest.raises(ValueError, match='birden fazla'):
        discover(files, reader(files))


def test_nested_component_only_uses_its_own_icon():
    files = {'desktop/icons/app.ico':'', 'api/icons/app.ico':''}
    assert select_icon_candidate(files, component='desktop') == 'desktop/icons/app.ico'
    assert select_icon_candidate(files, component='api') == 'api/icons/app.ico'
    assert discover(files, reader(files)) is None


def test_safe_local_deep_icon(tmp_path):
    path = tmp_path / 'windows' / 'outfit' / 'branding' / 'program.ico'
    path.parent.mkdir(parents=True)
    path.write_bytes(b'ico-placeholder')
    assert local_icon(tmp_path) == path


def test_original_project_named_png_in_deep_branding_folder():
    path = 'platform/desktop/app/resources/branding/Kapcatch.png'
    assert discover({path}, reader({path: ''})) == path


def test_reject_unsafe_inventory_even_in_branding():
    paths = {'assets/branding/../app.ico', 'assets/branding/https:logo.ico',
             'node_modules/pkg/branding/product.png', 'app/branding/Kapcatch.png'}
    assert icon_candidates(paths) == ['app/branding/Kapcatch.png']
