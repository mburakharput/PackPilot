"""Review and optionally upload local source changes as a GitHub pull request.

No source edits, deletions, merges, tags, or Releases. Remote writes require
both --upload and a GUI-side explicit confirmation.
"""
import argparse
import json
import hashlib
import os
import re
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import zipfile

from github_sync import repositories
from local_source_prepare import copy_project
from pr_tracking import save_pr

MAX_FILES = 1500
MAX_BYTES = 150 * 1024 * 1024
MAX_FILE_BYTES = 25 * 1024 * 1024
BLOCKED_NAMES = {'.npmrc', '.pypirc', '.netrc', 'id_rsa', 'id_ed25519',
                 'credentials.json', 'service-account.json', 'token.json',
                 '.git-credentials', 'secrets.json'}
SECRET_MARKERS = (
    re.compile(rb'-----BEGIN (?:RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----'),
    re.compile(rb'gh[pousr]_[A-Za-z0-9_]{25,}'),
    re.compile(rb'github_pat_[A-Za-z0-9_]{25,}'),
)


def check_upload_safety(files):
    """Conservative known-secret checks; not a substitute for manual review."""
    for path in files:
        if path.name.lower() in BLOCKED_NAMES or path.name.lower().startswith('.env'):
            raise ValueError('Hassas dosya gönderimi engellendi: ' + path.name)
        if path.stat().st_size > MAX_FILE_BYTES:
            raise ValueError('Tek dosya çok büyük, inceleme gerekli: ' + path.name)
        # Binary contents are not printed to logs; search only for known credentials.
        content = path.read_bytes()
        if any(pattern.search(content) for pattern in SECRET_MARKERS):
            raise ValueError('Olası gizli anahtar bulundu; aktarım engellendi: ' + path.name)



def run(*args, cwd=None, timeout=180):
    result = subprocess.run(args, cwd=cwd, check=True, capture_output=True,
                            text=True, encoding='utf-8', errors='replace', timeout=timeout)
    return result.stdout.strip()


def _reject_linked_path(root, relative):
    """Reject repository symlinks/junctions, including parent directories.

    A git clone may contain a link pointing outside the checkout. Checking only
    the final file with is_file() would follow it during hashing or copying.
    """
    root = Path(root)
    relative = Path(relative)
    if relative.is_absolute() or '..' in relative.parts or not relative.parts:
        raise ValueError('Kaynak yolu güvenli değil')
    path = root
    for part in relative.parts:
        path = path / part
        if path.is_symlink() or getattr(path, 'is_junction', lambda: False)():
            raise ValueError('Bağlantılı kaynak/depo yolu engellendi: ' + relative.as_posix())
    return path


def changes(snapshot, clone):
    """Return only added/modified files; never delete files in the remote repo."""
    snapshot, clone = Path(snapshot), Path(clone)
    files = sorted(p for p in snapshot.rglob('*') if p.is_file() or p.is_symlink())
    # Reject links before stat(), read_bytes(), or destination traversal.
    for p in files:
        _reject_linked_path(snapshot, p.relative_to(snapshot))
    if len(files) > MAX_FILES or sum(p.stat().st_size for p in files) > MAX_BYTES:
        raise ValueError('Kaynak çok büyük; dosyalar elle incelenmeli')
    check_upload_safety(files)
    changed = []
    for p in files:
        rel = p.relative_to(snapshot)
        q = _reject_linked_path(clone, rel)
        if q.exists() and not q.is_file():
            raise ValueError('Dosya/klasör türü çakışıyor: ' + rel.as_posix())
        if not q.exists() or hashlib.sha256(p.read_bytes()).digest() != hashlib.sha256(q.read_bytes()).digest():
            changed.append(rel)
    return changed


def verify_private_source_repository(app, *, expected_repository=None):
    """Read-only check of the selected, configured private GitHub repository.

    No clone, push, branch creation or PR is performed. This same check also
    runs immediately before the real PR preparation, so a stale UI check cannot
    substitute for the final security gate.
    """
    known = repositories()
    repo = known.get(app)
    if not repo:
        raise ValueError('Seçili uygulama için kayıtlı GitHub deposu bulunamadı.')
    if expected_repository is not None and repo != expected_repository:
        raise ValueError('Hedef depo değişti. Doğrulamayı yeniden başlatın.')
    run('gh', 'auth', 'status', timeout=30)
    metadata = json.loads(run('gh', 'api', 'repos/' + repo, timeout=30))
    if (not isinstance(metadata, dict) or
            str(metadata.get('full_name', '')).casefold() != repo.casefold() or
            metadata.get('private') is not True):
        raise ValueError('Kaynak gönderimi için doğrulanmış ÖZEL depo gerekli: ' + repo)
    return {'repository': repo, 'private': True, 'verified': True}


