"""Read-only Playlist Studio build contract inspection; no build, network or publication."""
from path_safety import resolve_existing
import argparse
import json
import re
from pathlib import Path

EXPECTED_REPOSITORY = 'mburakharput/uygulama-guncellemeleri'
EXPECTED_APPID = 'PlaylistStudio.Desktop'


def inspect(source):
    root = resolve_existing(Path(source))
    if not root.is_dir():
        raise ValueError('Kaynak bir klasör olmalı')
    necessary = ['release-config.json', 'packaging/build_windows.py',
                 'packaging/setup.iss', 'app.py', 'assets/playlist-studio.ico']
    missing = []
    for name in necessary:
        file = root / name
        if file.is_symlink() or not file.is_file() or not file.resolve().is_relative_to(root):
            missing.append(name)
    result = {'app': 'playlist-studio', 'missing': missing, 'issues': [], 'warnings': [],
              'real_windows_tested': False, 'ready_for_release': False}
    if missing:
        result['issues'].append('Gerekli kaynak dosyaları eksik veya güvenli değil')
        return result
    try:
        config = json.loads((root / 'release-config.json').read_text(encoding='utf-8-sig'))
        iss = (root / 'packaging/setup.iss').read_text(encoding='utf-8-sig')
        script = (root / 'packaging/build_windows.py').read_text(encoding='utf-8-sig')
    except (ValueError, OSError, UnicodeError) as exc:
        result['issues'].append('Dosyalar okunamadı: ' + str(exc))
        return result
    version = config.get('version')
    result['version'] = version
    if not isinstance(version, str) or not re.fullmatch(r'\d+(?:\.\d+){1,3}', version):
        result['issues'].append('Geçersiz sürüm')
    if config.get('asset_prefix') != 'PlaylistStudio':
        result['issues'].append('Uygulama paket öneki beklenen değer değil')
    if config.get('repository') != EXPECTED_REPOSITORY:
        result['issues'].append('Yayın deposu beklenen ortak güncelleme deposu değil')
    if config.get('install_scope') != 'machine':
        result['issues'].append('Kurulum kapsamı machine değil')
    if not re.search(r'^AppId\s*=\s*' + re.escape(EXPECTED_APPID) + r'\s*$', iss, re.M | re.I):
        result['issues'].append('Mevcut AppId korunmuyor')
    for name, expected in [('AppVersion', '{#AppVersion}'), ('DefaultDirName', r'{autopf}\PlaylistStudio'), ('SetupIconFile', r'..\assets\playlist-studio.ico')]:
        if not re.search(r'^' + name + r'\s*=\s*' + re.escape(expected) + r'\s*$', iss, re.I | re.M):
            result['issues'].append(name + ': beklenen kurulum tanımı yok')
    if not re.search(r'run\(compiler,\s*[\'\"]/DAppVersion=[\'\"]\s*\+\s*version', script):
        result['issues'].append('Derleme betiği Inno Setup sürümünü yapılandırmadan aktarmıyor')
    if not re.search(r'^Source:\s*"\.\.\\dist\\PlaylistStudio\\\*"', iss, re.I | re.M):
        result['issues'].append('Inno Setup EXE klasörü kuralı farklı')
    if 'signed\':False' in script or "'signed':False" in script:
        result['warnings'].append('Derleme çıktısı yayıncı imzası doğrulanmış olarak işaretlenmiyor')
    if not ('Turkish.isl' in iss and 'Default.isl' in iss and 'ShowLanguageDialog=yes' in iss):
        result['warnings'].append('Türkçe/İngilizce dil standardı ana dalda eksik')
    if 'Tasks: desktopicon' not in iss:
        result['warnings'].append('Masaüstü kısayolu isteğe bağlı görevi ana dalda eksik')
    result['ready_for_local_build_trial'] = not result['issues']
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--source', required=True)
    args = p.parse_args()
    report = inspect(args.source)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not report['issues'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
