import pytest
from delivery_output_engine import verified_delivery_plan, produce_verified_delivery
from tests.security.test_signed_delivery_delta import ctx as original_context


@pytest.fixture
def args(original_context):
    c = original_context
    return dict(raw=c['capability_raw'], signature=c['capability_signature'],
                public_key=c['pinned_public_key'], app_id=c['app_id'],
                base_version=c['base_version'], target_version=c['target_version'],
                old_root=c['old_root'], new_root=c['new_root'],
                installed_updater=c['installed_updater'])


def test_auto_chooses_delta_before_any_exe(args):
    assert verified_delivery_plan('auto', **args) == ('delta',)


def test_explicit_delta_stays_delta(args):
    assert verified_delivery_plan('delta', **args) == ('delta',)


def test_full_patch_selects_both(args):
    assert verified_delivery_plan('full_patch', **args) == ('full', 'delta')


def test_full_does_not_require_previous_install(args):
    args['old_root'] = '/nonexistent'
    assert verified_delivery_plan('full', **args) == ('full',)


def test_auto_falls_back_only_when_full_available(args):
    args['new_root'] = '/nonexistent'
    assert verified_delivery_plan('auto', **args) == ('full',)
    with pytest.raises(ValueError):
        verified_delivery_plan('auto', full_available=False, **args)


def test_forced_delta_never_becomes_full(args):
    args['new_root'] = '/nonexistent'
    with pytest.raises(ValueError):
        verified_delivery_plan('delta', **args)


def test_patch_exe_fail_closed(args):
    with pytest.raises(ValueError, match='Yama EXE'):
        verified_delivery_plan('patch_exe', **args)


def test_full_plus_patch_requires_delta_support(args):
    args['new_root'] = '/nonexistent'
    with pytest.raises(ValueError):
        verified_delivery_plan('full_patch', **args)


def test_delta_only_requires_no_full_builder(original_context):
    result = produce_verified_delivery(('delta',), delta_inputs=original_context)
    assert len(result) == 3 and all(p.exists() for p in result)


def test_full_requires_real_builder(tmp_path):
    with pytest.raises(ValueError, match='üretim yöntemi'):
        produce_verified_delivery(('full',))
    fake = tmp_path / 'fake.txt'
    fake.write_text('not setup')
    with pytest.raises(ValueError, match='geçerli EXE'):
        produce_verified_delivery(('full',), full_builder=lambda:fake)


def test_both_outputs_from_same_plan(original_context, tmp_path):
    full = tmp_path / 'Install.exe'
    full.write_bytes(b'fixture: not a real installer')
    result = produce_verified_delivery(('full','delta'), delta_inputs=original_context,
                                       full_builder=lambda: full)
    assert len(result) == 4 and result[-1] == full


def test_both_cleans_new_delta_if_full_builder_fails(original_context):
    from pathlib import Path
    with pytest.raises(RuntimeError, match='build failed'):
        produce_verified_delivery(('full', 'delta'), delta_inputs=original_context,
            full_builder=lambda: (_ for _ in ()).throw(RuntimeError('build failed')))
    out = Path(original_context['output_dir'])
    assert not list(out.glob('*-delta.*'))


def test_explicit_delta_does_not_call_full_builder(original_context):
    def forbidden():
        raise AssertionError('Full builder must not run')
    result = produce_verified_delivery(('delta',), delta_inputs=original_context,
                                       full_builder=forbidden)
    assert len(result) == 3
