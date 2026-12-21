"""Frozen, fail-closed Windows patch EXE: verifies payload; never mutates installations.

An independent, installed application-specific update helper must implement and
prove its trusted installation/health protocol before installation can be enabled.
This tool deliberately provides no install switch or trust-key override.
"""
from __future__ import annotations
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)

import hashlib
import json
import os
import sys
from pathlib import Path

from delivery_delta_builder import verify_signed_delivery_delta
from delivery_evidence import trusted_capability

FILES = ('delta.zip', 'delta.json', 'delta.json.sig', 'capability.json',
         'capability.json.sig', 'publisher.pem')


def _bundle_root():
    if not getattr(sys, 'frozen', False) or not getattr(sys, '_MEIPASS', None):
        raise RuntimeError('Yama yalnızca doğrulanmış derlenmiş EXE içinden çalışır')
    return Path(sys._MEIPASS) / 'patch_payload'


def verify_embedded_patch(root=None):
    """Verify both signatures and ZIP bytes before returning read-only metadata."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    from cryptography.hazmat.primitives import serialization
    root = Path(root) if root is not None else _bundle_root()
    if not root.is_dir() or any(not (root / name).is_file() or (root / name).is_symlink() for name in FILES):
        raise ValueError('İmzalı yama içerikleri eksik veya güvenli değil')
    payload = {name: (root / name).read_bytes() for name in FILES}
    key = serialization.load_pem_public_key(payload['publisher.pem'])
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError('Yama güven anahtarı Ed25519 değil')
    try:
        capability = json.loads(payload['capability.json'])
        delta = json.loads(payload['delta.json'])
    except (ValueError, UnicodeError) as exc:
        raise ValueError('Gömülü yama manifestleri geçersiz') from exc
    app = delta.get('app_id')
    base, version = delta.get('base_version'), delta.get('version')
    if not all(isinstance(x, str) for x in (app, base, version)):
        raise ValueError('Yama sürüm kimliği geçersiz')
    cap = trusted_capability(payload['capability.json'], payload['capability.json.sig'],
                             root / 'publisher.pem', app_id=app,
                             base_version=base, target_version=version)
    if hashlib.sha256(payload['capability.json']).hexdigest() != delta.get('capability_sha256'):
        raise ValueError('Güncelleyici yeteneği delta manifestiyle eşleşmiyor')
    if delta.get('updater_sha256') != cap['updater_sha256']:
        raise ValueError('Kurulu güncelleyici kimliği uyuşmuyor')
    # Verify Ed25519 manifest signature independently of any local installed
    # updater. Its installed-file digest is checked by the consumer later.
    from cryptography.exceptions import InvalidSignature
    try:
        key.verify(payload['delta.json.sig'], payload['delta.json'])
    except InvalidSignature as exc:
        raise ValueError('Yama manifesti imzası geçersiz') from exc
    if (len(payload['delta.zip']) != delta.get('archive_size') or
            hashlib.sha256(payload['delta.zip']).hexdigest() != delta.get('archive_sha256')):
        raise ValueError('Yama ZIP özeti uyuşmuyor')
    # Verify inner ZIP membership, content and file scope as at publication.
    import io
    import zipfile
    from delta_transaction import _validate_scope
    from delta_update import safe_relative_path
    from delta_update import MAX_DELTA_BYTES, MAX_FILE_COUNT, MAX_FILE_BYTES
    expected_manifest = {'schema','kind','app_id','base_version','version',
                         'updater_sha256','capability_sha256','archive_name',
                         'archive_size','archive_sha256','files'}
    if (set(delta) != expected_manifest or delta.get('schema') != 2
            or delta.get('kind') != 'delivery-delta'
            or len(payload['delta.zip']) > MAX_DELTA_BYTES):
        raise ValueError('Delta manifest biçimi veya boyutu güvenli değil')
    entries = delta.get('files')
    if not isinstance(entries, list) or not entries or len(entries) > MAX_FILE_COUNT:
        raise ValueError('Yama dosyaları eksik veya fazla')
    _validate_scope(delta)
    with zipfile.ZipFile(io.BytesIO(payload['delta.zip'])) as zf:
        members = zf.infolist()
        if [i.filename for i in members] != [entry['path'] for entry in entries]:
            raise ValueError('Yama ZIP içeriği imzalı listeyle uyuşmuyor')
        folded = set()
        for info, entry in zip(members, entries):
            name = safe_relative_path(entry['path'])
            if name.casefold() in folded:
                raise ValueError('Yama dosya adları çakışıyor')
            folded.add(name.casefold())
            mode = (info.external_attr >> 16) & 0o170000
            if (info.is_dir() or mode not in (0, 0o100000)
                    or type(entry['size']) is not int or entry['size'] < 0
                    or entry['size'] > MAX_FILE_BYTES or info.file_size != entry['size']):
                raise ValueError('Yama ZIP girdisi güvenli değil')
            content = zf.read(name)
            if len(content) != entry['size'] or hashlib.sha256(content).hexdigest() != entry['new_sha256']:
                raise ValueError('Yama dosya özeti yanlış')
    return {'app_id': app, 'base_version': base, 'version': version,
            'updater_sha256': cap['updater_sha256'], 'file_count': len(entries)}


def main(argv=None):
    """Read-only verification is the only enabled command until Windows E2E."""
    args = sys.argv[1:] if argv is None else list(argv)
    if args != ['--self-check']:
        print('Bu yama yalnızca --self-check ile doğrulanabilir; kurulum Windows kabul testleri tamamlanana kadar kapalı.', file=sys.stderr)
        return 2
    try:
        report = verify_embedded_patch()
        print(json.dumps(report, ensure_ascii=False, sort_keys=True))
        return 0
    except Exception as exc:
        print(f'Yama doğrulanamadı: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
