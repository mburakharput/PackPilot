"""Explicitly approved GitHub PR merge with fresh state and head SHA checks.

Voluntary CI is not a PackPilot prerequisite; GitHub enforces its own required checks.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import subprocess

from github_pr_gate import read_pr


def merge_approved_pr(app, number, expected_sha, *, expected_repo=None,
                      run=subprocess.run, reader=read_pr):
    """Recheck the actual GitHub PR immediately before the irreversible merge."""
    if not expected_sha or len(expected_sha) != 40 or any(ch not in '0123456789abcdefABCDEF' for ch in expected_sha):
        raise ValueError('Beklenen commit SHA geçersiz')
    print('[1/4] PR, depo ve commit kontrol ediliyor', flush=True)
    repo, data, ready, reasons = reader(app, number, run=run)
    if expected_repo is not None and repo.casefold() != expected_repo.casefold():
        raise RuntimeError('Onaylanan PR deposu değişti; yeniden inceleyip onaylayın.')
    current_sha = data.get('headRefOid')
    if current_sha != expected_sha:
        raise RuntimeError('PR commit değişti; yeni kontrol ve yeni onay gerekiyor')
    if not ready:
        raise RuntimeError('PR birleştirme engellendi: ' + '; '.join(reasons))
    if data.get('baseRefName') != 'main':
        raise RuntimeError('Hedef dal main değil; birleştirme engellendi')
    print('[2/4] Hedef dal ve PR güvenlik koşulları doğrulandı; GitHub dal koruması korunur', flush=True)
    print('[3/4] Açık onaylı birleştirme isteği GitHub’a gönderiliyor', flush=True)
    result = run(['gh', 'pr', 'merge', str(number), '--repo', repo, '--squash',
                  '--match-head-commit', expected_sha], capture_output=True,
                 text=True, encoding='utf-8', errors='replace', timeout=120,
                 creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or 'GitHub PR birleştirme başarısız')
    print('[4/4] GitHub birleştirme komutu başarıyla tamamlandı', flush=True)
    return repo, result.stdout.strip()


def main():
    parser = argparse.ArgumentParser(description='Onaylanmış PR güvenli birleştirme')
    parser.add_argument('--app', required=True)
    parser.add_argument('--pr', type=int, required=True)
    parser.add_argument('--expected-sha', required=True)
    parser.add_argument('--expected-repo', required=True)
    args = parser.parse_args()
    try:
        repo, output = merge_approved_pr(args.app, args.pr, args.expected_sha, expected_repo=args.expected_repo)
    except (ValueError, RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
        parser.exit(2, f'BİRLEŞTİRME YAPILMADI: {exc}\n')
    print(f'BİRLEŞTİRME TAMAMLANDI: {repo} PR #{args.pr}')
    if output:
        print(output)
    print('Bu işlem otomatik yayın başlatmadı.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
