"""Read-only GitHub PR preflight for a selected, allowlisted project.

No merge, push, release or branch mutation is performed by this module.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import json
import subprocess

from github_sync import repositories


PASS = {'SUCCESS', 'NEUTRAL', 'SKIPPED'}


def assess_pr(data):
    """Return (ready, reasons) for PR identity/state, not voluntary CI.

    CI is inspected and displayed independently. Remote GitHub branch rules
    still enforce any required checks at merge time; PackPilot must not treat
    optional checks as an additional mandatory gate.
    """
    reasons = []
    if data.get('state') != 'OPEN':
        reasons.append('PR açık değil')
    if data.get('isDraft'):
        reasons.append('PR henüz taslak')
    if data.get('mergeable') != 'MERGEABLE':
        reasons.append('Birleştirilebilirlik doğrulanmadı')
    return not reasons, reasons


def check_source_secrets_before_pr(source_dir):
    """Fail closed before PR preview or publication if leaked secrets exist."""
    from packpilot_core.services.security_service import scan_secrets
    report = scan_secrets(source_dir, offline_mode=True)
    if report.blocked:
        details = '; '.join(f'{f.path}: {f.message}' for f in report.findings[:5])
        raise ValueError('PR önizleme/yayın gizli bilgi tespiti nedeniyle engellendi: ' + details)
    return report


def read_pr(app, number, *, run=subprocess.run):
    repo = repositories().get(app)
    if not repo:
        raise ValueError('Seçilen uygulamanın kayıtlı GitHub deposu yok')
    if not isinstance(number, int) or number <= 0:
        raise ValueError('PR numarası pozitif tam sayı olmalı')
    result = run(['gh', 'pr', 'view', str(number), '--repo', repo,
                  '--json', 'number,title,url,state,isDraft,mergeable,headRefName,headRefOid,baseRefName,statusCheckRollup,files'],
                 capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60,
                 creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if result.returncode:
        raise RuntimeError('GitHub PR sorgusu başarısız; bağlantıyı ve depo izinlerini kontrol edin.')
    data = json.loads(result.stdout)
    if data.get('number') != number:
        raise RuntimeError('Beklenen PR numarası ile dönen kayıt eşleşmiyor')
    ready, reasons = assess_pr(data)
    return repo, data, ready, reasons


def main():
    parser = argparse.ArgumentParser(description='GitHub PR salt okunur yayın ön kontrolü')
    parser.add_argument('--app', required=True)
    parser.add_argument('--pr', type=int, required=True)
    parser.add_argument('--expected-repo')
    args = parser.parse_args()
    print('[1/2] GitHub PR kaydı okunuyor', flush=True)
    try:
        repo, data, ready, reasons = read_pr(args.app, args.pr)
        if args.expected_repo and repo.casefold() != args.expected_repo.casefold():
            raise RuntimeError('Seçilen PR deposu değişti.')
    except (ValueError, RuntimeError, OSError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
        parser.exit(2, f'PR inceleme hatası: {exc}\n')
    print('[2/2] Değişen dosyalar ve CI sonucu alındı', flush=True)
    print(f'Depo: {repo}')
    print(f'PR #{args.pr}: {str(data.get("title", ""))!r}')
    print(f'Adres: {data.get("url", "")}')
    print(f'Dal: {data.get("headRefName")} → {data.get("baseRefName")}')
    print(f'Commit: {data.get("headRefOid")}')
    for entry in data.get('files') or ():
        print(f'Değişen dosya: {str(entry.get("path", ""))!r}')
    for check in data.get('statusCheckRollup') or ():
        name = check.get('name') or check.get('context')
        state = check.get('conclusion') or check.get('state') or check.get('status')
        print(f'CI: {str(name or "İsimsiz kontrol")!r} · {state or "bilinmiyor"}')
    if not ready:
        print('PR DURUMU BİRLEŞTİRMEYE UYGUN DEĞİL: ' + '; '.join(reasons))
        return 1
    print('PR durumu uygun. CI testleri isteğe bağlıdır; GitHub zorunlu dal koruma kuralları ayrıca uygulanır.')
    print('Bu komut birleştirme veya yayın YAPMADI.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
