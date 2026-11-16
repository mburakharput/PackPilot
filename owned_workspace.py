"""Delete only a freshly registered workspace; never adopt old directories."""
import json
import os
from pathlib import Path
import shutil
import stat
from uuid import uuid4
from path_safety import resolve_existing

MARKER = '.pilotage-workspace-owner.json'


def register(path):
    root = resolve_existing(path)
    info = root.stat()
    owner = {'schema': 1, 'path': str(root), 'token': uuid4().hex,
             'device': info.st_dev, 'inode': info.st_ino}
    with (root / MARKER).open('x', encoding='utf-8') as stream:
        json.dump(owner, stream)
    return owner


def _is_ed25519_public_pem(path):
    if not path.is_file() or path.stat().st_size > 8192:
        return False
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat, load_pem_public_key
        payload = path.read_bytes().replace(b'\r\n', b'\n').strip()
        key = load_pem_public_key(payload)
        return isinstance(key, Ed25519PublicKey) and payload == key.public_bytes(
            Encoding.PEM, PublicFormat.SubjectPublicKeyInfo).strip()
    except (ImportError, OSError, ValueError):
        return False



def _is_public_certificate_bundle(path):
    """Accept only verifiable public X.509 PEM certificate bundles, never keys.

    Used for dependency CA bundles installed during Windows builds. A bare
    PEM extension is insufficient and mixed certificate/key files are refused.
    """
    if not path.is_file() or path.stat().st_size > 2 * 1024 * 1024:
        return False
    try:
        import re
        from cryptography import x509
        data = path.read_bytes().replace(b'\r\n', b'\n').strip()
        # CA bundles such as certifi's cacert.pem include human-readable
        # comment lines. Strip comments only; never ignore other PEM labels.
        data = b'\n'.join(line for line in data.split(b'\n')
                          if not line.lstrip().startswith(b'#')).strip()
        blocks = re.findall(rb'-----BEGIN CERTIFICATE-----\s*.*?-----END CERTIFICATE-----',
                            data, flags=re.DOTALL)
        if not blocks or len(blocks) > 1000:
            return False
        # Reject every non-certificate PEM block or unexpected payload.
        remainder = data
        for block in blocks:
            x509.load_pem_x509_certificate(block)
            remainder = remainder.replace(block, b'', 1)
        return not remainder.strip()
    except (ImportError, OSError, ValueError):
        return False

def cleanup(path, parent, owner, *, allow_generated_test_keys=False):
    from local_source_prepare import _path_has_link_component
    root = Path(path)
    if _path_has_link_component(root) or resolve_existing(root).parent != resolve_existing(parent):
        raise ValueError('WORKSPACE_PATH_CHANGED: çalışma alanı yolu değişti')
    marker = root / MARKER
    if marker.is_symlink() or json.loads(marker.read_text(encoding='utf-8')) != owner:
        raise ValueError('WORKSPACE_OWNER_MISMATCH: sahiplik kanıtı uyuşmuyor')
    info = root.stat()
    if (info.st_dev, info.st_ino) != (owner['device'], owner['inode']):
        raise ValueError('WORKSPACE_ID_CHANGED: çalışma alanı değiştirildi')
    # os.walk does not descend links; reject every reparse point before mutation.
    for directory, dirs, files in os.walk(root, followlinks=False):
        for name in dirs + files:
            child = Path(directory) / name
            linked = (bool(child.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)
                      if os.name == 'nt' else child.is_symlink())
            if linked:
                raise ValueError('WORKSPACE_LINK: bağlantı içeren çalışma alanı korundu: ' + str(child))
            if not allow_generated_test_keys and child.suffix.lower() in {'.key', '.pem', '.pfx', '.p12'}:
                if child.suffix.lower() == '.pem' and (
                        _is_ed25519_public_pem(child) or _is_public_certificate_bundle(child)):
                    continue
                raise ValueError('WORKSPACE_PRIVATE_KEY: anahtar dosyası korundu: ' + str(child))

    from cleanup_support import readonly_retry

    try:
        shutil.rmtree(root, onerror=readonly_retry(root))
    except OSError:
        # rmtree may have removed the marker before encountering a locked file.
        # Preserve retry evidence only if the same registered directory remains.
        if root.exists() and not _path_has_link_component(root):
            current = root.stat()
            if (current.st_dev, current.st_ino) == (owner['device'], owner['inode']) and not marker.exists():
                try:
                    with marker.open('x', encoding='utf-8') as stream:
                        json.dump(owner, stream)
                except OSError:
                    pass  # Preserve the original locked-file error and its path.
        raise
    if root.exists():
        raise OSError('WORKSPACE_REMAINS: temizleme sonrası klasör mevcut')


def failure(exc, path):
    locks = {'status': 'not-determined', 'processes': []}
    if getattr(exc, 'winerror', None) in {32, 33}:
        try:
            from windows_file_locks import inspect_locks
            locks = inspect_locks(getattr(exc, 'filename', None))
        except OSError as observation_error:
            locks = {'status': 'unavailable', 'reason': str(observation_error), 'processes': []}
    return dict(status='failed', path=str(path), failed_path=str(getattr(exc, 'filename', '') or path),
                code=getattr(exc, 'winerror', None) or getattr(exc, 'errno', None) or type(exc).__name__,
                reason=str(exc), lock_owner=locks)
