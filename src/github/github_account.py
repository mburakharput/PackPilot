"""GitHub CLI authentication integration. Never stores credentials."""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import shutil
import subprocess
import sys


class GitHubAccountError(ValueError):
    pass


def connection_status(*, locate=shutil.which, execute=subprocess.run):
    gh = locate('gh')
    if not gh:
        return {'connected': False, 'account': None, 'message': 'GitHub CLI (gh) kurulu değil.'}
    try:
        # CREATE_NO_WINDOW suppresses gh.exe/gh.cmd console flashes in a
        # Windows GUI executable. STARTUPINFO is unnecessary for this flag.
        windows_flags = (getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000)
                         if sys.platform == 'win32' else 0)
        result = execute([gh, 'api', 'user', '--jq', '.login'], capture_output=True,
                         text=True, timeout=20, check=False, creationflags=windows_flags)
    except (OSError, subprocess.SubprocessError):
        return {'connected': False, 'account': None, 'message': 'GitHub bağlantısı kontrol edilemedi.'}
    if result.returncode != 0:
        return {'connected': False, 'account': None, 'message': 'GitHub hesabı bağlı değil veya oturum geçersiz.'}
    account = result.stdout.strip()
    if not account or len(account) > 39 or not all(c.isalnum() or c == '-' for c in account):
        return {'connected': False, 'account': None, 'message': 'GitHub kullanıcı adı doğrulanamadı.'}
    return {'connected': True, 'account': account, 'message': 'GitHub bağlantısı etkin.'}


def start_browser_login(*, locate=shutil.which, popen=subprocess.Popen, platform=None):
    """Start gh's official browser/device auth in a *separate interactive terminal*.

    `gh auth login --web` may require Enter to open a browser; it must not
    be launched inside the GUI's non-interactive streaming worker.
    """
    gh = locate('gh')
    if not gh:
        raise GitHubAccountError('GitHub CLI (gh) kurulu değil. Önce Gerekli Araçlar bölümünden kurun.')
    platform = sys.platform if platform is None else platform
    if platform != 'win32':
        raise GitHubAccountError('Bu giriş akışı Windows için hazırlanmıştır.')
    try:
        return popen([gh, 'auth', 'login', '--hostname', 'github.com', '--git-protocol',
                      'https', '--web'], creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0x00000010))
    except OSError as exc:
        raise GitHubAccountError('GitHub giriş penceresi açılamadı.') from exc


if __name__ == '__main__':
    status = connection_status()
    print(status['message'] + ((' Kullanıcı: ' + status['account']) if status['connected'] else ''))
    raise SystemExit(0 if status['connected'] else 1)
