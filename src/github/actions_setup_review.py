"""Safely stage a previously GitHub-verified Actions Setup for manual review.

This is NOT an independently attested build, managed job, signature, or release approval.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
from project_registry import registry_path
import argparse
import hashlib
import json
import re
import tempfile
import zipfile
from pathlib import Path

from runner_artifact_verify import inspect_artifact, sha256_file
from unittest.mock import patch
from github_sync import repositories

# Package identity is obtained from the selected registered project, never a
# hardcoded one-off application/version/workflow run.
WINDOWS_SUFFIX = '-Setup-x64.exe'
EXTENSION_SUFFIXES = ('.crx', '.zip')


def package_identity(app):
    repo = repositories().get(app)
    if not repo:
        raise ValueError('Kayıtlı proje bulunamadı')
    from project_registry import load
    projects = load(registry_path())
    custom = next((p for p in projects if p['id'] == app and p['enabled']), None)
    is_extension = (custom['kind'] == 'extension' if custom else
                    app in ('izrota', 'e-okul-yardimcisi'))
    return repo.split('/')[-1], is_extension

SHA = re.compile(r'[0-9a-f]{64}\Z')
VERSION = re.compile(r'\d+\.\d+\.\d+(?:\.\d+)?\Z')


def select_verified_report(app, archive, report):
    """Find a verified receipt for these exact archive bytes, never trust a filename alone."""
    archive, report = Path(archive), Path(report)
    digest = sha256_file(archive)
    candidates = [report]
    # The UI may have selected a stale receipt while the verified one was
    # saved beside the artifact in a different import directory.
    for directory in {archive.parent, report.parent}:
        candidates.extend(sorted(directory.glob('*-inspection.json')))
    verified = []
    seen = set()
    for candidate in candidates:
        if candidate in seen or candidate.is_symlink() or not candidate.is_file():
            continue
        seen.add(candidate)
        try:
            data = json.loads(candidate.read_text(encoding='utf-8'))
        except (OSError, ValueError, UnicodeError):
            continue
        if (isinstance(data, dict) and data.get('application') == app
                and data.get('artifact_sha256') == digest
                and data.get('trusted_source_verified') is True
                and data.get('provenance_commit_verified') is True
                and data.get('github_digest_verified') is True
                and data.get('published') is False
                and data.get('provenance_commit_relation') in ('exact_run_head', 'verified_pr_merge')
                and type(data.get('run_id')) is int
                and isinstance(data.get('commit'), str)
                and re.fullmatch(r'[0-9a-fA-F]{40}', data['commit'])):
            verified.append((candidate, data))
    if not verified:
        raise ValueError("Bu ZIP için doğrulanmış güncel GitHub inceleme raporu bulunamadı. "
                         "ZIP'i yeniden indirmeden Actions ZIP içe aktarma doğrulamasını "
                         "yenileyin ve yeni inspection.json raporunu seçin.")
    # Prefer the explicitly selected verified report when valid.
    return next(((item, data) for item, data in verified if item == report), verified[0])


def stage_setup(app, archive, report, destination):
    repo_name, is_extension = package_identity(app)
    destination = Path(destination).expanduser().absolute()
    if destination.is_symlink():
        raise ValueError('İnceleme klasörü bağlantı olamaz')
    archive, report = map(lambda p: Path(p).expanduser().resolve(), (archive, report))
    if archive.is_symlink() or report.is_symlink() or not archive.is_file() or not report.is_file():
        raise ValueError('ZIP ve inceleme raporu bulunmalı; bağlantı kabul edilmez')
    report, data = select_verified_report(app, archive, report)
    expected = data.get('artifact_sha256')
    if not isinstance(expected, str) or not SHA.fullmatch(expected):
        raise ValueError('ZIP SHA-256 raporu geçersiz')
    # The inspector's repo registry is static; future user-added projects are
    # resolved from the same validated registry used by the app selector.
    from runner_artifact_verify import REPOSITORIES as inspection_repositories
    with patch.dict(inspection_repositories, repositories()):
        inspected = inspect_artifact(app, archive, commit=data['commit'], expected_sha256=expected, run_id=data['run_id'])
    if inspected['provenance_commit'] != data.get('provenance_commit'):
        raise ValueError('Derleme kaynak kaydı değişmiş')
    if data.get('github_digest_verified') is not True:
        raise ValueError('GitHub SHA-256 doğrulaması eksik')
    # No path in the archive is trusted until inspect_artifact checks all entries.
    with zipfile.ZipFile(archive) as z:
        records = [i for i in z.infolist() if not i.is_dir()]
        if 'build-provenance.json' not in z.namelist():
            raise ValueError('Derleme kanıtı eksik')
        provenance = json.loads(z.read('build-provenance.json'))
        if not isinstance(provenance, dict):
            raise ValueError('Derleme kanıtı geçersiz')
        declared_name = provenance.get('installer') or provenance.get('package')
        # Windows setup and extension bundles have separate, explicit policies.
        # A bare artifact ZIP is never accepted as the extension package.
        if not isinstance(declared_name, str) or not declared_name:
            if is_extension:
                raise ValueError('Eklenti paket dosya adı derleme raporunda belirtilmeli')
            candidates = [i.filename for i in records if i.filename.endswith(WINDOWS_SUFFIX) and '/' not in i.filename]
            if len(candidates) != 1:
                raise ValueError('ZIP içinde tek bir Windows Setup olmalı')
            declared_name = candidates[0]
        if '/' in declared_name or '\\' in declared_name or declared_name not in z.namelist():
            raise ValueError('Paket dosya adı veya yolu geçersiz')
        if is_extension:
            if not declared_name.lower().endswith(EXTENSION_SUFFIXES):
                raise ValueError('Eklenti paket türü desteklenmiyor (.crx/.zip gerekli)')
        elif not declared_name.endswith(WINDOWS_SUFFIX):
            raise ValueError('Windows paketi Setup-x64.exe olmalı')
        setups = [i for i in records if i.filename == declared_name]
        if len(setups) != 1:
            raise ValueError('Paket ZIP içinde tekil değil')
        setup = setups[0]
        if '/' in setup.filename or setup.file_size <= 0 or setup.file_size > 1024**3:
            raise ValueError('Beklenmeyen Setup dosya yolu veya boyutu')
        version = provenance.get('version')
        if not isinstance(version, str) or not VERSION.fullmatch(version):
            raise ValueError('Derleme sürümü geçersiz')
        if not is_extension and not setup.filename.endswith(f'-{version}{WINDOWS_SUFFIX}'):
            raise ValueError('Setup sürümü derleme raporuyla uyuşmuyor')
        if (provenance.get('app') not in (app, repo_name, repo_name.replace('-', ''),
                                          'Mizansen' if app == 'mizansen' else None)
                or provenance.get('commit') != data.get('provenance_commit')):
            raise ValueError('Setup ve derleme kayıtları uyuşmuyor')
        digest = provenance.get('sha256')
        if not isinstance(digest, str) or not SHA.fullmatch(digest):
            raise ValueError('Setup SHA-256 derleme kaydında eksik')
        # Keep previous inspection evidence intact. Select a new sibling directory
        # rather than overwriting a possibly edited or already signed candidate.
        if destination.exists():
            if destination.is_symlink():
                raise ValueError('İnceleme klasörü bağlantı olamaz')
            base = destination
            for n in range(2, 1001):
                candidate = base.with_name(f'{base.name}-{n}')
                if not candidate.exists() and not candidate.is_symlink():
                    destination = candidate
                    break
            else:
                raise FileExistsError('Yeni inceleme klasörü adı oluşturulamadı')
        if destination.parent.is_symlink():
            raise ValueError('Hedef bağlantı olamaz')
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='package-review-', dir=destination.parent) as tmp:
            staging = Path(tmp)
            target = staging / setup.filename
            sha = hashlib.sha256()
            written = 0
            with z.open(setup) as src, target.open('xb') as out:
                for block in iter(lambda: src.read(1024 * 1024), b''):
                    written += len(block)
                    sha.update(block)
                    out.write(block)
            if written != setup.file_size or sha.hexdigest() != digest:
                raise ValueError('Setup derleme SHA-256 veya boyut doğrulaması başarısız')
            (staging / 'build-provenance.json').write_bytes(z.read('build-provenance.json'))
            # An inventory is a traceable *claim* about archive contents, not
            # independent CI attestation or a managed-job build receipt.
            evidence_files = []
            for member in records:
                if member.filename == setup.filename:
                    continue
                member_hash = hashlib.sha256()
                with z.open(member) as source:
                    for chunk in iter(lambda: source.read(1024 * 1024), b''):
                        member_hash.update(chunk)
                evidence_files.append({'name': member.filename,
                                       'size': member.file_size,
                                       'sha256': member_hash.hexdigest()})
            inventory = {'schema': 1, 'app': app, 'version': version,
                         'package_type': 'extension' if is_extension else 'windows_setup',
                         'artifact_sha256': expected, 'package_sha256': digest,
                         'run_id': data['run_id'], 'source_commit': data['commit'],
                         'provenance_commit': data['provenance_commit'],
                         'files': sorted(evidence_files, key=lambda entry: entry['name']),
                         'source_verified': True, 'package_integrity_verified': True,
                         'independent_build_attestation_verified': False,
                         'managed_job_evidence_created': False,
                         'release_eligible': False}
            (staging / 'evidence-index.json').write_text(
                json.dumps(inventory, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            summary = {'app': app, 'version': version, 'installer': setup.filename,
                       'installer_sha256': digest, 'archive_sha256': expected,
                       'run_id': data['run_id'], 'source_commit': data['commit'],
                       'provenance_commit': data['provenance_commit'],
                       'package_type': 'extension' if is_extension else 'windows_setup',
                       'setup_integrity_verified': True, 'evidence_index': 'evidence-index.json',
                       'independent_build_attestation_verified': False,
                       'managed_job_evidence_created': False, 'signature_verified': False,
                       'release_eligible': False, 'published': False,
                       'next': 'Bağımsız derleme ve yerel kurulum kanıtı gereklidir; otomatik imza/yayın engellidir.'}
            (staging / 'setup-review.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            staging.rename(destination)
    return {**summary, 'directory': str(destination)}


def main(argv=None):
    parser = argparse.ArgumentParser()
    for field in ('app', 'archive', 'report', 'destination'):
        parser.add_argument('--' + field, required=True)
    a = parser.parse_args(argv)
    try:
        result = stage_setup(a.app, a.archive, a.report, a.destination)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    except (ValueError, OSError, KeyError, TypeError, zipfile.BadZipFile, json.JSONDecodeError) as exc:
        print(json.dumps({'error': str(exc)}, ensure_ascii=False))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
