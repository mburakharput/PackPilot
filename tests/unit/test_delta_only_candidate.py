"""Candidate creation must not invent Setup receipts or publish to GitHub."""
import copy
import pytest

from delivery_delta_release_plan import prepare_delta_only_candidate, recheck_delta_only_candidate
from tests.security.test_signed_delivery_delta import ctx as existing_fixture
from delivery_delta_builder import build_signed_delivery_delta


@pytest.fixture
def bundle(existing_fixture):
    c = existing_fixture
    paths = build_signed_delivery_delta(**c)
    args = dict(assets=paths, app_id=c['app_id'], base_version=c['base_version'],
                target_version=c['target_version'], installed_updater=c['installed_updater'],
                pinned_public_key=c['pinned_public_key'], capability_raw=c['capability_raw'],
                capability_signature=c['capability_signature'])
    return args


def test_prepares_exact_three_signed_files_without_setup(bundle):
    plan = prepare_delta_only_candidate(**bundle)
    assert plan['kind'] == 'delta-only' and plan['publishable'] is False
    assert len(plan['files']) == 3 and all(x['name'].endswith(s) for x,s in zip(plan['files'], ('.zip','.json','.sig')))
    assert recheck_delta_only_candidate(plan, pinned_public_key=bundle['pinned_public_key'],
        installed_updater=bundle['installed_updater'], capability_raw=bundle['capability_raw'],
        capability_signature=bundle['capability_signature']) == plan


def test_rejects_modified_archive(bundle):
    plan = prepare_delta_only_candidate(**bundle)
    bundle['assets'][0].write_bytes(bundle['assets'][0].read_bytes()+b'corrupt')
    with pytest.raises(ValueError):
        recheck_delta_only_candidate(plan, pinned_public_key=bundle['pinned_public_key'],
            installed_updater=bundle['installed_updater'], capability_raw=bundle['capability_raw'],
            capability_signature=bundle['capability_signature'])


def test_rejects_fake_publish_flag(bundle):
    plan = prepare_delta_only_candidate(**bundle)
    plan['publishable'] = True
    with pytest.raises(ValueError, match='geçersiz'):
        recheck_delta_only_candidate(plan, pinned_public_key=bundle['pinned_public_key'],
            installed_updater=bundle['installed_updater'], capability_raw=bundle['capability_raw'],
            capability_signature=bundle['capability_signature'])


def test_rejects_unexpected_extra_asset(bundle):
    with pytest.raises(ValueError, match='üç|gerekli'):
        prepare_delta_only_candidate(**{**bundle, 'assets': [*bundle['assets'], bundle['assets'][0]]})


def test_rejects_wrong_base_version(bundle):
    with pytest.raises(ValueError):
        prepare_delta_only_candidate(**{**bundle, 'base_version': '0.5.0'})


def test_rejects_capability_swap(bundle):
    with pytest.raises(ValueError):
        prepare_delta_only_candidate(**{**bundle, 'capability_raw': b'{}'})


def test_rejects_unsupported_source_proof(bundle):
    with pytest.raises(ValueError):
        prepare_delta_only_candidate(**{**bundle, 'source_evidence': {'kind':'source-guess','digest':'0'*64}})


def test_rejects_changed_candidate_identity(bundle):
    plan = prepare_delta_only_candidate(**bundle)
    plan['version'] = '2.0.0'
    with pytest.raises(ValueError):
        recheck_delta_only_candidate(plan, pinned_public_key=bundle['pinned_public_key'],
            installed_updater=bundle['installed_updater'], capability_raw=bundle['capability_raw'],
            capability_signature=bundle['capability_signature'])
