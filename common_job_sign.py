"""Sign a rechecked build of the current job with an already enrolled key."""
from common_job_workspace import validate, state, record, invalidate
from common_receipt_signing import sign


def execute(path, config, trusted_public_key):
    path, owner = validate(path)
    if owner['app'] == 'generic-project':
        raise ValueError('Genel proje için doğrulanmış uygulama ve güncelleyici imza sözleşmesi gerekli')
    build = state(path)['steps'].get('build')
    if not build:
        raise ValueError('Doğrulanmış derleme gerekli')
    if build['receipt'].get('kind') != 'windows':
        raise ValueError('Kaynak ZIP veya eklenti paketi Windows Setup imzalama zincirine verilemez; doğrulanmış Windows Setup adayı gerekli')
    invalidate(path, 'sign')
    result = sign(path / 'output' / build['artifact'], build['receipt'], config, trusted_public_key)
    record(path, 'sign', result)
    return result
