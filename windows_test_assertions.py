"""Constrained, explicit file observations for opt-in Windows test recipes.

No commands, glob expansion, implicit paths or release authorization.
"""
import hashlib
from pathlib import Path

ALLOWED = {'exists', 'absent', 'sha256', 'unchanged', 'min_size'}


def validate_assertions(assertions):
    if assertions is None:
        return []
    if not isinstance(assertions, list) or len(assertions) > 32:
        raise ValueError('En fazla 32 dosya doğrulaması gerekli')
    result = []
    for item in assertions:
        if not isinstance(item, dict) or item.get('kind') not in ALLOWED:
            raise ValueError('Bilinmeyen dosya doğrulaması')
        raw = item.get('path')
        if not isinstance(raw, str) or '\x00' in raw or not Path(raw).is_absolute():
            raise ValueError('Mutlak dosya yolu gerekli')
        path = Path(raw)
        if path.is_symlink():
            raise ValueError('Sembolik bağlantı kabul edilmez')
        kind = item['kind']
        value = item.get('value')
        if kind == 'sha256' and (not isinstance(value, str) or len(value) != 64 or any(c not in '0123456789abcdef' for c in value)):
            raise ValueError('Geçerli SHA-256 değeri gerekli')
        if kind == 'min_size' and (type(value) is not int or value < 0):
            raise ValueError('Geçerli boyut gerekli')
        if kind in ('exists', 'absent', 'unchanged') and value is not None:
            raise ValueError('Bu doğrulama değer almaz')
        result.append({'kind': kind, 'path': raw, **({'value': value} if value is not None else {})})
    return result


def fingerprint(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return {'sha256': digest.hexdigest(), 'size': path.stat().st_size}


def snapshot(assertions):
    return {a['path']: fingerprint(a['path']) for a in assertions if a['kind'] == 'unchanged'}


def evaluate(assertions, before):
    observations = []
    for item in assertions:
        path, kind = item['path'], item['kind']
        observed = fingerprint(path)
        if kind == 'exists':
            passed = observed is not None
        elif kind == 'absent':
            passed = observed is None and not Path(path).exists() and not Path(path).is_symlink()
        elif kind == 'sha256':
            passed = observed is not None and observed['sha256'] == item['value']
        elif kind == 'min_size':
            passed = observed is not None and observed['size'] >= item['value']
        else:
            passed = before.get(path) is not None and before[path] == observed
        observations.append({'kind': kind, 'path': path, 'passed': passed,
                             'observed': observed})
    return observations
