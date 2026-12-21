"""Read-only checks for GitHub self-hosted runners; NEVER registers/dispatches jobs."""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import json
import re
import subprocess

from github_sync import REPOSITORIES


def parse_runners(payload, required_labels=('self-hosted', 'Windows', 'X64')):
    if not isinstance(payload, dict) or not isinstance(payload.get('runners'), list):
        raise ValueError('GitHub runner yanıtı geçersiz')
    wanted = {label.lower() for label in required_labels}
    rows = []
    for item in payload['runners']:
        if not isinstance(item, dict):
            continue
        labels = {str(label.get('name', '')).lower() for label in item.get('labels', []) if isinstance(label, dict)}
        if not wanted.issubset(labels):
            continue
        rows.append({'name': str(item.get('name', '')), 'online': item.get('status') == 'online',
                     'busy': item.get('busy') is True})
    return rows


def runner_status(app, call=None):
    if app not in REPOSITORIES:
        raise ValueError('Bilinmeyen uygulama')
    repo = REPOSITORIES[app]
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo):
        raise ValueError('Geçersiz depo')
    call = call or subprocess.run
    response = call(['gh', 'api', '--method', 'GET', f'repos/{repo}/actions/runners', '--paginate'],
                    capture_output=True, text=True, timeout=40, check=False)
    if response.returncode:
        raise RuntimeError('Runner bilgisi okunamadı: GitHub yetkilerini ve gh girişini kontrol edin')
    # --paginate can produce multiple JSON pages, so parse each document if needed.
    decoder = json.JSONDecoder()
    raw = response.stdout.strip()
    all_rows = []
    while raw:
        data, end = decoder.raw_decode(raw)
        all_rows.extend(parse_runners(data))
        raw = raw[end:].lstrip()
    if not all_rows:
        return 'Uygun Windows x64 self-hosted runner bulunamadı (veya erişim izni yok).'
    return '\n'.join(f"{r['name']}: {'ÇEVRİMİÇİ' if r['online'] else 'ÇEVRİMDIŞI'} / {'MEŞGUL' if r['busy'] else 'BOŞTA'}"
                     for r in all_rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--app', choices=sorted(REPOSITORIES), required=True)
    args = parser.parse_args()
    try:
        print(runner_status(args.app))
        return 0
    except (RuntimeError, ValueError, OSError) as exc:
        print(f'RUNNER KONTROL HATASI: {exc}')
        return 1

if __name__ == '__main__':
    raise SystemExit(main())
