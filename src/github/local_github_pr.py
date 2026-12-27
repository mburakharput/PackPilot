"""Review and optionally upload local source changes as a GitHub pull request.

No local source edits, direct main merges, tags, or Releases. Remote writes require
both --upload and a GUI-side explicit confirmation.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import json
import hashlib
import io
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
from github_source_sync import plan as sync_plan, protected as sync_protected
from path_safety import reject_reparse_components, validate_upload_location

from source_limits import (MAX_FILES, MAX_TOTAL_BYTES as MAX_BYTES,
                           MAX_SINGLE_FILE_BYTES as MAX_FILE_BYTES,
                           validate_source_size)
BLOCKED_NAMES = {'.npmrc', '.pypirc', '.netrc', 'id_rsa', 'id_ed25519',
                 'credentials.json', 'service-account.json', 'token.json',
                 '.git-credentials', 'secrets.json'}
SECRET_MARKERS = (
    re.compile(rb'-----BEGIN (?:RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----'),
    re.compile(rb'gh[pousr]_[A-Za-z0-9_]{25,}'),
    re.compile(rb'github_pat_[A-Za-z0-9_]{25,}'),
)


def check_upload_safety(files, *, root=None, progress=None):
    """Conservative path and known-secret checks; never log secret names/values."""
    total = len(files)
    next_report = 0.0
    for index, path in enumerate(files, 1):
        if progress is not None and (time.monotonic() >= next_report or index == total):
            progress(index, total)
            next_report = time.monotonic() + 0.5
        try:
            relative = path.relative_to(root) if root is not None else path
            validate_upload_location(relative.as_posix())
        except (ValueError, OSError) as exc:
            raise ValueError('Hassas dosya yolu veya geçersiz kaynak yolu; gönderim engellendi.') from exc
        if path.stat().st_size > MAX_FILE_BYTES:
            raise ValueError('Tek dosya kaynak sınırını aşıyor; gönderim engellendi.')
        content = path.read_bytes()
        if any(pattern.search(content) for pattern in SECRET_MARKERS):
            raise ValueError('gizli anahtar örüntüsü bulundu; gönderim engellendi.')
        if content.startswith((b'PK\x03\x04', b'PK\x05\x06', b'PK\x07\x08')):
            try:
                from generic_exe import validate_zip_inventory
                with zipfile.ZipFile(io.BytesIO(content)) as nested:
                    nested_members = validate_zip_inventory(nested)
                    scan_archive(nested, nested_members)
            except (zipfile.BadZipFile, OSError, ValueError) as exc:
                raise ValueError('İç arşiv doğrulanamadı; gönderim engellendi.') from exc


def run(*args, cwd=None, timeout=180):
    result = subprocess.run(args, cwd=cwd, check=True, capture_output=True,
                            text=True, encoding='utf-8', errors='replace', timeout=timeout,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    return result.stdout.strip()


def github_commit_identity():
    """Return the authenticated GitHub user's commit identity.

    Use GitHub's stable numeric account ID + login noreply address so commits
    are attributed to the authenticated account without exposing a private email.
    """
    try:
        account = json.loads(run('gh', 'api', 'user'))
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired, ValueError) as exc:
        raise ValueError('GitHub commit kimliği doğrulanamadı; kaynak gönderimi durduruldu.') from exc
    login = account.get('login') if isinstance(account, dict) else None
    account_id = account.get('id') if isinstance(account, dict) else None
    display_name = account.get('name') if isinstance(account, dict) else None
    if (not isinstance(login, str) or not re.fullmatch(r'[A-Za-z0-9-]+', login)
            or not isinstance(account_id, int) or account_id <= 0):
        raise ValueError('GitHub hesap bilgileri geçersiz; commit oluşturulmadı.')
    # GitHub profile names are user-controlled. Keep commit metadata to one
    # printable line so a newline/control character cannot inject malformed
    # author headers or make the resulting commit identity ambiguous.
    candidate = display_name.strip() if isinstance(display_name, str) else ''
    if candidate and not any(ord(char) < 32 or ord(char) == 127 for char in candidate):
        name = candidate
    else:
        name = login
    return name, f'{account_id}+{login}@users.noreply.github.com'


def stage_git_paths(clone, paths, *, update_only=False, force=False):
    """Stage only approved paths without exceeding Windows process argument limits.

    Git's pathspec separator protects filenames beginning with a dash. Keep the
    UTF-16 command-line budget small enough for Windows even for long paths.
    The caller already validates each path and explicitly approves deletions.
    """
    options = ('-u',) if update_only else (('--force',) if force else ())
    command = ('git', 'add', *options, '--')
    budget = 6000  # Conservative below Windows subprocess command-line limits.
    base_length = sum(len(part.encode('utf-16-le')) // 2 + 3 for part in command)
    batch = []
    size = base_length
    for path in paths:
        name = Path(path).as_posix()
        if not name or Path(name).is_absolute() or '..' in Path(name).parts:
            raise ValueError('Git için geçersiz veya güvenli olmayan dosya yolu.')
        cost = len(name.encode('utf-16-le')) // 2 + 3
        if base_length + cost > budget:
            raise ValueError('Tek dosya yolu Windows komut sınırını aşıyor.')
        if batch and (len(batch) >= 64 or size + cost > budget):
            run(*command, *batch, cwd=clone)
            batch = []
            size = base_length
        batch.append(name)
        size += cost
    if batch:
        run(*command, *batch, cwd=clone)


def _reject_linked_path(root, relative):
    """Reject symlinks, junctions and reparse points in every existing component."""
    try:
        return reject_reparse_components(root, relative)
    except (OSError, ValueError) as exc:
        raise ValueError('Bağlantılı veya güvenli olmayan kaynak/depo yolu engellendi.') from exc


def changes(snapshot, clone, *, progress=None, trace=None):
    """Return only added/modified files; never delete files in the remote repo."""
    snapshot, clone = Path(snapshot), Path(clone)
    files = sorted(p for p in snapshot.rglob('*') if p.is_file() or p.is_symlink())
    # Reject links before stat(), read_bytes(), or destination traversal.
    for p in files:
        _reject_linked_path(snapshot, p.relative_to(snapshot))
    warn_near_limit = validate_source_size(len(files), sum(p.stat().st_size for p in files))
    if warn_near_limit:
        print('UYARI: Kaynak gönderim sınırına yaklaşıyor; dosya listesini dikkatle inceleyin.', flush=True)
    check_upload_safety(files, root=snapshot)
    changed = []
    next_progress = 0.0
    for index, p in enumerate(files, 1):
        if progress is not None:
            now = time.monotonic()
            if now >= next_progress or index == len(files):
                progress(index, len(files))
                next_progress = now + 0.5
        rel = p.relative_to(snapshot)
        if trace is not None:
            trace(index, len(files), rel.as_posix())
        q = _reject_linked_path(clone, rel)
        if q.exists() and not q.is_file():
            raise ValueError('Dosya/klasör türü çakışıyor: ' + rel.as_posix())
        if not q.exists() or hashlib.sha256(p.read_bytes()).digest() != hashlib.sha256(q.read_bytes()).digest():
            changed.append(rel)
    return changed


def _validate_default_branch(value):
    """Accept a GitHub default branch only when it is a valid, bounded ref name."""
    if (not isinstance(value, str) or not value or len(value) > 255 or value.startswith('-')
            or value.startswith('/') or value.endswith(('/', '.')) or value == '.'
            or value == '..' or '..' in value or '@{' in value
            or any(ord(ch) < 32 or ch.isspace() or ch in '~^:?*[\\' for ch in value)):
        raise ValueError('GitHub varsayılan dalı geçersiz; işlem durduruldu.')
    parts = value.split('/')
    if any(not part or part in ('.', '..') or part.endswith('.lock') for part in parts):
        raise ValueError('GitHub varsayılan dalı geçersiz; işlem durduruldu.')
    return value


def verify_private_source_repository(app, *, expected_repository=None, expected_default_branch=None):
    """Read-only check of repository identity, privacy and default branch."""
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
    default_branch = _validate_default_branch(metadata.get('default_branch'))
    if expected_default_branch is not None and default_branch != expected_default_branch:
        raise ValueError('Depo varsayılan dalı önizlemeden sonra değişti; yeniden inceleyin.')
    return {'repository': repo, 'private': True, 'verified': True,
            'default_branch': default_branch}


def prepare_source_snapshot(source, parent, source_mode, *, progress=None):
    from generic_exe import unpack_project, validate_zip_inventory
    from local_source_prepare import _path_has_link_component

    if source_mode == 'folder':
        return copy_project(source, parent / 'snapshot', progress=progress)
    source = Path(source)
    from archive_source import is_source_archive, convert_to_zip
    if _path_has_link_component(source) or not is_source_archive(source):
        raise ValueError('Yerel arşiv bulunamadı veya yol bağlantı içeriyor.')
    if source.suffix.lower() != '.zip':
        # Convert RAR/7z/tar to an isolated, bounded ZIP without extracting paths.
        converted = parent / 'converted.zip'
        convert_to_zip(source, converted)
        source = converted
    limit = MAX_FILE_BYTES if source_mode == 'zip-archive' else MAX_BYTES
    with source.open('rb') as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError('ZIP gönderim biçimi için dosya çok büyük.')
    incoming = parent / 'input.zip'
    incoming.write_bytes(data)
    with zipfile.ZipFile(incoming) as archive:
        members = validate_zip_inventory(archive)
        # Inspect every ZIP representation, including archives unpacked as source files.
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


def scan_archive(archive, members, *, _depth=0, _budget=None):
    """Inspect paths and contents recursively for bounded ZIP-based containers."""
    from cryptography.hazmat.primitives.serialization import load_pem_public_key
    from generic_exe import validate_zip_inventory
    if _budget is None:
        _budget = {'entries': 0, 'bytes': 0}
    if _depth > 4:
        raise ValueError('İç içe arşiv derinliği güvenli sınırı aşıyor.')
    files = [item for item in members if not item.is_dir()]
    _budget['entries'] += len(files)
    _budget['bytes'] += sum(item.file_size for item in files)
    if not files or _budget['entries'] > MAX_FILES or _budget['bytes'] > MAX_BYTES:
        raise ValueError('Arşiv içeriğinin boyutu veya dosya sayısı güvenli sınırı aşıyor.')
    nested_suffixes = {'.zip', '.jar', '.whl', '.docx', '.xlsx', '.pptx'}
    for item in files:
        try:
            normalized = validate_upload_location(item.filename)
        except (ValueError, OSError) as exc:
            raise ValueError('Arşivde hassas veya geçersiz kaynak yolu bulundu.') from exc
        path = Path(*normalized)
        unix_mode = item.external_attr >> 16
        windows_attributes = item.external_attr & 0xFFFF
        if ((unix_mode & 0o170000) == 0o120000 or windows_attributes & 0x400):
            raise ValueError('Arşivde bağlantı veya yeniden yönlendirme girdisi bulundu.')
        if item.file_size > MAX_FILE_BYTES:
            raise ValueError('Arşivdeki tek dosya kaynak sınırını aşıyor.')
        with archive.open(item) as stream:
            content = stream.read(MAX_FILE_BYTES + 1)
        if (len(content) > MAX_FILE_BYTES or
                any(pattern.search(content) for pattern in SECRET_MARKERS)):
            raise ValueError('Arşiv içindeki dosya güvenlik kontrolünden geçmedi.')
        if path.suffix.lower() in nested_suffixes and content.startswith(b'PK\x03\x04'):
            try:
                with zipfile.ZipFile(io.BytesIO(content)) as nested:
                    nested_members = validate_zip_inventory(nested)
                    scan_archive(nested, nested_members, _depth=_depth + 1, _budget=_budget)
            except (zipfile.BadZipFile, OSError, ValueError) as exc:
                raise ValueError('İç arşiv doğrulanamadı; gönderim engellendi.') from exc
        if path.suffix.lower() == '.pem':
            try:
                load_pem_public_key(content)
            except (ValueError, TypeError) as exc:
                raise ValueError('Arşivde açık anahtar olmayan PEM girdisi bulundu.') from exc


def prepare_local_pr(app, source, upload=False, *, require_private=False, source_mode='folder',
                     expected_repository=None, expected_preview=None, sync=False, expected_deletions=None,
                     allow_workflows=False, expected_workflow_changes=None):
    known = repositories()
    if app not in known:
        raise ValueError('Kayıtlı olmayan uygulama')
    repo = known[app]
    if expected_repository is not None and repo != expected_repository:
        raise ValueError('Onaylanan hedef depo değişti.')
    if source_mode not in ('folder', 'zip-archive', 'zip-files'):
        raise ValueError('Kaynak gönderim biçimi geçersiz.')
    if sync and source_mode == 'zip-archive':
        raise ValueError('Eşitleme için ZIP içeriğini açarak gönderin; tek arşiv eşitlenemez.')
    if allow_workflows and not sync:
        raise ValueError('Workflow eşitlemesi için depo eşitleme modu gerekli.')
    if sync and upload and (not expected_preview or expected_deletions is None or
                            (allow_workflows and expected_workflow_changes is None)):
        raise ValueError('Silme onaylı eşitleme ön incelemesi zorunlu.')
    if not source or (source_mode == 'folder' and not Path(source).is_dir()):
        raise ValueError('Yerel proje klasörü bulunamadı')
    # Check authentication, full repository identity and private visibility
    # every time before cloning or writing, even if the UI checked earlier.
    # Upload's original four rechecks remain mandatory but share one
    # displayed journal stage. Preview retains its four detailed stages.
    stage_total = 3 if upload else 4
    print(f'[1/{stage_total}] ' + ('Ön inceleme kanıtları yeniden doğrulanıyor' if upload else 'Hedef özel depo doğrulanıyor'), flush=True)
    repository_metadata = verify_private_source_repository(app, expected_repository=repo)
    default_branch = repository_metadata['default_branch']
    with tempfile.TemporaryDirectory(prefix='PM-LocalPR-') as temp:
        parent = Path(temp)
        def source_progress(message):
            # Worker stdout is forwarded through queued Qt signals, never by
            # directly updating Qt widgets from this subprocess.
            print('Kaynak hazırlığı: ' + message, flush=True)
        if not upload:
            print(f'[2/{stage_total}] Güvenli kaynak kopyası ve güvenlik taraması hazırlanıyor', flush=True)
        print('Kaynak çalışma kopyası hazırlanıyor; büyük projelerde bu işlem sürebilir.', flush=True)
        snapshot = prepare_source_snapshot(source, parent, source_mode, progress=source_progress)
        # Sync must not bypass the credential scanner just because it computes
        # its file differences through the protected-file-aware sync planner.
        snapshot_files = sorted(path for path in snapshot.rglob('*') if path.is_file() or path.is_symlink())
        for candidate in snapshot_files:
            _reject_linked_path(snapshot, candidate.relative_to(snapshot))
        warn_near_limit = validate_source_size(len(snapshot_files), sum(path.stat().st_size for path in snapshot_files))
        if warn_near_limit:
            print('UYARI: Kaynak gönderim sınırına yaklaşıyor; dosya listesini dikkatle inceleyin.', flush=True)
        print(f'Güvenlik taraması başladı: {len(snapshot_files)} dosya', flush=True)
        check_upload_safety(snapshot_files, root=snapshot, progress=lambda done, total:
            print(f'Güvenlik taraması: {done}/{total} dosya kontrol ediliyor', flush=True))
        if not upload:
            print('Kaynak güvenlik taraması ve hazırlığı tamamlandı.', flush=True)
            print(f'[3/{stage_total}] GitHub kaynağı indiriliyor ve dosyalar karşılaştırılıyor', flush=True)
        else:
            print('Ön inceleme kanıtı: kaynak güvenliği tekrar doğrulandı', flush=True)
        clone = parent / 'repo'
        print('GitHub kaynak deposu karşılaştırma için indiriliyor…', flush=True)
        clone_started = time.monotonic()
        verify_private_source_repository(app, expected_repository=repo,
                                         expected_default_branch=default_branch)
        run('gh', 'repo', 'clone', repo, str(clone), '--', '--depth=1',
            '--branch=' + default_branch)
        print(f'GitHub kaynak indirme tamamlandı ({time.monotonic() - clone_started:.2f} sn).', flush=True)
        print('GitHub kaynak deposu indirildi; dosyalar karşılaştırılıyor.', flush=True)
        compare_started = time.monotonic()
        from pr_freeze_diagnostics import StallMonitor
        # This monitor runs in the worker subprocess and exposes the actual
        # comparison filename and all Python thread stacks if it stalls.
        compare_monitor = StallMonitor('github-compare', threshold=6.0).start()
        compare_monitor.beat('remote origin check')
        origin = run('git', 'remote', 'get-url', 'origin', cwd=clone)
        from github_sync import _normalized_origin
        if _normalized_origin(origin) != repo.casefold():
            raise ValueError('Hedef depo doğrulanamadı')
        def comparison_progress(done, total):
            print(f'GitHub fark karşılaştırması: {done}/{total} dosya incelendi', flush=True)
        def comparison_trace(index, total, name):
            compare_monitor.beat(f'file {index}/{total}: {name}')
        pending = [] if sync else changes(snapshot, clone, progress=comparison_progress,
                                          trace=comparison_trace)
        if sync:
            tracked_output = run('git', 'ls-files', '-z', cwd=clone)
            if not tracked_output:
                raise ValueError('İzlenen depo dosyaları belirlenemedi; eşitleme durduruldu.')
            tracked = tracked_output.split('\0')
            if tracked and not tracked[-1]:
                tracked.pop()
            comparison = sync_plan(snapshot, clone, tracked, reject_link=_reject_linked_path,
                                   allow_workflows=allow_workflows,
                                   progress=comparison_progress, trace=comparison_trace)
            # These files remain on remote and must not be overwritten in sync mode
            # without a separate, explicit normal update flow.
            pending = [Path(name) for name in comparison['added'] + comparison['modified']]
        else:
            comparison = {'added': [], 'modified': [], 'deleted': [], 'protected': [], 'workflow_changes': []}
        compare_monitor.stop()
        print(f'GitHub dosya karşılaştırması tamamlandı ({time.monotonic() - compare_started:.2f} sn).', flush=True)
        if not upload:
            print('GitHub dosyaları karşılaştırıldı.', flush=True)
            print(f'[4/{stage_total}] Dosya değişiklik planı doğrulanıyor', flush=True)
        else:
            print('Ön inceleme kanıtı: GitHub dosyaları yeniden karşılaştırıldı', flush=True)
        verify_private_source_repository(app, expected_repository=repo,
                                         expected_default_branch=default_branch)
        check_upload_safety(snapshot_files, root=snapshot)
        base_commit = run('git', 'rev-parse', 'HEAD', cwd=clone)
        preview = {'repository': repo, 'default_branch': default_branch,
                   'source_mode': source_mode, 'sync': bool(sync),
                   'base_commit': base_commit, 'deleted': comparison['deleted'],
                   'protected': comparison['protected'],
                   'files': [(rel.as_posix(), hashlib.sha256((snapshot / rel).read_bytes()).hexdigest())
                             for rel in pending]}
        digest = hashlib.sha256(json.dumps(preview, sort_keys=True, ensure_ascii=True).encode()).hexdigest()
        if expected_preview is not None and expected_preview != digest:
            raise ValueError('Kaynak veya hedef dal ön incelemeden sonra değişti. Değişiklikleri yeniden inceleyin.')
        if sync:
            print('SOURCE_PR_PLAN=' + json.dumps(comparison, ensure_ascii=False, separators=(',', ':')), flush=True)
            if upload and allow_workflows and expected_workflow_changes != len(comparison.get('workflow_changes', [])):
                raise ValueError('Workflow değişiklik adedi onaydan sonra değişti; yeniden önizleme gerekli.')
            if upload and expected_deletions != len(comparison['deleted']):
                raise ValueError('Silme adedi onaydan sonra değişti; yeniden önizleme gerekli.')
        if not pending and not comparison['deleted']:
            if upload:
                print('[2/3] İzole PR dalı için gönderilecek değişiklik bulunamadı', flush=True)
                print('[3/3] Değişiklik olmadığı için taslak PR oluşturulmadı', flush=True)
            print('Değişiklik yok; PR oluşturulmadı.')
            return
        print('Hedef depo: ' + repo)
        print('Değişen/eklenen dosyalar: ' + str(len(pending)))
        for rel in pending:
            print('  +/~ ' + rel.as_posix())
        for name in comparison['deleted']:
            print('  SİLİNECEK ' + name)
        if sync:
            print('Silinecek: ' + str(len(comparison['deleted'])) + ', korunacak: ' + str(len(comparison['protected'])) +
                  ', Actions workflow değişikliği: ' + str(len(comparison.get('workflow_changes', []))), flush=True)
        if not upload:
            print('Değişiklik planı doğrulandı; açık onay bekleniyor.', flush=True)
        else:
            print('Ön inceleme kanıtı: değişiklik planı ve açık onay eşleşti', flush=True)
        if not upload:
            print('SOURCE_PR_PREVIEW=' + digest)
            print('ÖN İNCELEME: GitHub üzerinde değişiklik yapılmadı.')
            return
        print('[2/3] İzole PR dalı hazırlanıyor ve değişiklikler gönderiliyor', flush=True)
        branch = (f'paketleme/yerel-kaynak-{digest[:32]}' if expected_preview
                  else f'paketleme/yerel-kaynak-{int(time.time())}-{os.getpid()}')
        run('git', 'switch', '-c', branch, cwd=clone)
        if sync:
            # Remove explicitly previewed *tracked* obsolete files first. This
            # also supports safe file-to-folder and folder-to-file transitions.
            for name in comparison['deleted']:
                destination = _reject_linked_path(clone, Path(name))
                destination.unlink()  # Isolated clone only, never original/main.
            for rel in pending:
                destination = _reject_linked_path(clone, rel)
                if destination.is_dir():
                    try:
                        destination.rmdir()  # Must now be empty, otherwise fail closed.
                    except OSError as exc:
                        raise ValueError('Dizin çakışması; korunan/izlenmeyen dosya olabilir: ' + rel.as_posix()) from exc
        for rel in pending:
            destination = _reject_linked_path(clone, rel)
            _reject_linked_path(snapshot, rel)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(snapshot / rel, destination)
        if sync and comparison['deleted']:
            stage_git_paths(clone, comparison['deleted'], update_only=True)
        # Every path in `pending` has already passed check_upload_safety() and explicit
        # user preview approval. Use `--force` so approved files matched by a nested
        # .gitignore (e.g. Tauri 2 src-tauri/gen/schemas/*.json) do not fail `git add`.
        if pending:
            stage_git_paths(clone, pending, force=True)
        print('İzole PR dalındaki değişiklikler hazırlandı.', flush=True)
        staged = run('git', 'diff', '--cached', '--name-only', cwd=clone)
        if not staged:
            print('[3/3] Değişiklik olmadığı için taslak PR oluşturulmadı', flush=True)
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
                'gh', 'pr', 'list', '--repo', repo, '--base', default_branch, '--head', branch,
                '--state', 'open', '--json', 'url,headRefOid', cwd=clone))
            if open_prs:
                if len(open_prs) != 1 or open_prs[0].get('headRefOid') != head:
                    raise ValueError('Önceki taslak PR tekil olarak doğrulanamadı.')
                url = open_prs[0]['url']
        else:
            commit_name, commit_email = github_commit_identity()
            run('git', '-c', 'user.name=' + commit_name, '-c', 'user.email=' + commit_email,
                'commit', '-m', 'chore: review local project changes', cwd=clone)
            head = run('git', 'rev-parse', 'HEAD', cwd=clone)
            verify_private_source_repository(app, expected_repository=repo,
                                             expected_default_branch=default_branch)
            check_upload_safety(snapshot_files, root=snapshot)
            run('git', 'push', '-u', 'origin', branch, cwd=clone, timeout=240)
        try:
            verify_private_source_repository(app, expected_repository=repo,
                                             expected_default_branch=default_branch)
            check_upload_safety(snapshot_files, root=snapshot)
            url = url or run('gh', 'pr', 'create', '--repo', repo, '--base', default_branch, '--head', branch,
                      '--title', 'Yerel kaynak ' + ('eşitleme' if sync else 'değişiklikleri') + ' (inceleme)',
                      '--body', ('PackPilot güvenli eşitleme: onaylanan silme listesi dahil. ' if sync else
                                 'Paketleme Merkezi tarafından yalnızca eklenen/değiştirilen dosyalar aktarıldı. ') +
                                'Test ve inceleme tamamlanmadan birleştirmeyin.',
                      '--draft', cwd=clone)
            print('[3/3] GitHub taslak PR bağlantısı doğrulanıyor', flush=True)
            number = save_pr(app, repo, url, owned_head=(branch, head))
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
    parser.add_argument('--sync', action='store_true')
    parser.add_argument('--expected-deletions', type=int)
    parser.add_argument('--allow-workflows', action='store_true')
    parser.add_argument('--expected-workflow-changes', type=int)
    args = parser.parse_args()
    try:
        prepare_local_pr(args.app, args.source, upload=args.upload, require_private=args.require_private,
                         source_mode=args.source_mode, expected_repository=args.expected_repository,
                         expected_preview=args.expected_preview, sync=args.sync,
                         expected_deletions=args.expected_deletions, allow_workflows=args.allow_workflows,
                         expected_workflow_changes=args.expected_workflow_changes)
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or '').strip()
        suffix = f'\nGit/GH çıktısı: {detail[:600]}' if detail else ''
        parser.exit(1, f'Yerel kaynak PR işlemi başarısız: {exc}{suffix}\n')
    except (ValueError, OSError, zipfile.BadZipFile, RuntimeError, subprocess.TimeoutExpired) as exc:
        parser.exit(1, f'Yerel kaynak PR işlemi başarısız: {exc}\n')


if __name__ == '__main__':
    main()