def prepare_source_snapshot(source, parent, source_mode):
    from generic_exe import unpack_project, validate_zip_inventory
    from local_source_prepare import _path_has_link_component

    if source_mode == 'folder':
        return copy_project(source, parent / 'snapshot')
    source = Path(source)
    if _path_has_link_component(source) or not source.is_file() or source.suffix.lower() != '.zip':
        raise ValueError('Yerel ZIP dosyası bulunamadı veya yol bağlantı içeriyor.')
    limit = MAX_FILE_BYTES if source_mode == 'zip-archive' else MAX_BYTES
    with source.open('rb') as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError('ZIP gönderim biçimi için dosya çok büyük.')
    incoming = parent / 'input.zip'
    incoming.write_bytes(data)
    with zipfile.ZipFile(incoming) as archive:
        members = validate_zip_inventory(archive)
        if source_mode == 'zip-archive':
            scan_archive(archive, members)
    snapshot = parent / 'snapshot'
    if source_mode == 'zip-files':
        return copy_project(unpack_project(incoming, parent), snapshot)
    from generic_exe import is_reserved
    if (source.name.startswith('.') or source.name.endswith((' ', '.')) or is_reserved(source.name)
            or any(ord(char) < 32 or char in '<>:"\\|?*' for char in source.name)):
        raise ValueError('ZIP dosya adı depoya gönderim için geçersiz.')
    destination = snapshot / 'archives' / source.name
    destination.parent.mkdir(parents=True)
    shutil.move(incoming, destination)
    return snapshot


def scan_archive(archive, members):
    from cryptography.hazmat.primitives.serialization import load_pem_public_key

    files = [item for item in members if not item.is_dir()]
    if not files or len(files) > MAX_FILES or sum(item.file_size for item in files) > MAX_BYTES:
        raise ValueError('ZIP içeriğinin boyutu veya dosya sayısı arşiv gönderimine uygun değil.')
    for item in files:
        path = Path(item.filename.replace('\\', '/'))
        if (any(part.casefold() in BLOCKED_NAMES or part.casefold().startswith('.env')
                or part.casefold() in ('.git', '.ssh', '.aws', '.gnupg', 'private_keys', 'secrets', 'credentials')
                for part in path.parts) or path.suffix.lower() in ('.key', '.pfx', '.p12')):
            raise ValueError('ZIP içinde hassas dosya bulundu: ' + path.name)
        if item.file_size > MAX_FILE_BYTES:
            raise ValueError('ZIP içinde tek dosya çok büyük: ' + path.name)
        with archive.open(item) as stream:
            content = stream.read(MAX_FILE_BYTES + 1)
        if len(content) > MAX_FILE_BYTES or any(pattern.search(content) for pattern in SECRET_MARKERS):
            raise ValueError('ZIP içindeki dosya güvenlik kontrolünden geçmedi: ' + path.name)
        if path.suffix.lower() == '.pem':
            try:
                load_pem_public_key(content)
            except (ValueError, TypeError) as exc:
                raise ValueError('ZIP içinde açık anahtar olmayan PEM dosyası bulundu: ' + path.name) from exc


