"""Desktop icon priority is derived from source declarations, not app names."""
from github_logo_cache import choose_icon
from tests.helpers.legacy_card_expectations import legacy_card
from source_manifest_profile import declared_profile


def test_windows_native_named_ico_beats_web_favicon():
    paths = {'build/rundows.ico', 'web/public/favicon.ico', 'docs/logo.png'}
    assert choose_icon(paths) == 'build/rundows.ico'


def test_electron_win_icon_beats_web_art_for_mixed_stack():
    paths = {'package.json', 'desktop/assets/app.ico', 'public/favicon.ico'}
    metadata = {'package.json': {'name': 'teacher', 'devDependencies': {'electron': '1', 'next': '1'},
                                 'build': {'productName': 'Öğretmen Asistanı',
                                           'win': {'icon': 'desktop/assets/app.ico'}}}}
    facts = legacy_card('owner/teacher', paths, lambda k: metadata.get(k, {}))
    assert facts['icon'] == 'desktop/assets/app.ico'
    assert facts['name'] == 'Öğretmen Asistanı'
    assert declared_profile(paths, lambda k: metadata.get(k, {}))['icon'] == 'desktop/assets/app.ico'


def test_explicit_source_hint_beats_generic_logo():
    paths = {'assets/logo.png', 'build/custom-identity.ico'}
    assert choose_icon(paths, preferred='build/custom-identity.ico') == 'build/custom-identity.ico'


def test_unrelated_path_is_not_accepted_as_source_hint():
    assert choose_icon({'assets/app.ico'}, preferred='../bad.ico') == 'assets/app.ico'
