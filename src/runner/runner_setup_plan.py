"""Offline, non-mutating self-hosted runner installation plan.

No registration tokens, downloads, shell execution, or workflow dispatches.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import json
import platform
import re
from pathlib import Path

from github_sync import REPOSITORIES

RUNNER_LABELS = ('self-hosted', 'Windows', 'X64', 'paketleme-merkezi')


def make_plan(app, *, os_name=None, architecture=None):
    if app not in REPOSITORIES:
        raise ValueError('Bilinmeyen uygulama')
    repo = REPOSITORIES[app]
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo):
        raise ValueError('Geçersiz depo')
    os_name = os_name if os_name is not None else platform.system()
    architecture = architecture if architecture is not None else platform.machine()
    return {
        'app': app,
        'repository': repo,
        'supported_host': os_name.lower() == 'windows' and architecture.lower() in ('amd64', 'x86_64'),
        'registration_url': 'https://github.com/' + repo + '/settings/actions/runners/new',
        'labels': list(RUNNER_LABELS),
        'steps': [
            'Ayrı ve kısıtlı bir Windows hesabında runner çalıştırın.',
            'GitHub depo ayarlarında Actions > Runners > New self-hosted runner bölümünü açın.',
            'GitHub tarafından sağlanan güncel runner paketini ve SHA-256 değerini doğrulayın.',
            'Kayıt belirtecini yalnızca güvenli yerel kurulum penceresine girin; günlükte veya kaynak kodda saklamayın.',
            'Runner için yalnızca açıkça izin verilmiş iş akışlarını etkinleştirin; PR ve güvenilmeyen dallarda kullanmayın.',
            'Özel imza anahtarlarına erişimi derleme dışındaki işlerden yalıtın.',
            'Her iş sonunda geçici kaynakları temizleyin; bilgisayar kapalıysa iş sırada bekleyebilir.',
        ],
        'automatic_registration': False,
        'workflow_dispatch': False,
        'release_publish': False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--app', choices=sorted(REPOSITORIES), required=True)
    args = parser.parse_args(argv)
    print(json.dumps(make_plan(args.app), ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
