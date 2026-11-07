"""Windows test kanıtı için hiçbir testi başarılı varsaymayan şablon."""
import argparse
import json
import re
from pathlib import Path
from playlist_windows_evidence_gate import TESTS


def template(version='4.3.4'):
    if not re.fullmatch(r'\d+(?:\.\d+){1,3}', version):
        raise ValueError('Sürüm numarası geçersiz')
    return {'schema': 1, 'app': 'PlaylistStudio', 'version': version,
            'installer_sha256': '', 'source_commit': '',
            'authenticode_status': 'NotChecked',
            'tests': {name: {'status': 'not_run', 'notes': 'Henüz yürütülmedi'} for name in TESTS}}


def main(argv=None):
    parser = argparse.ArgumentParser(description='Playlist Studio Windows test kanıtı şablonu oluştur')
    parser.add_argument('--output', required=True)
    parser.add_argument('--version', default='4.3.4')
    args = parser.parse_args(argv)
    target = Path(args.output)
    if target.is_symlink() or target.exists():
        parser.error('Çıktı zaten var veya sembolik bağlantı; üzerine yazılmadı')
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('x', encoding='utf-8') as stream:
        json.dump(template(args.version), stream, indent=2, ensure_ascii=False)
        stream.write('\n')
    print(target)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
