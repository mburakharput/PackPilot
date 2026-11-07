"""Explicitly approved GitHub PR merge with fresh CI and head SHA checks."""
import argparse
import subprocess

from github_pr_gate import read_pr


def merge_approved_pr(app, number, expected_sha, *, run=subprocess.run, reader=read_pr):
    """Recheck the actual GitHub PR immediately before the irreversible merge."""
    if not expected_sha or len(expected_sha) != 40 or any(ch not in '0123456789abcdefABCDEF' for ch in expected_sha):
        raise ValueError('Beklenen commit SHA geçersiz')
    repo, data, ready, reasons = reader(app, number, run=run)
    current_sha = data.get('headRefOid')
    if current_sha != expected_sha:
        raise RuntimeError('PR commit değişti; yeni kontrol ve yeni onay gerekiyor')
    if not ready:
        raise RuntimeError('PR birleştirme engellendi: ' + '; '.join(reasons))
    if data.get('baseRefName') != 'main':
        raise RuntimeError('Hedef dal main değil; birleştirme engellendi')
    result = run(['gh', 'pr', 'merge', str(number), '--repo', repo, '--squash',
                  '--match-head-commit', expected_sha], capture_output=True,
                 text=True, encoding='utf-8', errors='replace', timeout=120)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or 'GitHub PR birleştirme başarısız')
    return repo, result.stdout.strip()


def main():
    parser = argparse.ArgumentParser(description='Onaylanmış PR güvenli birleştirme')
    parser.add_argument('--app', required=True)
    parser.add_argument('--pr', type=int, required=True)
    parser.add_argument('--expected-sha', required=True)
    args = parser.parse_args()
    try:
        repo, output = merge_approved_pr(args.app, args.pr, args.expected_sha)
    except (ValueError, RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
        parser.exit(2, f'BİRLEŞTİRME YAPILMADI: {exc}\n')
    print(f'BİRLEŞTİRME TAMAMLANDI: {repo} PR #{args.pr}')
    if output:
        print(output)
    print('Bu işlem otomatik yayın başlatmadı.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
