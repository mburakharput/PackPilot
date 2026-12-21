"""Read-only verification of locally built browser extension ZIP files."""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import json
import re
import stat
import zipfile
from pathlib import Path


class ExtensionReviewError(ValueError):
    pass


def verify_extension_zip(archive):
    path = Path(archive)
    if not path.is_file() or path.is_symlink() or path.suffix.lower() != '.zip':
        raise ExtensionReviewError('Geçerli bir ZIP dosyası bulunamadı.')
    try:
        with zipfile.ZipFile(path) as z:
            entries = z.infolist()
            if not entries or len(entries) > 5000:
                raise ExtensionReviewError('ZIP dosya sayısı geçersiz.')
            normalized = set()
            total = 0
            for item in entries:
                name = item.filename
                if (name.startswith('/') or '\\' in name or '\x00' in name or
                    any(part in ('', '.', '..') for part in name.rstrip('/').split('/')) or
                    re.match(r'^[a-zA-Z]:', name)):
                    raise ExtensionReviewError('ZIP içinde güvensiz dosya yolu.')
                if stat.S_IFMT(item.external_attr >> 16) == stat.S_IFLNK:
                    raise ExtensionReviewError('ZIP içinde sembolik bağlantı.')
                key = name.rstrip('/').casefold()
                if key in normalized:
                    raise ExtensionReviewError('ZIP içinde yinelenen dosya.')
                normalized.add(key)
                total += item.file_size
                if total > 512 * 1024 * 1024:
                    raise ExtensionReviewError('ZIP açılmış boyutu fazla.')
            if 'manifest.json' not in z.namelist():
                raise ExtensionReviewError('ZIP kök dizininde manifest.json yok.')
            info = z.getinfo('manifest.json')
            if info.file_size > 1024 * 1024:
                raise ExtensionReviewError('Manifest boyutu fazla.')
            manifest = json.loads(z.read(info).decode('utf-8'))
            if not isinstance(manifest, dict) or manifest.get('manifest_version') != 3:
                raise ExtensionReviewError('Manifest V3 gerekli.')
            version = manifest.get('version')
            if not isinstance(version, str) or not re.fullmatch(r'\d+(\.\d+){0,3}', version):
                raise ExtensionReviewError('Eklenti sürümü geçersiz.')
            if not isinstance(manifest.get('name'), str) or not manifest['name'].strip():
                raise ExtensionReviewError('Eklenti adı eksik.')
            bad = z.testzip()
            if bad:
                raise ExtensionReviewError('ZIP bozuk dosya içeriyor: ' + bad)
            return {'file': str(path), 'version': version, 'name': manifest['name'], 'file_count': len(entries), 'valid': True, 'published': False}
    except (zipfile.BadZipFile, json.JSONDecodeError, UnicodeError) as exc:
        raise ExtensionReviewError('ZIP veya manifest okunamadı.') from exc


def latest_extension_zip(folder):
    root = Path(folder)
    files = [p for p in root.glob('*.zip') if p.is_file() and not p.is_symlink()] if root.is_dir() else []
    if not files:
        raise ExtensionReviewError('Çıktı klasöründe ZIP bulunamadı.')
    return max(files, key=lambda p: (p.stat().st_mtime_ns, p.name))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--folder', required=True)
    args = parser.parse_args()
    try:
        target = latest_extension_zip(args.folder)
        print(json.dumps(verify_extension_zip(target), ensure_ascii=False, indent=2))
        return 0
    except ExtensionReviewError as exc:
        print('HATA:', str(exc))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
