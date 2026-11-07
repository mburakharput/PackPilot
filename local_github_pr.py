"""Review and optionally upload local source changes as a GitHub pull request.

No source edits, deletions, merges, tags, or Releases. Remote writes require
both --upload and a GUI-side explicit confirmation.
"""
import argparse
import hashlib
import os
import re
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

from github_sync import repositories
from local_source_prepare import copy_project
from pr_tracking import save_pr

MAX_FILES = 1500
MAX_BYTES = 150 * 1024 * 1024
BLOCKED_NAMES = {'.npmrc', '.pypirc', '.netrc', 'id_rsa', 'id_ed25519',
                 'credentials.json', 'service-account.json', 'token.json',
                 '.git-credentials', 'secrets.json'}
SECRET_MARKERS = (
    re.compile(rb'-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----'),
    re.compile(rb'gh[pousr]_[A-Za-z0-9_]{25,}'),
    re.compile(rb'github_pat_[A-Za-z0-9_]{25,}'),
)


def check_upload_safety(files):
    """Conservative known-secret checks; not a substitute for manual review."""
    for path in files:
        if path.name.lower() in BLOCKED_NAMES or path.name.lower().startswith('.env'):
            raise ValueError('Hassas dosya gönderimi engellendi: ' + path.name)
        if path.stat().st_size > 25 * 1024 * 1024:
            raise ValueError('Tek dosya çok büyük, inceleme gerekli: ' + path.name)
        # Binary contents are not printed to logs; search only for known credentials.
        content = path.read_bytes()
        if any(pattern.search(content) for pattern in SECRET_MARKERS):
            raise ValueError('Olası gizli anahtar bulundu; aktarım engellendi: ' + path.name)



def run(*args, cwd=None, timeout=180):
    result = subprocess.run(args, cwd=cwd, check=True, capture_output=True,
                            text=True, encoding='utf-8', errors='replace', timeout=timeout)
    return result.stdout.strip()


def changes(snapshot, clone):
    """Return only added/modified files; never delete files in the remote repo."""
    snapshot, clone = Path(snapshot), Path(clone)
    files = sorted(p for p in snapshot.rglob('*') if p.is_file())
    if len(files) > MAX_FILES or sum(p.stat().st_size for p in files) > MAX_BYTES:
        raise ValueError('Kaynak çok büyük; dosyalar elle incelenmeli')
    check_upload_safety(files)
    changed = []
    for p in files:
        rel = p.relative_to(snapshot)
        q = clone / rel
        if q.exists() and not q.is_file():
            raise ValueError('Dosya/klasör türü çakışıyor: ' + rel.as_posix())
        if not q.exists() or hashlib.sha256(p.read_bytes()).digest() != hashlib.sha256(q.read_bytes()).digest():
            changed.append(rel)
    return changed


def prepare_local_pr(app, source, upload=False):
    known = repositories()
    if app not in known:
        raise ValueError('Kayıtlı olmayan uygulama')
    repo = known[app]
    if not source or not Path(source).is_dir():
        raise ValueError('Yerel proje klasörü bulunamadı')
    # Authentication and repository access are checked before any remote mutation.
    run('gh', 'auth', 'status')
    with tempfile.TemporaryDirectory(prefix='PM-LocalPR-') as temp:
        parent = Path(temp)
        snapshot = copy_project(source, parent / 'snapshot')
        clone = parent / 'repo'
        run('gh', 'repo', 'clone', repo, str(clone), '--', '--depth=1', '--branch=main')
        origin = run('git', 'remote', 'get-url', 'origin', cwd=clone)
        from github_sync import _normalized_origin
        if _normalized_origin(origin) != repo.casefold():
            raise ValueError('Hedef depo doğrulanamadı')
        pending = changes(snapshot, clone)
        if not pending:
            print('Değişiklik yok; PR oluşturulmadı.')
            return
        print('Hedef depo: ' + repo)
        print('Değişen/eklenen dosyalar: ' + str(len(pending)))
        for rel in pending:
            print('  ' + rel.as_posix())
        if not upload:
            print('ÖN İNCELEME: GitHub üzerinde değişiklik yapılmadı.')
            return
        branch = f'paketleme/yerel-kaynak-{int(time.time())}-{os.getpid()}'
        run('git', 'switch', '-c', branch, cwd=clone)
        for rel in pending:
            destination = clone / rel
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(snapshot / rel, destination)
        run('git', 'add', '--', *(rel.as_posix() for rel in pending), cwd=clone)
        staged = run('git', 'diff', '--cached', '--name-only', cwd=clone)
        if not staged:
            print('Git farkı yok; PR oluşturulmadı.')
            return
        # The upload is deliberately limited to an isolated branch, not main.
        run('git', '-c', 'user.name=Paketleme Merkezi', '-c', 'user.email=paketleme-merkezi@users.noreply.github.com',
            'commit', '-m', 'chore: review local project changes', cwd=clone)
        run('git', 'push', '-u', 'origin', branch, cwd=clone, timeout=240)
        try:
            url = run('gh', 'pr', 'create', '--repo', repo, '--base', 'main', '--head', branch,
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
    args = parser.parse_args()
    try:
        prepare_local_pr(args.app, args.source, upload=args.upload)
    except (ValueError, OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        parser.exit(1, f'Yerel kaynak PR işlemi başarısız: {exc}\n')


if __name__ == '__main__':
    main()
