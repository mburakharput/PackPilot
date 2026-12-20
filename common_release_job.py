"""One job from validated local build through explicit draft/final operations."""
from pathlib import Path
from common_job_workspace import validate, state, record, cleanup, invalidate
from common_release import plan
from common_release_draft import create
from common_release_final import publish
from release_remote_integrity import verify
from job_lock import leased_stage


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


def _prepare_required_job_sbom(path, trusted_public_key):
    """Create/reuse the policy-required SBOM sidecar for the exact signed Setup."""
    from pathlib import Path
    from common_job_workspace import validate, state
    from managed_job_evidence import inspect_job, regular_child
    from packpilot_core.services.security_policy import (
        load_job_security_policy, build_distribution_sbom,
        validate_distribution_sbom, set_packpilot_sbom_metadata,
    )
    from packpilot_core.storage import atomic_write_json, read_json_safe
    from windows_pe_structure import validate_pe_structure
    from path_safety import reject_reparse_path
    path, owner = validate(path)
    if not load_job_security_policy(path).get('require_sbom', False):
        return None
    snapshot = state(path)
    report = inspect_job(path, app=owner['app'], trusted_key=trusted_public_key)
    if not {'source', 'test', 'build', 'sign'}.issubset(report.get('verified_steps', ())):
        raise ValueError('Zorunlu SBOM için kaynak/test/derleme/imza kanıtları doğrulanmalı: ' + '; '.join(report.get('issues', ())))
    build = snapshot['steps'].get('build') or {}
    receipt = build.get('receipt') or {}
    if receipt.get('kind') != 'windows':
        raise ValueError('Zorunlu dağıtım SBOM şu anda doğrulanmış Windows Setup adayı gerektirir.')
    artifact = regular_child(path / 'output', build.get('artifact'))
    architecture = validate_pe_structure(artifact)
    destination = reject_reparse_path(artifact.with_name(artifact.name + '.sbom.json'), allow_missing=True)
    if destination.exists():
        document = read_json_safe(destination, max_bytes=32 * 1024 * 1024)
    else:
        document = build_distribution_sbom(path / 'source', artifact, app_name=owner['app'],
                                           version=owner['version'], architecture=architecture)
        set_packpilot_sbom_metadata(document, {
            'packpilot:job_id': owner['id'],
            'packpilot:receipt_sha256': receipt.get('sha256'),
            'packpilot:scope_notice': 'Kaynak bağımlılıkları + Setup dosyası; kurulu runtime envanteri değildir.',
            'packpilot:publication_authorized': False,
        })
        atomic_write_json(destination, document, max_bytes=32 * 1024 * 1024)
    issues = validate_distribution_sbom(document, artifact, source=path / 'source',
                                        version=owner['version'], architecture=architecture)
    from packpilot_core.services.security_policy import _packpilot_sbom_metadata
    metadata = _packpilot_sbom_metadata(document)
    if (issues or metadata.get('packpilot:job_id') != owner['id']
            or metadata.get('packpilot:receipt_sha256') != receipt.get('sha256')
            or metadata.get('packpilot:publication_authorized') not in (False, 'false')):
        raise ValueError('Zorunlu SBOM bu işin imzalı Setup makbuzuyla uyuşmuyor: ' + '; '.join(issues[:8]))
    if state(path) != snapshot or inspect_job(path, app=owner['app'], trusted_key=trusted_public_key) != report:
        raise ValueError('SBOM hazırlanırken yönetilen iş kanıtları değişti.')
    return destination


@leased_stage('draft')
def draft(path, additional, trusted_public_key, *, authorized=False, notes=None, api=None):
    if not authorized:
        raise ValueError('GitHub taslak yetkisi gerekli')
    sbom_asset = _prepare_required_job_sbom(path, trusted_public_key)
    if sbom_asset is not None:
        additional = list(additional or ())
        if all(Path(item).absolute() != sbom_asset.absolute() for item in additional):
            additional.append(sbom_asset)
    from packpilot_core.services.execution_engine import require_local_evidence
    require_local_evidence(path, 'draft', trusted_key=trusted_public_key)
    steps = state(path)['steps']
    if any(step in steps for step in ('publish', 'remote_verify')):
        raise ValueError('Yayımlanmış iş tekrar taslak olarak oluşturulamaz')
    data = release_plan(path, additional)
    options = {'api': api} if api else {}
    if 'draft' in steps:
        if steps['draft'].get('plan') != data:
            raise ValueError('Taslak planı değişmiş; mevcut uzak kayıt korunuyor')
        # Never erase the local draft before checking the exact remote bytes.
        return verify_draft(path, trusted_public_key, **options)
    invalidate(path, 'draft')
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
    result = verify(saved['plan'], draft=True, **options)
    previous = saved.get('verification')
    release_id = previous.get('release_id') if isinstance(previous, dict) else None
    if (type(release_id) is not int or release_id <= 0
            or result.get('release_id') != release_id or result.get('verified') is not True
            or result.get('draft') is not True):
        raise ValueError('Kayıtlı GitHub taslak kimliği doğrulanamadı; uzak durum ayrıca incelenmeli')
    return result


