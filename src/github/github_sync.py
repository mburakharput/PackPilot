"""Safe, non-publishing GitHub source synchronization for known private projects."""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
from project_registry import registry_path
from path_safety import resolve_existing
import json
import os
import re
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from technology_detection import detect_project

# Historical fixed repository names must not pre-register user applications.
REPOSITORIES = {}  # Mutable view shared with existing imports; never hardcode repositories.


def repositories():
    """Resolve GitHub sources exclusively from saved user projects."""
    from project_registry import load
    custom = load(registry_path())
    return {p['id']: p['repository'] for p in custom
            if p['enabled'] and p['source_type'] == 'github'}


# Separate CLI processes must see the saved account inventory, even before
# the Qt application has opened and populated its in-memory application list.
REPOSITORIES.update(repositories())


def run(*args, cwd=None):
    return subprocess.run(args, cwd=cwd, check=True, capture_output=True,
                          text=True, encoding='utf-8', errors='strict', timeout=120,
                          creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).stdout.strip()


def receipt_path(destination):
    destination = Path(destination).expanduser().absolute()
    return destination.with_name(destination.name + '.source.json')


def _normalized_origin(value):
    value = value.strip().rstrip('/')
    if value.startswith('git@github.com:'):
        value = value[len('git@github.com:'):]
    elif value.startswith('https://github.com/'):
        value = value[len('https://github.com/'):]
    elif value.startswith('http://github.com/'):
        value = value[len('http://github.com/'):]
    else:
        return ''
    return value.removesuffix('.git').casefold()


def _validate_source(app, destination):
    destination = Path(destination)
    if ((destination / '.git').is_symlink() or
            getattr(destination / '.git', 'is_junction', lambda: False)()):
        raise ValueError('Kaynak Git metadata bağlantı içeriyor; güvenli biçimde doğrulanamadı')
    for current, directories, filenames in os.walk(destination, followlinks=False):
        current_path = Path(current)
        for name in (*directories, *filenames):
            entry = current_path / name
            if entry.is_symlink() or getattr(entry, 'is_junction', lambda: False)():
                raise ValueError('İndirilen kaynak bağlantı veya junction içeriyor; işlem durduruldu')
        directories[:] = [name for name in directories if name != '.git']
    # GitHub checkout identity comes from the saved repository and pinned Git
    # commit, not from an application-name-specific list of required files.
    detection = detect_project(destination)
    if detection['issues']:
        raise ValueError('Kaynak teknoloji incelemesi başarısız: ' + '; '.join(detection['issues']))
    evidence = detection['evidence']
    if not evidence:
        raise ValueError('Kaynakta doğrulanabilir proje/teknoloji yapılandırması bulunamadı')
    return evidence


def _write_receipt(destination, data):
    path = receipt_path(destination)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                         prefix='.source-receipt-', suffix='.tmp',
                                         delete=False) as stream:
            temporary = stream.name
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)
    return path


def verify_source_receipt(app, destination):
    """Verify the same registered repository, branch, commit and source profile."""
    known = repositories()
    if app not in known:
        raise ValueError('Seçili uygulama için GitHub deposu kayıtlı değil')
    destination = resolve_existing(Path(destination).expanduser())
    path = receipt_path(destination)
    try:
        receipt = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError('GitHub kaynak doğrulama kaydı bulunamadı; kaynak yeniden alınmalı') from exc
    if (not isinstance(receipt, dict) or receipt.get('schema') != 1
            or receipt.get('app') != app or receipt.get('repository') != known[app]):
        raise ValueError('GitHub kaynak kimliği seçili uygulamayla uyuşmuyor')
    commit = receipt.get('commit_sha', '')
    if not isinstance(commit, str) or not re.fullmatch(r'[0-9a-f]{40}', commit):
        raise ValueError('Kaynak commit SHA doğrulanamadı')
    actual_origin = _normalized_origin(run('git', 'remote', 'get-url', 'origin', cwd=destination))
    if actual_origin != known[app].casefold():
        raise ValueError('Kaynak deposu kayıtlı uygulama deposuyla uyuşmuyor')
    actual_commit = run('git', 'rev-parse', 'HEAD', cwd=destination).lower()
    if actual_commit != commit:
        raise ValueError('Kaynak commit değişmiş; doğrulanmış kaynak yeniden alınmalı')
    branch = run('git', 'branch', '--show-current', cwd=destination)
    if not branch or branch != receipt.get('branch'):
        raise ValueError('Kaynak dalı doğrulama kaydıyla uyuşmuyor')
    files = _validate_source(app, destination)
    if sorted(receipt.get('profile_files', [])) != sorted(files):
        raise ValueError('Kaynak dosya profili doğrulama kaydıyla uyuşmuyor')
    return receipt


