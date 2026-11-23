"""One job from validated local build through explicit draft/final operations."""
from common_job_workspace import validate, state, record, cleanup, invalidate
from common_release import plan
from common_release_draft import create
from common_release_final import publish
from release_remote_integrity import verify


def release_plan(path, additional=()):
    path, owner = validate(path)
    if owner['app'] == 'generic-project':
        raise ValueError('Genel proje adayında doğrulanmış uygulama/updater eşleştirmesi gerekli; yayın kapalı')
    build = state(path)['steps'].get('build')
    if not build:
        raise ValueError('Doğrulanmış derleme gerekli')
    artifact = path / 'output' / build['artifact']
    from common_updater_compatibility import required_assets
    files = list(additional)
    if build['receipt']['kind'] == 'windows':
        if not state(path)['steps'].get('sign'):
            raise ValueError('Aynı işte doğrulanmış imzalama gerekli')
        names = required_assets(owner['app'], owner['version'])
        automatic = [artifact.with_name(artifact.name + suffix) for suffix in ('.sig', '.sha256')]
        automatic += [artifact.parent / name for name in names[1:]]
        signed_record = artifact.with_name(artifact.name + '.signed-receipt.json')
        automatic += [signed_record, signed_record.with_name(signed_record.name + '.sig')]
        files = automatic + files
    return plan(artifact, build['receipt'], files)


def draft(path, additional, trusted_public_key, *, authorized=False, notes=None, api=None):
    if not authorized:
        raise ValueError('GitHub taslak yetkisi gerekli')
    invalidate(path, 'draft')
    data = release_plan(path, additional)
    options = {'api': api} if api else {}
    result = create(data, trusted_public_key, authorized=authorized, notes=notes, **options)
    record(path, 'draft', {'plan': data, 'verification': result})
    return result


def verify_draft(path, trusted_public_key, *, api=None):
    path, _ = validate(path)
    saved = state(path)['steps'].get('draft')
    if not saved:
        raise ValueError('Bu işe ait taslak kaydı yok')
    from common_release_signature_review import review
    review(saved['plan'], trusted_public_key)
    options = {'api': api} if api else {}
    return verify(saved['plan'], draft=True, **options)


def finalize(path, trusted_public_key, *, approval, first_release=False, test_evidence=None,
             test_signature=None, trusted_test_key=None, windows_test_override=None, clean=False, api=None):
    path, owner = validate(path)
    saved = state(path)['steps'].get('draft')
    if not saved:
        raise ValueError('Doğrulanmış taslak gerekli')
    options = {'api': api} if api else {}
    if first_release:
        options['first_release'] = True
    if windows_test_override:
        options['windows_test_override'] = windows_test_override
    result = publish(saved['plan'], trusted_public_key, approval=approval, test_evidence=test_evidence,
                     test_signature=test_signature, trusted_test_key=trusted_test_key, **options)
    record(path, 'publish', result)
    record(path, 'remote_verify', result)
    # Keep only a candidate outside the disposable job; never activate remote JSON.
    from common_release_metadata import create_candidate
    candidate_root = path.parent / (path.name + '.metadata')
    try:
        create_candidate(owner['app'], owner['version'], saved['plan']['receipt']['sha256'],
                         candidate_root / 'latest.candidate.json')
    except (OSError, ValueError) as exc:
        raise RuntimeError('Yayın ve uzak dosyalar doğrulandı; metadata adayı kaydedilemedi. İş dosyaları korundu; yayın geri alınmadı.') from exc
    if clean:
        cleanup(path, result, app=owner['app'], version=owner['version'])
    return result


def prepare_resource_delta_assets(path, *, old_install_root, new_install_root, base_version,
                                  policy_path, signing_key):
    """Prepare optional resource-only delta for this already-signed PackPilot job.

    Returned paths can be supplied via the existing `draft(..., additional, ...)`
    pipeline. Neither generation nor this helper authorizes publishing.
    """
    path, owner = validate(path)
    if owner['app'] != 'packpilot':
        raise ValueError('Bu delta üretimi yalnız PackPilot kurulumuna ait')
    if not state(path)['steps'].get('build') or not state(path)['steps'].get('sign'):
        raise ValueError('Hızlı güncelleme için aynı işte doğrulanmış derleme ve imza gerekli')
    from delta_builder import build_resource_delta
    output = path / 'output'
    if not output.is_dir():
        raise ValueError('Yayın işi çıktı klasörü bulunamadı')
    return build_resource_delta(old_install_root, new_install_root, policy_path,
                                base_version, owner['version'], signing_key, output)


def prepare_registered_delivery_delta_assets(path, *, old_install_root, new_install_root,
                                             base_version, installed_updater, capability_raw,
                                             capability_signature, pinned_public_key,
                                             signing_private_key):
    """Create three signed external-resource assets under an existing signed job.

    This is an opt-in release preparation entry point, not a delta-only release
    publisher. The existing draft stage still requires the independently
    verified full build and explicit authorization; standalone delta-only
    publishing remains disabled until the client updater accepts schema 2.
    """
    path, owner = validate(path)
    if owner['app'] == 'generic-project':
        raise ValueError('Kayıtlı ve doğrulanmış uygulama kimliği gerekli')
    steps = state(path)['steps']
    if not steps.get('build') or not steps.get('sign'):
        raise ValueError('Aynı işte doğrulanmış derleme ve imza gerekli')
    from delivery_delta_builder import build_signed_delivery_delta, verify_signed_delivery_delta
    output = path / 'output'
    assets = build_signed_delivery_delta(
        app_id=owner['app'], base_version=base_version, target_version=owner['version'],
        old_root=old_install_root, new_root=new_install_root,
        installed_updater=installed_updater, capability_raw=capability_raw,
        capability_signature=capability_signature, pinned_public_key=pinned_public_key,
        signing_private_key=signing_private_key, output_dir=output,
    )
    verify_signed_delivery_delta(
        assets[0].read_bytes(), assets[1].read_bytes(), assets[2].read_bytes(),
        pinned_public_key, app_id=owner['app'], base_version=base_version,
        target_version=owner['version'], installed_updater=installed_updater,
    )
    return assets
