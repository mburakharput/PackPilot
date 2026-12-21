"""Playlist Studio Windows candidate build with a temporary shared installer overlay.

Requires a reviewed Playlist Studio checkout with PM_INNO_SETUP_SCRIPT support.
Does not sign, install, publish, or modify the permanent Inno recipe.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path

from setup_standard_overlay import apply_standard


def run(source, *, runner=None, windows=None, emit=print, app="playlist-studio", publisher=None):
    if app not in ('playlist-studio', 'kanalizasyon', 'mizansen', 'mediasist', 'rundows', 'ogretmen-asistani'):
        raise ValueError('Yalnızca incelenmiş derleme tarifleri desteklenir')
    source = Path(source).resolve()
    if windows is None:
        windows = sys.platform == 'win32'
    if not windows:
        raise RuntimeError('Ortak Windows Setup derlemesi Windows gerektirir')
    rundows = app == 'rundows'
    teacher = app == 'ogretmen-asistani'
    original = source / ('installer/rundows.iss' if rundows else ('desktop/setup.iss' if teacher else 'packaging/setup.iss'))
    builder = source / ('Windows_Kurulum_Olustur.ps1' if rundows else ('desktop/build-windows.ps1' if teacher else 'packaging/build_windows.py'))
    config = source / 'release-config.json'
    if not all(p.is_file() and p.resolve().is_relative_to(source) for p in (original, builder, config)):
        raise ValueError('Playlist Studio kaynak/derleme tarifi eksik veya güvenli değil')
    script = builder.read_text(encoding='utf-8-sig')
    supports_overlay = ('PM_INNO_SETUP_SCRIPT' in script if (rundows or teacher) else
                        bool(re.search(r"os\.environ\.get\(['\"]PM_INNO_SETUP_SCRIPT['\"]", script)))
    if rundows and not supports_overlay:
        runner = runner or subprocess.run
        command = ['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass',
                   '-File', str(builder)]
        outcome = runner(command, cwd=str(source), check=False)
        if outcome.returncode != 0:
            raise RuntimeError('RunDows mevcut Windows derlemesi başarısız: '
                               + str(outcome.returncode))
        emit('RunDows kaynak betiği ortak Setup overlay desteği taşımıyor; mevcut '
             'installer/rundows.iss tarifi değişmeden kullanıldı.')
        emit('RunDows: aday Setup derlendi. Kurulum/yükseltme, Authenticode ve yayın ayrıca doğrulanmalı.')
        return {'app': app, 'builder': str(builder), 'installer_recipe': str(original),
                'overlay_used': False, 'source_unchanged': True,
                'candidate_only': True, 'published': False}
    if not supports_overlay:
        raise RuntimeError('Derleme betiği PM_INNO_SETUP_SCRIPT desteği taşımıyor; kaynak tarif değiştirilmedi')
    overlay = original.parent / ('pm-standard-' + uuid.uuid4().hex + '.iss')
    runner = runner or subprocess.run
    try:
        result = apply_standard(original, overlay, publisher=publisher)
        env = dict(os.environ)
        env['PM_INNO_SETUP_SCRIPT'] = str(overlay.relative_to(source))
        emit('Ortak Setup çalışma kopyası oluşturuldu; AppId: ' + result['app_id'])
        command = (['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(builder)] if (rundows or teacher) else [sys.executable, str(builder)])
        outcome = runner(command, cwd=str(source), env=env, check=False)
        if outcome.returncode != 0:
            raise RuntimeError('Playlist Studio Windows derlemesi başarısız: ' + str(outcome.returncode))
        emit(app + ': aday Setup derlendi. Kurulum/yükseltme, Authenticode ve yayın ayrıca doğrulanmalı.')
    finally:
        overlay.unlink(missing_ok=True)


def main(argv=None):
    """Standalone CLI for the reviewed Windows Setup overlay builder."""
    import argparse
    parser = argparse.ArgumentParser(description='Ortak standartlı Windows Setup adayı derle (yayınlamaz)')
    parser.add_argument('--app', required=True)
    parser.add_argument('--source', required=True)
    parser.add_argument('--publisher', help='Depoya özel önceden onaylanmış yayıncı adı')
    args = parser.parse_args(argv)
    try:
        run(args.source, app=args.app, publisher=args.publisher)
    except (ValueError, RuntimeError, OSError) as exc:
        parser.exit(1, 'Ortak Setup derlemesi durduruldu: ' + str(exc) + '\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
