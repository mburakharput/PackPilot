from pathlib import Path
import pytest
from source_icon_preference import (save_icon, chosen_icon, build_icon_path, preference_key)

CTX = ('kapcatch-app', 'github', 'mburakharput/Kapcatch')
SNAP = {'icon_candidates': ['desktop/assets/app.ico', 'desktop/assets/logo.png'],
        'icon_ambiguous': True}


def test_user_choice_survives_config_roundtrip_and_beats_auto_guess():
    state = {}
    save_icon(state, CTX, None, SNAP, 'desktop/assets/app.ico')
    assert chosen_icon(state, CTX, None, SNAP) == 'desktop/assets/app.ico'
    assert build_icon_path(state, CTX, None, SNAP, None) == 'desktop/assets/app.ico'


def test_choice_not_used_for_other_app_or_component():
    state = {}
    save_icon(state, CTX, None, SNAP, 'desktop/assets/app.ico')
    assert chosen_icon(state, ('other', *CTX[1:]), None, SNAP) is None
    assert chosen_icon(state, CTX, 'apps/other', SNAP) is None


def test_changed_source_inventory_invalidates_choice():
    state = {}
    save_icon(state, CTX, None, SNAP, 'desktop/assets/app.ico')
    assert build_icon_path(state, CTX, None, {'icon_candidates': ['assets/new.ico']}, None) is None


def test_invalid_path_never_persisted():
    state = {}
    with pytest.raises(ValueError):
        save_icon(state, CTX, None, SNAP, '../../untrusted.ico')
    assert not state


def test_explicit_clear_and_unsupported_build_format():
    state = {}
    alt = {'icon_candidates': ['assets/logo.webp']}
    save_icon(state, CTX, None, alt, 'assets/logo.webp')
    with pytest.raises(ValueError, match='ICO, PNG veya SVG'):
        build_icon_path(state, CTX, None, alt, None)
    save_icon(state, CTX, None, alt, None)
    assert chosen_icon(state, CTX, None, alt) is None
