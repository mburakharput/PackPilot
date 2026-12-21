"""Attach inspected third-party build evidence to a managed job for review only.

Never creates a managed build/test/sign step or authorizes release.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import hashlib
import json
import re
from pathlib import Path
from common_job_workspace import validate, state

HEX = re.compile(r'[0-9a-f]{64}\Z')


def _read_json(path):
    value = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(value, dict):
        raise ValueError('Kanıt JSON nesnesi olmalı')
    return value


def _safe_file(path, base):
    path = Path(path).absolute()
    base = Path(base).absolute()
    if not path.is_relative_to(base) or path.is_symlink() or not path.is_file():
        raise ValueError('Güvensiz veya eksik kanıt dosyası')
    return path


def _sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def link_review(job, directory):
    job, owner = validate(job)
    directory = Path(directory).absolute()
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError('Kanıt inceleme klasörü geçersiz')
    for parent in directory.parents:
        if parent.is_symlink():
            raise ValueError('Kanıt kaynağı bağlantı içeriyor')
    review_file = _safe_file(directory / 'setup-review.json', directory)
    index_file = _safe_file(directory / 'evidence-index.json', directory)
    review, index = _read_json(review_file), _read_json(index_file)
    if review.get('app') != owner['app'] or review.get('version') != owner['version']:
        raise ValueError('Kanıt farklı uygulama veya sürüme ait')
    if index.get('app') != owner['app'] or index.get('version') != owner['version']:
        raise ValueError('Kanıt envanteri farklı uygulama veya sürüme ait')
    if review.get('setup_integrity_verified') is not True or index.get('package_integrity_verified') is not True or index.get('source_verified') is not True:
        raise ValueError('Kaynak ve paket bütünlüğü doğrulanmamış')
    for attr, other in (('archive_sha256', 'artifact_sha256'), ('installer_sha256', 'package_sha256'), ('run_id', 'run_id'), ('source_commit', 'source_commit')):
        if review.get(attr) != index.get(other):
            raise ValueError('İnceleme ve kanıt envanteri uyuşmuyor: ' + attr)
    name = review.get('installer')
    if not isinstance(name, str) or Path(name).name != name or name in ('.', '..'):
        raise ValueError('Paket adı geçersiz')
    package = _safe_file(directory / name, directory)
    if not isinstance(review.get('installer_sha256'), str) or not HEX.fullmatch(review['installer_sha256']) or _sha256(package) != review['installer_sha256']:
        raise ValueError('Paket SHA-256 doğrulanamadı')
    if review.get('independent_build_attestation_verified') is True or index.get('managed_job_evidence_created') is True:
        raise ValueError('İnceleme kanıtı yetkisiz başarı beyanı içeriyor')
    # The linked record is deliberately outside state.steps: a review receipt is
    # never a source/test/build/sign receipt, even if it passes SHA checks.
    if 'build' in state(job)['steps']:
        raise ValueError('Yönetilen derleme içeren işte harici kanıt bağlanamaz')
    evidence_dir = job / 'review-evidence'
    if evidence_dir.exists() or evidence_dir.is_symlink():
        raise ValueError('Bu işte kanıt bağlantısı mevcut; otomatik üzerine yazılmadı')
    from recovery_storage import write
    evidence_dir.mkdir()
    report = {
        'schema': 1, 'app': owner['app'], 'version': owner['version'],
        'review_directory': str(directory), 'package_file': str(package),
        'package_sha256': review['installer_sha256'],
        'archive_sha256': review['archive_sha256'],
        'run_id': review['run_id'], 'source_commit': review['source_commit'],
        'review_sha256': _sha256(review_file), 'inventory_sha256': _sha256(index_file),
        'managed_job_build_verified': False, 'independent_test_verified': False,
        'signature_verified': False, 'release_eligible': False,
        'missing': ['managed_build', 'independent_test', 'signature', 'release_preflight'],
    }
    write(evidence_dir / 'review-link.json', report, exclusive=True)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--job', required=True)
    parser.add_argument('--review-directory', required=True)
    args = parser.parse_args(argv)
    try:
        print(json.dumps(link_review(args.job, args.review_directory), ensure_ascii=False, indent=2))
        return 0
    except (ValueError, OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(json.dumps({'error': str(exc)}, ensure_ascii=False))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
