"""Read-only Playlist Studio local build output review, not a release approval."""
from path_safety import resolve_existing
import argparse
import hashlib
import json
import re
from pathlib import Path


def inspect(output_dir, *, version='4.3.4'):
    root = resolve_existing(Path(output_dir))
    if not root.is_dir() or not re.fullmatch(r'\d+(?:\.\d+){1,3}', version):
        raise ValueError('Geçersiz çıktı klasörü veya sürüm')
    filename = f'PlaylistStudio-{version}-Setup-x64.exe'
    result = {'version': version, 'installer': filename, 'issues': [],
              'windows_installed_tested': False, 'update_tested': False,
              'authenticode_verified': False, 'release_approved': False}
    def regular(name):
        p = root / name
        return p.is_file() and not p.is_symlink() and p.resolve().parent == root
    if not regular(filename):
        result['issues'].append('Beklenen Setup EXE yok veya güvenli değil')
        return result
    installer = root / filename
    if installer.stat().st_size == 0:
        result['issues'].append('Setup EXE boş')
        return result
    digest = hashlib.file_digest(installer.open('rb'), 'sha256').hexdigest()
    result['sha256'] = digest
    sidecar = filename + '.sha256'
    if not regular(sidecar):
        result['issues'].append('SHA-256 yan dosyası yok')
    else:
        try:
            declared = (root / sidecar).read_text(encoding='utf-8').strip()
            if declared != f'{digest}  {filename}':
                result['issues'].append('SHA-256 beyanı paketle eşleşmiyor')
        except (UnicodeError, OSError):
            result['issues'].append('SHA-256 yan dosyası okunamadı')
    if not regular('build-provenance.json'):
        result['issues'].append('Derleme kanıtı yok')
    else:
        try:
            proof = json.loads((root / 'build-provenance.json').read_text(encoding='utf-8-sig'))
            if not isinstance(proof, dict) or proof.get('app') != 'PlaylistStudio' or proof.get('version') != version or proof.get('sha256') != digest:
                result['issues'].append('Derleme kanıtı paket ve sürümle eşleşmiyor')
            if not isinstance(proof.get('commit'), str) or not re.fullmatch(r'[0-9a-f]{40}', proof['commit']):
                result['issues'].append('Kaynak commit kanıtı eksik/doğrulanmamış')
            if proof.get('signed') is not False:
                result['issues'].append('Derleme kanıtı beklenmeyen imza durumu bildiriyor')
        except (ValueError, OSError, UnicodeError):
            result['issues'].append('Derleme kanıtı okunamadı')
    result['local_output_consistent'] = not result['issues']
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--output', required=True)
    p.add_argument('--version', default='4.3.4')
    args = p.parse_args()
    report = inspect(args.output, version=args.version)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report['local_output_consistent'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
