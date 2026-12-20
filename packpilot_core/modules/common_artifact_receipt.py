"""Application/repository-bound build evidence shared by both project types."""
from build_receipt import receipt, verify_receipt, sha256
from pathlib import Path
from github_sync import repositories
from release_flow import kind_for
from catalog import SELF_APP


def create(path, app, version, *, before_sha256=None, commit=None, kind=None):
    """Bind a *verified* candidate to its user-owned repository, never invent one."""
    if app == SELF_APP:
        data = receipt(path, app, version, kind=kind or kind_for(app), before_sha256=before_sha256)
        result = {**data, 'schema': 1, 'source_repository': None}
    else:
        # Registered applications do not have the historic PackPilot schema=1
        # contract. A separately saved, independently verifiable schema=2
        # receipt must predate signing; NEVER manufacture one here.
        from recovery_storage import read
        root = Path(path)
        if root.is_symlink() or not root.is_file():
            raise ValueError('Paket dosyası doğrulanamadı')
        record_path = root.with_name(root.name + '.receipt.json')
        if record_path.is_symlink() or not record_path.is_file():
            raise ValueError('Doğrulanmış schema=2 paket kaydı gerekli')
        stored = read(record_path)
        if not isinstance(stored, dict) or stored.get('schema') != 2:
            raise ValueError('Doğrulanmış schema=2 paket kaydı gerekli')
        verified = verify_receipt(root, stored)
        if (verified['app'] != app or verified['version'] != version
                or verified['kind'] != (kind or kind_for(app))):
            raise ValueError('Paket kaydı uygulama/sürüm/tür kimliği uyuşmuyor')
        if before_sha256 == sha256(root):
            raise ValueError('Önceki paketle aynı; yeni derleme doğrulanmadı')
        registered_repository = repositories().get(app)
        if not registered_repository:
            raise ValueError('Kayıtlı GitHub kaynak deposu bulunamadı')
        result = {**verified, 'schema': 2, 'source_repository': registered_repository}
    if commit is not None:
        import re
        if not isinstance(commit, str) or not re.fullmatch(r'[0-9a-f]{40}', commit):
            raise ValueError('Kaynak commit kimliği geçersiz')
        result['source_commit'] = commit
    return result


def verify(path, data):
    if 'source_kind' in data or 'source_sha256' in data:
        from source_provenance import describe
        describe(data)
    app = data.get('app')
    expected_repository = None if app == SELF_APP else repositories().get(app)
    expected_schema = 1 if app == SELF_APP else 2
    if data.get('schema') != expected_schema or data.get('source_repository') != expected_repository:
        raise ValueError('Paket kaynak deposu uyuşmuyor')
    verified = verify_receipt(path, data)
    if (verified.get('app') != app or verified.get('version') != data.get('version')
            or verified.get('kind') != data.get('kind')):
        raise ValueError('Paket kanıtı kimliği uyuşmuyor')
    return data
