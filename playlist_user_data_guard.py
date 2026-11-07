"""Read-only snapshot/compare of Playlist Studio's user data.

Never copies credentials, tokens or personal data: stores only relative paths,
byte sizes and SHA-256 digests. No install, deletion or GitHub publication.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path

SCHEMA = 1


def snapshot(directory):
    root = Path(directory)
    if not root.is_dir() or root.is_symlink():
        raise ValueError('Veri klasörü bulunamadı veya bağlantı güvenli değil')
    files = {}
    for base, dirs, filenames in os.walk(root, followlinks=False):
        here = Path(base)
        dirs[:] = [d for d in dirs if not (here / d).is_symlink()]
        for name in filenames:
            path = here / name
            if path.is_symlink() or not path.is_file():
                raise ValueError('Veri klasöründe sembolik bağlantı veya geçersiz dosya var')
            digest = hashlib.sha256()
            with path.open('rb') as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                    digest.update(chunk)
            files[path.relative_to(root).as_posix()] = {'size': path.stat().st_size, 'sha256': digest.hexdigest()}
    return {'schema': SCHEMA, 'application': 'PlaylistStudio', 'files': dict(sorted(files.items()))}


def compare(before, after):
    if any(not isinstance(x, dict) or x.get('schema') != SCHEMA or x.get('application') != 'PlaylistStudio' or not isinstance(x.get('files'), dict) for x in (before, after)):
        raise ValueError('Anlık görüntü biçimi geçersiz')
    a, b = before['files'], after['files']
    return {'removed': sorted(a.keys() - b.keys()), 'added': sorted(b.keys() - a.keys()),
            'modified': sorted(k for k in a.keys() & b.keys() if a[k] != b[k]),
            'unchanged': len([k for k in a.keys() & b.keys() if a[k] == b[k]])}


def main(argv=None):
    p = argparse.ArgumentParser(description='Playlist Studio veri özeti: yalnız SHA-256 kaydeder')
    sub = p.add_subparsers(dest='mode', required=True)
    take = sub.add_parser('snapshot')
    take.add_argument('--data-dir', required=True)
    take.add_argument('--output', required=True)
    diff = sub.add_parser('compare')
    diff.add_argument('--before', required=True)
    diff.add_argument('--after', required=True)
    args = p.parse_args(argv)
    if args.mode == 'snapshot':
        out = Path(args.output)
        if out.exists() or out.is_symlink():
            p.error('Kanıt dosyası zaten var, üzerine yazılmaz')
        data = snapshot(args.data_dir)
        with out.open('x', encoding='utf-8') as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
    else:
        data = [json.loads(Path(path).read_text(encoding='utf-8')) for path in (args.before, args.after)]
        outcome = compare(*data)
        print(json.dumps(outcome, ensure_ascii=False, indent=2))
        return 1 if outcome['removed'] or outcome['modified'] else 0
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
