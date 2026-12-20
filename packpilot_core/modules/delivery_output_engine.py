"""Shared five-mode execution plan for supported third-party deliveries.

No GUI-specific policy. Only evidence from delivery_evidence may enable delta.
The generic Windows backend cannot yet make signed patch EXEs. Caller supplies
its existing verified full-Setup builder as a callback, never a fabricated EXE.
"""
from pathlib import Path

from delivery_delta_builder import build_signed_delivery_delta, verify_signed_delivery_delta
from delivery_evidence import verified_delivery_capabilities
from delivery_mode_policy import check_mode, choose_delivery
from build_contracts import BuildContract, resolve_contract, validate_contract_record
from secure_update import no_links


def verified_delivery_plan(mode, *, raw=None, signature=None, public_key=None, app_id=None,
                           base_version=None, target_version=None, old_root=None, new_root=None,
                           installed_updater=None, full_available=True, portable_available=True):
    """Calculate exact deliverables before compilation, without any side effect."""
    check_mode(mode)
    if mode == 'portable_exe':
        return choose_delivery(mode, {'full': False, 'delta': False, 'patch_exe': False,
                                      'portable_exe': bool(portable_available)})
    if mode == 'full':
        return choose_delivery(mode, {'full': bool(full_available), 'delta': False, 'patch_exe': False})
    # For AUTO or FULL_PATCH, unavailable delta is a normal full fallback only
    # when the *existing* full-Setup backend really is available.
    try:
        evidence = verified_delivery_capabilities(
            raw=raw, signature=signature, public_key=public_key, app_id=app_id,
            base_version=base_version, target_version=target_version,
            old_root=old_root, new_root=new_root,
            installed_updater=installed_updater, full_available=full_available)
    except (ValueError, OSError):
        if mode == 'auto' and full_available:
            return ('full',)
        raise
    return choose_delivery(mode, evidence)


def produce_verified_delivery(plan, *, delta_inputs=None, full_builder=None, portable_builder=None):
    """Run previously checked plan: no implicit fallback if a selected step fails.

    The full_builder callback is the existing validated build pipeline, and must
    return a verifiable on-disk Setup path. The portable_builder callback returns
    a verifiable on-disk portable EXE (without Setup or patch assets). Delta
    builder creates the three signed files without needing a Setup EXE.
    Publishing remains a separate authorized action through the common GitHub
    release system.
    """
    if isinstance(plan, BuildContract):
        validate_contract_record(plan.record())
        plan = plan.outputs
    if (not isinstance(plan, tuple) or not plan
            or any(item not in ('full', 'delta', 'portable_exe') for item in plan)
            or len(set(plan)) != len(plan)):
        raise ValueError('Üretim planı güvenilir değil')
    outputs = []
    created_delta = ()
    try:
        if 'portable_exe' in plan:
            if not callable(portable_builder):
                raise ValueError('Doğrulanmış taşınabilir EXE üretim yöntemi gerekli')
            artifact = no_links(portable_builder())
            if not artifact.is_file() or artifact.suffix.lower() != '.exe':
                raise ValueError('Taşınabilir EXE derleyicisi geçerli EXE üretmedi')
            outputs.append(artifact)
        if 'delta' in plan:
            if not isinstance(delta_inputs, dict):
                raise ValueError('İmzalı delta üretim girdileri eksik')
            delta = build_signed_delivery_delta(**delta_inputs)
            created_delta = tuple(delta)
            verify_signed_delivery_delta(
                delta[0].read_bytes(), delta[1].read_bytes(), delta[2].read_bytes(),
                delta_inputs['pinned_public_key'], app_id=delta_inputs['app_id'],
                base_version=delta_inputs['base_version'], target_version=delta_inputs['target_version'],
                installed_updater=delta_inputs['installed_updater'],
            )
            outputs.extend(delta)
        if 'full' in plan:
            if not callable(full_builder):
                raise ValueError('Doğrulanmış tam Setup üretim yöntemi gerekli')
            artifact = no_links(full_builder())
            if not artifact.is_file() or artifact.suffix.lower() != '.exe':
                raise ValueError('Tam Setup derleyicisi geçerli EXE üretmedi')
            outputs.append(artifact)
        return tuple(outputs)
    except BaseException:
        # A combined job may fail after delta creation (e.g. full compilation).
        # Never leave a misleading partial release bundle behind. Only delete
        # assets that this exact invocation successfully created itself.
        for artifact in created_delta:
            artifact.unlink(missing_ok=True)
        raise


def resolve_verified_build_contract(mode, *, app_id, base_version=None, target_version, **verification):
    """Resolve one immutable job contract from the existing verified layout gate."""
    plan = verified_delivery_plan(mode, app_id=app_id, base_version=base_version,
                                  target_version=target_version, **verification)
    keys = ('full', 'delta', 'patch_exe', 'portable_exe') if mode == 'portable_exe' else ('full', 'delta', 'patch_exe')
    return resolve_contract(mode, {name: name in plan for name in keys},
                            app_id=app_id, base_version=base_version,
                            target_version=target_version)
