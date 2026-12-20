"""Shared five-mode delivery decision and fail-closed current backend contract."""
import pytest
from delivery_mode_policy import (LABELS, choose_delivery, current_generic_capabilities,
                                  saved_mode, store_mode)


def test_five_exact_modes_default_auto():
    assert [code for _, code in LABELS] == ['auto', 'portable_exe', 'delta', 'patch_exe', 'full', 'full_patch']
    assert saved_mode({}) == 'auto'
    assert choose_delivery('auto', current_generic_capabilities()) == ('full',)
    assert choose_delivery('portable_exe', current_generic_capabilities()) == ('portable_exe',)


@pytest.mark.parametrize('mode', ['delta', 'patch_exe', 'full_patch'])
def test_unavailable_patch_is_rejected_not_silently_replaced(mode):
    with pytest.raises(ValueError):
        choose_delivery(mode, current_generic_capabilities())


def test_auto_prefers_verified_delta_then_patch_then_full():
    assert choose_delivery('auto', {'full': True, 'delta': True, 'patch_exe': True}) == ('delta',)
    assert choose_delivery('auto', {'full': True, 'delta': False, 'patch_exe': True}) == ('patch_exe',)
    assert choose_delivery('auto', {'full': True, 'delta': False, 'patch_exe': False}) == ('full',)


def test_full_patch_produces_two_assets_only_with_verified_patch():
    assert choose_delivery('full_patch', {'full': True, 'delta': True, 'patch_exe': True}) == ('full', 'delta')
    assert choose_delivery('full_patch', {'full': True, 'delta': False, 'patch_exe': True}) == ('full', 'patch_exe')


def test_explicit_choice_is_respected():
    available = {'full': True, 'delta': True, 'patch_exe': True}
    assert choose_delivery('delta', available) == ('delta',)
    assert choose_delivery('patch_exe', available) == ('patch_exe',)
    assert choose_delivery('full', available) == ('full',)


def test_missing_or_forged_capability_fails_closed():
    for evidence in ({}, {'full': True, 'delta': True},
                     {'full': 1, 'delta': False, 'patch_exe': False},
                     {'full': True, 'delta': True, 'patch_exe': False, 'other': True}):
        with pytest.raises(ValueError):
            choose_delivery('auto', evidence)
    with pytest.raises(ValueError):
        choose_delivery('other', {'full': True, 'delta': True, 'patch_exe': True})


def test_app_mode_overrides_global_without_leaking():
    config = {}
    store_mode(config, 'patch_exe')
    store_mode(config, 'delta', 'app-a')
    assert saved_mode(config, 'app-a') == 'delta'
    assert saved_mode(config, 'app-b') == 'patch_exe'
    assert saved_mode(config) == 'patch_exe'
    with pytest.raises(ValueError):
        store_mode(config, 'unknown')


def test_none_supported_fails():
    with pytest.raises(ValueError):
        choose_delivery('auto', {'full': False, 'delta': False, 'patch_exe': False})
