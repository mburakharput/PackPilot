"""Offline verification of a Windows GitHub Actions runner download.

No extraction, execution, registration, or workflow dispatch happens here.
Use the SHA-256 shown in the authenticated GitHub runner setup page.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import hashlib
import json
import re
import stat
import zipfile
from pathlib import Path, PurePosixPath


class RunnerBundleError(ValueError):
    pass


def verify_runner_bundle(bundle, expected_sha256):
    archive = Path(bundle)
    if not re.fullmatch(r'[0-9a-fA-F]{64}', expected_sha256 or ''):
        raise RunnerBundleError('GitHub üzerinden alınmış geçerli SHA-256 değeri gerekli')
    if not archive.is_file() or archive.is_symlink():
        raise RunnerBundleError('Runner arşivi bulunamadı veya sembolik bağlantı')
    if not archive.name.lower().endswith('.zip'):
        raise RunnerBundleError('Windows runner paketi ZIP olmalı')
    digest = hashlib.sha256()
    with archive.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    actual = digest.hexdigest()
    if actual != expected_sha256.lower():
        raise RunnerBundleError('Runner arşivi SHA-256 uyuşmazlığı')
    found = set()
    with zipfile.ZipFile(archive) as z:
        if len(z.infolist()) > 20000:
            raise RunnerBundleError('Arşivde aşırı sayıda dosya var')
        total_uncompressed = 0
        for item in z.infolist():
            name = item.filename
            path = PurePosixPath(name)
            if (not name or '\\' in name or name.startswith('/') or
                re.match(r'^[A-Za-z]:', name) or '..' in path.parts):
                raise RunnerBundleError('Arşivde güvensiz dosya yolu')
            if stat.S_IFMT(item.external_attr >> 16) == stat.S_IFLNK:
                raise RunnerBundleError('Arşivde sembolik bağlantı var')
            if name.casefold() in found:
                raise RunnerBundleError('Arşivde yinelenen dosya')
            found.add(name.casefold())
            total_uncompressed += item.file_size
            if total_uncompressed > 3 * 1024 ** 3:
                raise RunnerBundleError('Arşiv açılmış boyut sınırını aşıyor')
        for required in ('config.cmd', 'run.cmd'):
            if required not in found:
                raise RunnerBundleError('Eksik runner bileşeni: ' + required)
    return {'verified': True, 'sha256': actual, 'archive': str(archive),
            'entry_count': len(found), 'executed': False, 'registered': False}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--zip', required=True)
    parser.add_argument('--sha256', required=True)
    args = parser.parse_args(argv)
    try:
        result = verify_runner_bundle(args.zip, args.sha256)
    except (RunnerBundleError, OSError, zipfile.BadZipFile) as exc:
        print(json.dumps({'verified': False, 'error': str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
