"""Switch an *ephemeral* Playlist Studio checkout to the reviewed PR branch.

Invoked only by workflow --fresh-workspace --playlist-review. No publishing.
"""
import subprocess
from pathlib import Path

REPOSITORY = 'mburakharput/Playlist-Studio'
BRANCH = 'feature/setup-language-shortcut-20261101'


def checkout(source, *, runner=None):
    source = Path(source).resolve()
    if not (source / '.git').exists():
        raise ValueError('İnceleme yalnızca geçici Git klonunda yapılabilir')
    runner = runner or subprocess.run

    def git(*args):
        result = runner(['git', *args], cwd=str(source), check=True,
                        capture_output=True, text=True, timeout=120)
        return result.stdout.strip()

    remote = git('remote', 'get-url', 'origin')
    valid = {f'https://github.com/{REPOSITORY}', f'https://github.com/{REPOSITORY}.git',
             f'git@github.com:{REPOSITORY}', f'git@github.com:{REPOSITORY}.git'}
    if remote not in valid:
        raise ValueError('İnceleme dalı beklenen GitHub deposundan gelmiyor')
    if git('status', '--porcelain'):
        raise ValueError('İnceleme öncesi Git çalışma alanı temiz olmalı')
    ref = 'refs/heads/' + BRANCH
    git('fetch', '--no-tags', 'origin', '+' + ref + ':refs/remotes/origin/' + BRANCH)
    sha = git('rev-parse', '--verify', 'refs/remotes/origin/' + BRANCH + '^{commit}')
    git('checkout', '--detach', sha)
    if git('rev-parse', 'HEAD') != sha:
        raise ValueError('İnceleme dalı HEAD doğrulaması başarısız')
    return sha


def main():
    import argparse
    p = argparse.ArgumentParser(description='Geçici Playlist Studio geliştirme dalını test için al')
    p.add_argument('--source', required=True)
    a = p.parse_args()
    try:
        print('Playlist Studio test dalı SHA:', checkout(a.source))
    except (ValueError, OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        p.exit(1, 'İnceleme dalı alınamadı: ' + str(exc) + '\n')


if __name__ == '__main__':
    main()
