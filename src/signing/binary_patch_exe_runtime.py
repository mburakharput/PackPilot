"""r400: frozen, read-only verification UI for signed binary patch candidates.

No installation, elevation, publication, file modifications or trust-key overrides.
"""
from __future__ import annotations
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)

import hashlib
import json
import sys
from pathlib import Path

PAYLOAD_FILES = ('candidate.zip', 'candidate.json', 'candidate.json.sig', 'publisher.pem')


def _root():
    if not getattr(sys, 'frozen', False) or not getattr(sys, '_MEIPASS', None):
        raise ValueError('Yama EXE yalnızca derlenmiş Windows paketi olarak çalışır')
    return Path(sys._MEIPASS) / 'binary_patch_payload'


def verify_embedded_binary_candidate(root=None, *, expected_key_sha256=None):
    """Only verifies signed content. Baseline disk identity is NOT verified here."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    from self_binary_patch_bundle import verify_binary_patch_candidate

    folder = Path(root) if root is not None else _root()
    if not folder.is_dir() or any(not (folder / name).is_file() or (folder / name).is_symlink() for name in PAYLOAD_FILES):
        raise ValueError('Gömülü yama dosyaları eksik veya bağlantılı')
    public_bytes = (folder / 'publisher.pem').read_bytes()
    if len(public_bytes) > 8192:
        raise ValueError('Yayıncı anahtarı çok büyük')
    key = serialization.load_pem_public_key(public_bytes)
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError('Yayıncı anahtarı Ed25519 değil')
    from cryptography.hazmat.primitives import serialization as encoding
    key_digest = hashlib.sha256(key.public_bytes(encoding.Encoding.Raw, encoding.PublicFormat.Raw)).hexdigest()
    if expected_key_sha256 is not None and key_digest != expected_key_sha256:
        raise ValueError('Yayıncı anahtarı sabitlenmiş güven kimliğiyle uyuşmuyor')
    archive = (folder / 'candidate.zip').read_bytes()
    manifest = (folder / 'candidate.json').read_bytes()
    signature = (folder / 'candidate.json.sig').read_bytes()
    # Verify against the old hashes signed inside the manifest, NOT a live
    # installation. A future installer MUST check those hashes against disk.
    if len(manifest) > 128 * 1024:
        raise ValueError('Yama manifesti boyut sınırını aştı')
    doc = json.loads(manifest)
    if not isinstance(doc, dict) or not isinstance(doc.get('files'), list):
        raise ValueError('Yama manifesti geçersiz')
    baseline = {}
    for record in doc['files']:
        if not isinstance(record, dict) or not isinstance(record.get('path'), str):
            raise ValueError('Yama temel dosyaları geçersiz')
        baseline[record['path']] = {'sha256': record.get('old_sha256')}
    result = verify_binary_patch_candidate(
        archive=archive, manifest=manifest, signature=signature,
        pinned_public_key=folder / 'publisher.pem', old_inventory=baseline)
    return {**result, 'publisher_key_sha256': key_digest,
            'baseline_disk_verified': False, 'installation_enabled': False}


def main(argv=None):
    arguments = sys.argv[1:] if argv is None else list(argv)
    if arguments not in ([], ['--self-check']):
        print('Bu EXE kurulum yapamaz. Yalnızca --self-check desteklenir.', file=sys.stderr)
        return 2
    try:
        report = verify_embedded_binary_candidate()
        message = ('İmzalı yama paketi doğrulandı.\n\n'
                   f"Sürüm: {report['base_version']} → {report['version']}\n"
                   f"Değişen dosyalar: {report['file_count']}\n\n"
                   'Kurulum devre dışı. Bu yalnızca paket doğrulamasıdır.')
        code = 0
    except Exception as exc:
        report = None
        message = f'İmzalı yama doğrulanamadı:\n{exc}\n\nKurulum yapılmadı.'
        code = 1
    if arguments == ['--self-check']:
        print(json.dumps(report, ensure_ascii=False, sort_keys=True) if report is not None else message,
              file=sys.stdout if code == 0 else sys.stderr)
    elif sys.platform == 'win32':
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, message, 'PackPilot — Yama Paketi', 0x40 if code == 0 else 0x10)
    else:
        print(message, file=sys.stdout if code == 0 else sys.stderr)
    return code


if __name__ == '__main__':
    raise SystemExit(main())
