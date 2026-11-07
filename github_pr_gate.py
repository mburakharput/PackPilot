"""Read-only GitHub PR preflight for a selected, allowlisted project.

No merge, push, release or branch mutation is performed by this module.
"""
import argparse
import json
import subprocess

from github_sync import repositories


PASS = {'SUCCESS', 'NEUTRAL', 'SKIPPED'}


def assess_pr(data):
    """Return (ready, reasons) with conservative CI and draft gates."""
    reasons = []
    if data.get('state') != 'OPEN':
        reasons.append('PR açık değil')
    if data.get('isDraft'):
        reasons.append('PR henüz taslak')
    if data.get('mergeable') != 'MERGEABLE':
        reasons.append('Birleştirilebilirlik doğrulanmadı')
    checks = data.get('statusCheckRollup') or []
    if not checks:
        reasons.append('Başarılı CI kontrolü bulunamadı')
    for check in checks:
        name = check.get('name') or check.get('context') or 'İsimsiz kontrol'
        state = check.get('conclusion') or check.get('state') or check.get('status')
        if state not in PASS:
            reasons.append(f'{name}: {state or "bilinmiyor"}')
    return not reasons, reasons


def read_pr(app, number, *, run=subprocess.run):
    repo = repositories().get(app)
    if not repo:
        raise ValueError('Seçilen uygulamanın kayıtlı GitHub deposu yok')
    if not isinstance(number, int) or number <= 0:
        raise ValueError('PR numarası pozitif tam sayı olmalı')
    result = run(['gh', 'pr', 'view', str(number), '--repo', repo,
                  '--json', 'number,title,url,state,isDraft,mergeable,headRefName,headRefOid,baseRefName,statusCheckRollup'],
                 capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or 'GitHub PR sorgusu başarısız')
    data = json.loads(result.stdout)
    if data.get('number') != number:
        raise RuntimeError('Beklenen PR numarası ile dönen kayıt eşleşmiyor')
    ready, reasons = assess_pr(data)
    return repo, data, ready, reasons


def main():
    parser = argparse.ArgumentParser(description='GitHub PR salt okunur yayın ön kontrolü')
    parser.add_argument('--app', required=True)
    parser.add_argument('--pr', type=int, required=True)
    args = parser.parse_args()
    try:
        repo, data, ready, reasons = read_pr(args.app, args.pr)
    except (ValueError, RuntimeError, OSError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
        parser.exit(2, f'PR inceleme hatası: {exc}\n')
    print(f'Depo: {repo}')
    print(f'PR #{args.pr}: {data.get("title", "")}')
    print(f'Adres: {data.get("url", "")}')
    print(f'Dal: {data.get("headRefName")} → {data.get("baseRefName")}')
    print(f'Commit: {data.get("headRefOid")}')
    if not ready:
        print('BİRLEŞTİRME/YAYIN BLOKE: ' + '; '.join(reasons))
        return 1
    print('PR ön kontrolü başarılı. Bu komut birleştirme veya yayın YAPMADI.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
