"""Immutable-by-digest local release plans targeting the common public repository."""
from pathlib import Path
from common_release_layout import layout
from common_artifact_receipt import verify
from build_receipt import sha256


def plan(artifact, receipt, additional=()):
    artifact = Path(artifact)
    verify(artifact, receipt)
    info = layout(receipt['app'], receipt['version'])
    files = [artifact, *map(Path, additional)]
    names = [p.name for p in files]
    if len(set(n.casefold() for n in names)) != len(names):
        raise ValueError('Yinelenen yayın dosyası')
    for p in files:
        if not p.is_file() or p.is_symlink() or p.suffix.lower() in ('.key', '.pem', '.pfx', '.p12'):
            raise ValueError('Yayın dosyası güvenli değil')
    provenance = {}
    if 'source_kind' in receipt or 'source_sha256' in receipt:
        from source_provenance import describe
        described = describe(receipt)
        provenance = {'source_kind': described['kind'], 'source_sha256': described['sha256']}
    return {'schema': 1, 'app': info.app, 'version': receipt['version'], 'repository': info.release_repository,
            'source_repository': info.source_repository, 'source_commit': receipt.get('source_commit'), 'tag': info.tag, 'receipt': receipt,
            **provenance,
            'files': [{'name': p.name, 'path': str(p.absolute()), 'sha256': sha256(p), 'size': p.stat().st_size} for p in files]}


def recheck(data):
    if data.get('schema') == 'universal-setup-v1':
        from universal_release import recheck as recheck_universal
        return recheck_universal(data)
    info = layout(data['app'], data['version'])
    if data.get('schema') != 1 or data.get('repository') != info.release_repository or data.get('tag') != info.tag or data.get('source_repository') != info.source_repository:
        raise ValueError('Yayın hedefi veya kimliği uyuşmuyor')
    if data.get('source_commit') != data['receipt'].get('source_commit'):
        raise ValueError('Yayın kaynak commit bilgisi uyuşmuyor')
    if any(key in data or key in data['receipt'] for key in ('source_kind', 'source_sha256')):
        from source_provenance import describe
        source = describe(data['receipt'])
        if data.get('source_kind') != source['kind'] or data.get('source_sha256') != source.get('sha256'):
            raise ValueError('Yayın ve makbuz yerel kaynak özeti uyuşmuyor')
    for f in data['files']:
        path = Path(f['path'])
        if path.name != f['name'] or path.is_symlink() or sha256(path) != f['sha256'] or path.stat().st_size != f['size']:
            raise ValueError('Yayın dosyası değişmiş')
    first = data['files'][0]
    verify(first['path'], data['receipt'])
    return plan(first['path'], data['receipt'], [f['path'] for f in data['files'][1:]])
