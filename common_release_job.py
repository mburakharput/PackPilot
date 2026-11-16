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
