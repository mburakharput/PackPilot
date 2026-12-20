"""Sign a rechecked build of the current job with an already enrolled key."""
from common_job_workspace import validate, state, record, invalidate
from common_receipt_signing import sign


def _checked_build(path):
    path, owner = validate(path)
    if owner['app'] == 'generic-project':
        raise ValueError('Genel proje için doğrulanmış uygulama ve güncelleyici imza sözleşmesi gerekli')
    build = state(path)['steps'].get('build')
    if not build:
        raise ValueError('Doğrulanmış derleme gerekli')
    if build['receipt'].get('kind') != 'windows':
        raise ValueError('Kaynak ZIP veya eklenti paketi Windows Setup imzalama zincirine verilemez; doğrulanmış Windows Setup adayı gerekli')
    return path, build


def execute(path, config, trusted_public_key):
    # Fail fast for non-Windows candidates; recheck under lease.
    path, _ = _checked_build(path)
    from job_lock import operation_scope
    with operation_scope(path, operation='sign'):
        return _execute(path, config, trusted_public_key)


def _execute(path, config, trusted_public_key):
    path, build = _checked_build(path)
    from packpilot_core.services.execution_engine import require_local_evidence
    require_local_evidence(path, 'sign')
    invalidate(path, 'sign')
    result = sign(path / 'output' / build['artifact'], build['receipt'], config, trusted_public_key)
    record(path, 'sign', result)
    return result
