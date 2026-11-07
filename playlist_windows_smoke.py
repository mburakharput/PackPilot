"""Windows smoke-test evidence, intentionally no installer execution/publishing.

Capture a manifest of a designated user-data directory before and after a
manual upgrade, then compare it. Only relative names, file sizes and hashes are
recorded; no tokens or file contents are copied.
"""
from path_safety import resolve_existing
import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

MAX_FILES = 20000


def snapshot(folder):
    root = resolve_existing(Path(folder))
    if not root.is_dir() or root.is_symlink():
        raise ValueError('Gerçek bir veri klasörü seçilmeli')
    files = {}
    for path in root.rglob('*'):
        if path.is_symlink():
            raise ValueError('Veri klasöründe sembolik bağlantı var')
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        if len(files) >= MAX_FILES:
            raise ValueError('Dosya sayısı sınırı aşıldı')
        with path.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        files[relative] = {'size': path.stat().st_size, 'sha256': digest}
    return {'schema': 1, 'kind': 'playlist-user-data', 'file_count': len(files), 'files': files,
            'release_authorized': False}


def compare(before, after):
    for document in (before, after):
        if document.get('schema') != 1 or document.get('kind') != 'playlist-user-data' or not isinstance(document.get('files'), dict):
            raise ValueError('Geçersiz veri kanıtı')
    old, new = before['files'], after['files']
    removed = sorted(set(old) - set(new))
    modified = sorted(name for name in old.keys() & new.keys() if old[name] != new[name])
    added = sorted(set(new) - set(old))
    return {'removed': removed, 'modified': modified, 'added': added,
            'unchanged_count': len(old.keys() & new.keys()) - len(modified),
            'automatic_pass': False, 'requires_manual_review': True, 'release_authorized': False}


def main(argv=None):
    parser = argparse.ArgumentParser(description='Playlist Studio kullanıcı verisi değişiklik kanıtı (salt okunur)')
    sub = parser.add_subparsers(dest='action', required=True)
    snap = sub.add_parser('snapshot')
    snap.add_argument('--data-dir', required=True)
    snap.add_argument('--output', required=True)
    diff = sub.add_parser('compare')
    diff.add_argument('--before', required=True)
    diff.add_argument('--after', required=True)
    diff.add_argument('--output', required=True)
    args = parser.parse_args(argv)
    if args.action == 'snapshot':
        data = snapshot(args.data_dir)
    else:
        data = compare(json.loads(Path(args.before).read_text(encoding='utf-8')),
                       json.loads(Path(args.after).read_text(encoding='utf-8')))
    output = Path(args.output)
    if output.is_symlink() or output.exists():
        raise ValueError('Kanıt dosyası üzerine yazılmaz; yeni bir yol seçin')
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('x', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print('Kanıt kaydedildi:', output)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
