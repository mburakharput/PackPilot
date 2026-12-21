"""Offline inspection of a downloaded GitHub Actions artifact ZIP.

This does not authenticate GitHub itself, dispatch a workflow or sign a release.
The expected SHA-256 must come from an independently trusted source.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import hashlib
import json
import re
import stat
import zipfile
from pathlib import Path, PurePosixPath

from github_sync import REPOSITORIES

SHA40 = re.compile(r'^[0-9a-fA-F]{40}$')
SHA256 = re.compile(r'^[0-9a-fA-F]{64}$')
MAX_FILES = 3000
MAX_UNCOMPRESSED = 2 * 1024**3
MAX_SINGLE_FILE = 1024**3


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def inspect_artifact(app, archive, *, commit, expected_sha256, run_id):
    """Validate archive bytes, member paths and optional provenance; never extract.

    Returns a *candidate* report, not a publishable/cryptographically signed result.
    """
    if app not in REPOSITORIES:
        raise ValueError('Bilinmeyen uygulama')
    if not isinstance(commit, str) or not SHA40.fullmatch(commit):
        raise ValueError('Geçersiz commit')
    if not isinstance(expected_sha256, str) or not SHA256.fullmatch(expected_sha256):
        raise ValueError('Bağımsız olarak sağlanan SHA-256 gerekli')
    if type(run_id) is not int or run_id <= 0:
        raise ValueError('Geçersiz derleme kimliği')
    archive = Path(archive)
    if not archive.is_file() or archive.is_symlink():
        raise ValueError('Artifact dosyası bulunamadı veya bağlantı')
    digest = sha256_file(archive)
    if digest != expected_sha256.lower():
        raise ValueError('Artifact SHA-256 uyuşmazlığı')
    names = set()
    total = 0
    try:
        with zipfile.ZipFile(archive) as z:
            infos = z.infolist()
            if not infos or len(infos) > MAX_FILES:
                raise ValueError('Artifact dosya sayısı geçersiz')
            for member in infos:
                raw = member.filename
                item = PurePosixPath(raw)
                if ('\\' in raw or '\x00' in raw or raw.startswith('/') or
                    ':' in raw or any(segment in ('', '.', '..') for segment in raw.rstrip('/').split('/'))):
                    raise ValueError('Güvensiz ZIP yolu')
                if not raw.rstrip('/') or str(item).lower() in names:
                    raise ValueError('Çakışan ZIP girdisi')
                names.add(str(item).lower())
                mode = member.external_attr >> 16
                if stat.S_IFMT(mode) == stat.S_IFLNK:
                    raise ValueError('ZIP içinde bağlantı kabul edilmez')
                if member.file_size > MAX_SINGLE_FILE:
                    raise ValueError('Artifact dosyası fazla büyük')
                total += member.file_size
                if total > MAX_UNCOMPRESSED:
                    raise ValueError('Artifact toplam boyutu fazla büyük')
            provenance = None
            if 'build-provenance.json' in z.namelist():
                info = z.getinfo('build-provenance.json')
                if info.file_size > 65536:
                    raise ValueError('Provenance boyut sınırını aşıyor')
                provenance = json.loads(z.read(info))
                if not isinstance(provenance, dict):
                    raise ValueError('Derleme kaynak raporu geçersiz')
                declared_commit = provenance.get('commit', '')
                if not isinstance(declared_commit, str):
                    raise ValueError('Derleme kaynak commit alanı geçersiz')
                if provenance.get('app') not in (app, REPOSITORIES[app].split('/')[-1]):
                    raise ValueError('Derleme uygulama bilgisi uyuşmuyor')
    except (zipfile.BadZipFile, json.JSONDecodeError, UnicodeError, EOFError):
        raise ValueError('Artifact ZIP veya rapor geçersiz') from None
    return {
        'application': app, 'repository': REPOSITORIES[app], 'commit': commit.lower(),
        'run_id': run_id, 'artifact_sha256': digest, 'entries': len(infos),
        'uncompressed_bytes': total, 'provenance_present': provenance is not None,
        'provenance_commit': provenance.get('commit') if provenance else None,
        'provenance_commit_matches_run': bool(provenance and provenance.get('commit', '').lower() == commit.lower()),
        'sha256_matches_supplied_value': True,
        'trusted_source_verified': False, 'signature_verified': False,
        'release_eligible': False, 'published': False,
    }


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description="GitHub artifact ZIP güvenlik ön kontrolü")
    parser.add_argument("--app", required=True, choices=sorted(REPOSITORIES))
    parser.add_argument("--archive", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--run-id", required=True, type=int)
    args = parser.parse_args(argv)
    try:
        result = inspect_artifact(args.app, args.archive, commit=args.commit,
                                  expected_sha256=args.sha256, run_id=args.run_id)
    except (ValueError, OSError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