@leased_stage('publish')
def finalize(path, trusted_public_key, *, approval, first_release=False, test_evidence=None,
             test_signature=None, trusted_test_key=None, windows_test_override=None, clean=False, api=None):
    path, owner = validate(path)
    saved = state(path)['steps'].get('draft')
    if not saved:
        raise ValueError('Doğrulanmış taslak gerekli')
    from packpilot_core.services.execution_engine import require_local_evidence
    require_local_evidence(path, 'publish', trusted_key=trusted_public_key)
    from packpilot_core.services.security_policy import load_job_security_policy, _verify_required_job_sbom
    if load_job_security_policy(path).get('require_sbom') is True:
        sbom_asset = _verify_required_job_sbom(path, path / 'source', owner)
        from build_receipt import sha256
        expected_sbom = {'name': sbom_asset.name, 'path': str(sbom_asset.absolute()),
                         'sha256': sha256(sbom_asset), 'size': sbom_asset.stat().st_size}
        if expected_sbom not in saved['plan'].get('files', []):
            raise ValueError('Zorunlu SBOM imzalı yayın planında yok veya özeti değişmiş.')
    if saved['plan'].get('receipt') != state(path)['steps']['build']['receipt']:
        raise ValueError('Taslak bu işin derleme kaydına ait değil')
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


@leased_stage('resource-delta')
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


@leased_stage('delivery-delta')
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


def export_verified_job_sbom(path, trusted_public_key, destination, *, kind='cyclonedx'):
    """Export a verified Setup candidate's SBOM evidence without modifying the job.

    The scope is source dependencies plus the actual Setup file, not the
    installed application's runtime inventory. The output is a PackPilot
    evidence envelope, not a schema-certified third-party SBOM.
    """
    from pathlib import Path
    from job_lock import operation_scope
    from managed_job_evidence import inspect_job, regular_child
    from packpilot_core.services.security_policy import build_distribution_sbom, validate_distribution_sbom
    from packpilot_core.storage import atomic_write_json
    from windows_pe_structure import validate_pe_structure
    path, owner = validate(path)
    destination = Path(destination).absolute()
    if destination.is_relative_to(path) or destination.exists() or destination.suffix.lower() != '.json':
        raise ValueError('SBOM için iş dışında, mevcut olmayan JSON dosyası seçin.')
    with operation_scope(path, operation='sbom-export'):
        snapshot = state(path)
        report = inspect_job(path, app=owner['app'], trusted_key=trusted_public_key)
        if not {'source','test','build','sign'}.issubset(report['verified_steps']):
            raise ValueError('SBOM için kaynak/test/derleme/imza kanıtları doğrulanmalı: ' + '; '.join(report['issues']))
        build = snapshot['steps']['build']
        artifact = regular_child(path / 'output', build['artifact'])
        if build['receipt']['kind'] != 'windows':
            raise ValueError('Windows Setup adayı gerekli.')
        architecture = validate_pe_structure(artifact)
        doc = build_distribution_sbom(path / 'source', artifact, app_name=owner['app'],
                                      version=owner['version'], architecture=architecture, kind=kind)
        issues = validate_distribution_sbom(doc, artifact, source=path / 'source',
                                            version=owner['version'], architecture=architecture)
        if issues or state(path) != snapshot or inspect_job(path, app=owner['app'], trusted_key=trusted_public_key) != report:
            raise ValueError('SBOM kanıtı değişti: ' + '; '.join(issues))
        from packpilot_core.services.security_policy import set_packpilot_sbom_metadata
        set_packpilot_sbom_metadata(doc, {
            'packpilot:job_id': owner['id'],
            'packpilot:receipt_sha256': build['receipt']['sha256'],
            'packpilot:scope_notice': 'Kaynak bağımlılıkları + Setup dosyası; kurulu runtime envanteri değildir.',
            'packpilot:publication_authorized': False,
        })
        final_issues = validate_distribution_sbom(doc, artifact, source=path / 'source',
                                                  version=owner['version'], architecture=architecture)
        if final_issues:
            raise ValueError('SBOM standart veya dağıtım doğrulaması başarısız: ' + '; '.join(final_issues))
        atomic_write_json(destination, doc, max_bytes=32*1024*1024)
        return {'path': str(destination), 'artifact_sha256': build['receipt']['sha256'],
                'architecture': architecture, 'publication_authorized': False}