def _receipt(app, repository, destination):
    actual_origin = _normalized_origin(run('git', 'remote', 'get-url', 'origin', cwd=destination))
    if actual_origin != repository.casefold():
        raise ValueError('İndirilen deponun origin adresi kayıtlı profile uymuyor')
    branch = run('git', 'branch', '--show-current', cwd=destination)
    if not branch:
        raise ValueError('GitHub kaynak dalı belirlenemedi; ayrık HEAD kabul edilmedi')
    commit = run('git', 'rev-parse', 'HEAD', cwd=destination).lower()
    if not re.fullmatch(r'[0-9a-f]{40}', commit):
        raise ValueError('GitHub kaynak commit SHA değeri doğrulanamadı')
    if run('git', 'status', '--porcelain', cwd=destination):
        raise ValueError('İndirilen kaynak temiz değil; sonraki aşama başlatılmadı')
    files = _validate_source(app, destination)
    return {'schema': 1, 'app': app, 'repository': repository, 'branch': branch,
            'commit_sha': commit, 'profile_files': files,
            'verified_at': datetime.now(timezone.utc).isoformat()}


def _friendly_git_error(exc):
    details = '\n'.join(str(item or '') for item in (exc.stderr, exc.stdout)).casefold()
    if any(token in details for token in ('authentication failed', 'not logged', 'authentication required', '403', '401')):
        return ValueError('GitHub erişimi doğrulanamadı. GitHub hesabınızı bağlayıp depo iznini kontrol edin.')
    if any(token in details for token in ('repository not found', '404', 'not found')):
        return ValueError('Kayıtlı GitHub deposu bulunamadı veya bu hesaba açık değil.')
    if any(token in details for token in ('could not resolve host', 'connection timed out', 'network is unreachable')):
        return ValueError('GitHub bağlantısı kurulamadı. İnternet bağlantısını kontrol edip yeniden deneyin.')
    return ValueError('GitHub kaynak işlemi başarısız oldu; kimlik doğrulama, depo erişimi ve bağlantıyı kontrol edin.')


def sync(app: str, destination: Path) -> str:
    """Clone via authenticated gh CLI or fast-forward the existing clean worktree.

    Never resets branches, overwrites modified files, pushes, tags or publishes.
    """
    known = repositories()
    if app not in known:
        raise ValueError('Bilinmeyen uygulama: uygulama profiline GitHub deposu ekleyin')
    raw_destination = Path(destination).expanduser()
    if raw_destination.is_symlink() or getattr(raw_destination, 'is_junction', lambda: False)():
        raise ValueError('Hedef çalışma alanı bağlantı olamaz')
    destination = raw_destination.resolve()
    repository = known[app]
    if destination.exists() and not destination.is_dir():
        raise ValueError('Hedef klasör değil')
    if not destination.exists() or not any(destination.iterdir()):
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            run('gh', 'auth', 'status')
            with tempfile.TemporaryDirectory(prefix='.pm-source-', dir=destination.parent) as staging:
                checkout = Path(staging) / 'checkout'
                run('gh', 'repo', 'clone', repository, str(checkout))
                receipt = _receipt(app, repository, checkout)
                if destination.exists():
                    destination.rmdir()
                os.replace(checkout, destination)
        except FileNotFoundError as exc:
            raise ValueError('GitHub CLI (gh) bulunamadı; kaynak indirmek için GitHub CLI gereklidir') from exc
        except subprocess.CalledProcessError as exc:
            raise _friendly_git_error(exc) from exc
        _write_receipt(destination, receipt)
        return (f'Kaynak doğrulandı: {repository} · Dal: {receipt["branch"]} · '
                f'Commit: {receipt["commit_sha"]}')
    if not (destination / '.git').exists():
        raise ValueError('Klasör dolu fakat Git deposu değil; işlem yapılmadı')
    actual = run('git', 'remote', 'get-url', 'origin', cwd=destination)
    if _normalized_origin(actual) != repository.casefold():
        raise ValueError('Origin beklenen özel GitHub deposu değil; işlem yapılmadı')
    if run('git', 'status', '--porcelain', cwd=destination):
        raise ValueError('Yerel değişiklikler var; önce bunları koruyun veya commit edin')
    branch = run('git', 'symbolic-ref', '--quiet', '--short', 'HEAD', cwd=destination)
    if not branch:
        raise ValueError('Ayrık HEAD üzerinde otomatik eşitleme yapılamaz')
    upstream = run('git', 'rev-parse', '--abbrev-ref', '--symbolic-full-name', '@{upstream}', cwd=destination)
    if not upstream.startswith('origin/'):
        raise ValueError('Yalnızca origin takip dalları eşitlenebilir')
    try:
        run('git', 'fetch', '--prune', 'origin', cwd=destination)
        run('git', 'merge', '--ff-only', upstream, cwd=destination)
        receipt = _receipt(app, repository, destination)
        _write_receipt(destination, receipt)
    except FileNotFoundError as exc:
        raise ValueError('Git bulunamadı; kayıtlı kaynak deposu güncellenemedi') from exc
    except subprocess.CalledProcessError as exc:
        raise _friendly_git_error(exc) from exc
    return (f'Kaynak doğrulandı: {repository} · Dal: {receipt["branch"]} · '
            f'Commit: {receipt["commit_sha"]}')


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Özel GitHub kaynak eşitleme (yayın yapmaz)')
    parser.add_argument('--app', choices=sorted(repositories()), required=True)
    parser.add_argument('--destination', type=Path, required=True)
    args = parser.parse_args()
    try:
        print(sync(args.app, args.destination))
    except (ValueError, OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        parser.exit(1, f'GitHub eşitleme hatası: {exc}\n')