def prepare_local_pr(app, source, upload=False, *, require_private=False, source_mode='folder',
                     expected_repository=None, expected_preview=None):
    known = repositories()
    if app not in known:
        raise ValueError('Kayıtlı olmayan uygulama')
    repo = known[app]
    if expected_repository is not None and repo != expected_repository:
        raise ValueError('Onaylanan hedef depo değişti.')
    if source_mode not in ('folder', 'zip-archive', 'zip-files'):
        raise ValueError('Kaynak gönderim biçimi geçersiz.')
    if not source or (source_mode == 'folder' and not Path(source).is_dir()):
        raise ValueError('Yerel proje klasörü bulunamadı')
    # Check authentication, full repository identity and private visibility
    # every time before cloning or writing, even if the UI checked earlier.
    verify_private_source_repository(app, expected_repository=repo)
    with tempfile.TemporaryDirectory(prefix='PM-LocalPR-') as temp:
        parent = Path(temp)
        snapshot = prepare_source_snapshot(source, parent, source_mode)
        clone = parent / 'repo'
        run('gh', 'repo', 'clone', repo, str(clone), '--', '--depth=1', '--branch=main')
        origin = run('git', 'remote', 'get-url', 'origin', cwd=clone)
        from github_sync import _normalized_origin
        if _normalized_origin(origin) != repo.casefold():
            raise ValueError('Hedef depo doğrulanamadı')
        pending = changes(snapshot, clone)
        base_commit = run('git', 'rev-parse', 'HEAD', cwd=clone)
        preview = {'repository': repo, 'source_mode': source_mode, 'base_commit': base_commit,
                   'files': [(rel.as_posix(), hashlib.sha256((snapshot / rel).read_bytes()).hexdigest())
                             for rel in pending]}
        digest = hashlib.sha256(json.dumps(preview, sort_keys=True, ensure_ascii=True).encode()).hexdigest()
        if expected_preview is not None and expected_preview != digest:
            raise ValueError('Kaynak veya hedef dal ön incelemeden sonra değişti. Değişiklikleri yeniden inceleyin.')
        if not pending:
            print('Değişiklik yok; PR oluşturulmadı.')
            return
        print('Hedef depo: ' + repo)
        print('Değişen/eklenen dosyalar: ' + str(len(pending)))
        for rel in pending:
            print('  ' + rel.as_posix())
        if not upload:
            print('SOURCE_PR_PREVIEW=' + digest)
            print('ÖN İNCELEME: GitHub üzerinde değişiklik yapılmadı.')
            return
        branch = (f'paketleme/yerel-kaynak-{digest[:32]}' if expected_preview
                  else f'paketleme/yerel-kaynak-{int(time.time())}-{os.getpid()}')
        run('git', 'switch', '-c', branch, cwd=clone)
        for rel in pending:
            destination = _reject_linked_path(clone, rel)
            _reject_linked_path(snapshot, rel)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(snapshot / rel, destination)
        force_archive = ('--force',) if source_mode == 'zip-archive' else ()
        run('git', 'add', *force_archive, '--', *(rel.as_posix() for rel in pending), cwd=clone)
        staged = run('git', 'diff', '--cached', '--name-only', cwd=clone)
        if not staged:
            print('Git farkı yok; PR oluşturulmadı.')
            return
        # The upload is deliberately limited to an isolated branch, not main.
        existing = run('git', 'ls-remote', '--heads', 'origin', 'refs/heads/' + branch,
                       cwd=clone, timeout=45) if expected_preview else ''
        url = ''
        if existing:
            run('git', 'fetch', '--depth=2', 'origin', 'refs/heads/' + branch, cwd=clone)
            if (run('git', 'rev-parse', 'FETCH_HEAD^', cwd=clone) != base_commit
                    or run('git', 'rev-parse', 'FETCH_HEAD^{tree}', cwd=clone)
                    != run('git', 'write-tree', cwd=clone)):
                raise ValueError('Önceki denemedeki GitHub dalı onaylanan dosyalarla eşleşmiyor.')
            head = run('git', 'rev-parse', 'FETCH_HEAD', cwd=clone)
            open_prs = json.loads(run(
                'gh', 'pr', 'list', '--repo', repo, '--base', 'main', '--head', branch,
                '--state', 'open', '--json', 'url,headRefOid', cwd=clone))
            if open_prs:
                if len(open_prs) != 1 or open_prs[0].get('headRefOid') != head:
                    raise ValueError('Önceki taslak PR tekil olarak doğrulanamadı.')
                url = open_prs[0]['url']
        else:
            run('git', '-c', 'user.name=Paketleme Merkezi', '-c', 'user.email=paketleme-merkezi@users.noreply.github.com',
                'commit', '-m', 'chore: review local project changes', cwd=clone)
            run('git', 'push', '-u', 'origin', branch, cwd=clone, timeout=240)
        try:
            url = url or run('gh', 'pr', 'create', '--repo', repo, '--base', 'main', '--head', branch,
                      '--title', 'Yerel kaynak değişiklikleri (inceleme)',
                      '--body', 'Paketleme Merkezi tarafından yalnızca eklenen/değiştirilen dosyalar aktarıldı. Test ve inceleme tamamlanmadan birleştirmeyin.',
                      '--draft', cwd=clone)
            number = save_pr(app, repo, url)
            print(f'TASLAK PR OLUŞTURULDU: #{number} ' + url)
            print('Bu PR sonraki kontrol ve birleştirme ekranında otomatik önerilecek.')
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            print('PR açma başarısız. Değişiklik dalı GitHub üzerinde hazır: ' + branch)
            raise


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--app', required=True)
    parser.add_argument('--source', required=True)
    parser.add_argument('--upload', action='store_true')
    parser.add_argument('--require-private', action='store_true')
    parser.add_argument('--source-mode', choices=('folder', 'zip-files', 'zip-archive'), default='folder')
    parser.add_argument('--expected-repository')
    parser.add_argument('--expected-preview')
    args = parser.parse_args()
    try:
        prepare_local_pr(args.app, args.source, upload=args.upload, require_private=args.require_private,
                         source_mode=args.source_mode, expected_repository=args.expected_repository,
                         expected_preview=args.expected_preview)
    except (ValueError, OSError, zipfile.BadZipFile, RuntimeError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        parser.exit(1, f'Yerel kaynak PR işlemi başarısız: {exc}\n')


if __name__ == '__main__':
    main()
