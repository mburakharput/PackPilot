"""Sign a rechecked build of the current job with an already enrolled key."""
from common_job_workspace import validate, state, record, invalidate
from common_receipt_signing import sign


def execute(path, config, trusted_public_key):
    path, owner = validate(path)
    invalidate(path, 'sign')
    build = state(path)['steps'].get('build')
    if not build:
        raise ValueError('Doğrulanmış derleme gerekli')
    result = sign(path / 'output' / build['artifact'], build['receipt'], config, trusted_public_key)
    record(path, 'sign', result)
    return result
