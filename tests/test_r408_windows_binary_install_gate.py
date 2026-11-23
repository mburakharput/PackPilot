"""r408: inspection does not secretly turn validation into installation."""
import os
import pytest
from windows_binary_patch_install_gate import decide_install_acceptance, inspect_live_install_barriers, _REQUIRED


def evidence():
    return {key: True for key in _REQUIRED}


def test_even_all_green_frontend_flags_never_override_signed_install_denial():
    result = decide_install_acceptance(candidate={'installation_enabled': False}, evidence=evidence())
    assert result['status'] == 'blocked'
    assert result['installation_enabled'] is False
    assert result['windows_live_install_accepted'] is False
    assert result['missing_acceptance'] == []


def test_missing_required_acceptance_remains_explicit():
    e = evidence()
    e['real_application_health_protocol_verified'] = False
    e['updater_authenticode_verified'] = False
    result = decide_install_acceptance(candidate={'installation_enabled': False}, evidence=e)
    assert result['missing_acceptance'] == ['real_application_health_protocol_verified', 'updater_authenticode_verified']


@pytest.mark.parametrize('candidate', [{}, {'installation_enabled': True},
                                       {'installation_enabled': None}, {'installation_enabled': 0}])
def test_unknown_or_untrusted_install_contract_rejected(candidate):
    with pytest.raises(ValueError, match='sözleşmesi'):
        decide_install_acceptance(candidate=candidate, evidence=evidence())


@pytest.mark.parametrize('e', [{}, {'operator_approved': True},
                               {k: 1 for k in _REQUIRED},
                               {**evidence(), 'unrecognized': True}])
def test_incomplete_or_non_boolean_evidence_rejected(e):
    with pytest.raises(ValueError, match='kanıtları'):
        decide_install_acceptance(candidate={'installation_enabled': False}, evidence=e)


def test_no_posix_emulation_of_windows_install_inspection(tmp_path):
    if os.name == 'nt':
        pytest.skip('Gerçek Windows kabul paketi gerektirir')
    with pytest.raises(OSError, match='Windows'):
        inspect_live_install_barriers(archive=b'', manifest=b'', signature=b'',
            pinned_public_key=tmp_path / 'missing.pem', installed_root=tmp_path)
