"""Deterministic Windows candidate validation using the reviewed output contract."""
from artifact_guard import resolve_candidate
from common_artifact_receipt import create, verify


def capture(source, app, version, *, before_sha256=None):
    return create(resolve_candidate(source, app, version), app, version, before_sha256=before_sha256)


def recheck(path, data):
    if data.get('kind') != 'windows':
        raise ValueError('Windows paket kaydı gerekli')
    return verify(path, data)
