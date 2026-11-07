"""Read-only inspection of an already signed Windows package and updater evidence.

This never copies, executes, signs, publishes, or marks test evidence successful.
"""
from path_safety import resolve_existing
from pathlib import Path
import re

from common_artifact_receipt import verify as verify_receipt
from common_release import plan as make_release_plan
from common_release_signature_review import review as review_signatures
from common_updater_compatibility import required_assets
from build_receipt import sha256
from recovery_storage import read

MAX_PACKAGE_SIZE = 1024 ** 3
HEX = re.compile(r'[0-9a-f]{64}\Z')


def _regular_file(path):
    path = Path(path).expanduser()
    if path.is_symlink() or not path.is_file():
        return None
    try:
        resolved = resolve_existing(path)
    except OSError:
        return None
    if resolved != resolve_existing(path.absolute()):
        return None
    return resolved

def _previous_job_evidence(app, artifact, digest, queue_path=None):
    from operation_history import OperationHistory
    queue_path = queue_path or (Path.home() / '.paketleme-merkezi-operation-queue.json')
    try:
        history = OperationHistory(queue_path)
        jobs = history.jobs(app)
        target = resolve_existing(Path(artifact))
    except (OSError, ValueError, KeyError):
        return []
    matched = []
    for job in jobs:
        if job.get('status') != 'completed':
            continue
        file_entries = [entry for entry in history.evidence(job['id'])
                        if entry.get('scope') == 'sha256-only-not-signature-or-publication'
                        and entry.get('sha256') == digest
                        and Path(entry.get('file', '')).resolve() == target
                        and history.verify_file(entry)]
        if not file_entries:
            continue
        completed = {str(stage).casefold() for stage in job.get('completed', [])}
        tests_verified = bool(job.get('test_evidence', {}).get('verified') is True
                             or completed & {'test', 'tests', 'ci-tests'})
        build_verified = bool(job.get('build_evidence', {}).get('verified') is True
                             or job.get('operation') in {'main-local-test-package', 'local-test-package'}
                             or 'build' in completed or 'package' in completed)
        matched.append({
            'job_id': job['id'], 'operation': job['operation'], 'status': job['status'],
            'artifact_sha256': digest, 'artifact_file_evidence_verified': True,
            'build_evidence_verified': build_verified,
            'test_evidence_verified': tests_verified,
            'source_evidence': job.get('source_evidence'),
            'signing_evidence': job.get('signing_evidence'),
        })
    return matched


def _append_previous_evidence(report, app, artifact, queue_path=None):
    report['previous_operation_evidence'] = _previous_job_evidence(
        app, artifact, report['sha256'], queue_path)
    prior = report['previous_operation_evidence'][-1] if report['previous_operation_evidence'] else None
    report['build_evidence_verified'] = bool(prior and prior['build_evidence_verified'])
    report['test_evidence_verified'] = bool(prior and prior['test_evidence_verified'])
    if not report['build_evidence_verified']:
        report['missing'].append('previous_build_evidence')
    if not report['test_evidence_verified']:
        report['missing'].append('previous_test_evidence')


def _managed_job_evidence(job, app, version, artifact):
    from common_job_source import recheck
    from common_job_workspace import state, validate
    from common_artifact_receipt import verify as verify_build_receipt
    from build_receipt import sha256
    import xml.etree.ElementTree as ET

    try:
        job, owner = validate(job, app=app, version=version)
        job, owner = recheck(job)
        data = state(job)
        build = data['steps'].get('build')
        if not isinstance(build, dict) or not isinstance(build.get('artifact'), str):
            return None
        relative = Path(build['artifact'])
        if relative.is_absolute() or '..' in relative.parts:
            return None
        candidates = [path for path in (job / 'output').rglob(relative.name)
                      if path.is_file() and not path.is_symlink()]
        exact = [resolve_existing(path) for path in candidates
                 if resolve_existing(path) == resolve_existing(Path(artifact))]
        if len(exact) != 1:
            return None
        if relative.name != Path(artifact).name:
            return None
        receipt = build.get('receipt')
        if not isinstance(receipt, dict) or receipt.get('app') != app or receipt.get('version') != version:
            return None
        verify_build_receipt(artifact, receipt)
        if receipt.get('sha256') != sha256(artifact):
            return None

        test = data['steps'].get('test')
        tests_verified = False
        if isinstance(test, dict) and test.get('commit') == data['steps'].get('source', {}).get('commit'):
            report_name = test.get('report')
            if isinstance(report_name, str) and Path(report_name).name == report_name:
                report_path = job / report_name
                if (report_path.is_file() and not report_path.is_symlink()
                        and sha256(report_path) == test.get('sha256')):
                    from test_recipes import describe
                    current_recipe = describe(job / 'source', app, version)
                    if current_recipe == test.get('recipe'):
                        root = ET.parse(report_path).getroot()
                        tests_verified = bool(list(root.iter('testcase'))) and not any(
                            list(case.iter(tag)) for case in root.iter('testcase')
                            for tag in ('failure', 'error', 'skipped'))
        sign = data['steps'].get('sign')
        sign_sha = (sign.get('artifact_sha256') or sign.get('sha256')) if isinstance(sign, dict) else None
        return {'job_id': job.name, 'job_path': str(job), 'status': 'verified', 'app': app, 'version': version,
                'source_commit': data['steps'].get('source', {}).get('commit'),
                'build_evidence_verified': True, 'test_evidence_verified': tests_verified,
            'sign_evidence_verified': bool(sign_sha == receipt['sha256']),
            'continuation_stage': ('sign' if tests_verified and sign_sha != receipt['sha256'] else None)}
    except (OSError, ValueError, KeyError, TypeError, ET.ParseError):
        return None


def _find_managed_job(jobs_directory, app, version, artifact):
    root = Path(jobs_directory)
    if root.is_symlink() or not root.is_dir():
        return None
    matches = []
    for path in root.glob('job-*'):
        if not path.is_dir() or path.is_symlink() or path.is_junction():
            continue
        evidence = _managed_job_evidence(path, app, version, artifact)
        if evidence:
            matches.append(evidence)
    return matches[0] if len(matches) == 1 else None


def review_existing_package(app, artifact, trusted_public_key, receipt_path=None,
                            expected_version=None, history_path=None, jobs_directory=None,
                            emit=None):
    """Verify local package evidence but never grant release readiness."""
    artifact = _regular_file(artifact)
    if artifact is None:
        raise ValueError('Seçilen paket güvenli, normal bir dosya değil')
    if emit:
        emit('PACKAGE_REVIEW_STAGE=found')
    if artifact.stat().st_size <= 0 or artifact.stat().st_size > MAX_PACKAGE_SIZE:
        raise ValueError('Paket boyutu geçersiz veya izin verilen sınırı aşıyor')

    receipt_path = Path(receipt_path) if receipt_path else Path(str(artifact) + '.receipt.json')
    receipt_path = _regular_file(receipt_path)
    if receipt_path is None:
        raise ValueError('Paket için doğrulanabilir makbuz bulunamadı')
    if emit:
        emit('PACKAGE_REVIEW_STAGE=integrity')
    receipt = read(receipt_path)
    if not isinstance(receipt, dict) or receipt.get('app') != app:
        raise ValueError('Paket makbuzu seçilen uygulamayla uyuşmuyor')
    receipt_format = 'source-bound'
    if receipt.get('schema') == 1 and receipt.get('source_repository'):
        verify_receipt(artifact, receipt)
    else:
        # Older Windows build receipts contain app/version/hash but no source repo.
        # Verify those bytes first, then normalize in memory; do not rewrite the EXE or receipt.
        from build_receipt import verify_receipt as verify_build_receipt
        verify_build_receipt(artifact, receipt)
        from common_artifact_receipt import create as create_common_receipt
        receipt = create_common_receipt(artifact, app, receipt['version'])
        receipt_format = 'legacy-build-receipt'
    if emit:
        emit('PACKAGE_REVIEW_STAGE=integrity-verified')
    if emit:
        emit('PACKAGE_REVIEW_STAGE=signature')

    version = receipt['version']
    if expected_version and version != expected_version:
        raise ValueError('Paket sürümü seçili güncelleme hedefiyle uyuşmuyor')
    report = {
        'app': app,
        'version': version,
        'artifact': artifact.name,
        'sha256': sha256(artifact),
        'package_integrity_verified': True,
        'package_signature_verified': False,
        'updater_manifest_verified': False,
        'source_receipt_verified': False,
        'receipt_format': receipt_format,
        'release_eligible': False,
        'published': False,
        'missing': [],
        'problems': [],
    }

    try:
        updater_assets = required_assets(app, version)
    except ValueError as exc:
        report['problems'].append('Güncelleyici sözleşmesi doğrulanmadı: ' + str(exc))
        report['missing'].extend(('package_signature', 'updater_manifest', 'updater_manifest_signature'))
        report['missing'].append('independent_windows_install_update_test')
        _append_previous_evidence(report, app, artifact, history_path)
        if emit:
            emit('PACKAGE_REVIEW_STAGE=previous-evidence')
        return report

    if artifact.name != updater_assets[0]:
        raise ValueError('Paket adı uygulamanın güncelleyici sözleşmesiyle uyuşmuyor')
    if not isinstance(trusted_public_key, (str, Path)):
        raise ValueError('Bağımsız güvenilir Ed25519 açık anahtarı gerekli')
    trusted_public_key = _regular_file(trusted_public_key)
    if trusted_public_key is None:
        raise ValueError('Güvenilir açık anahtar güvenli bir dosya değil')

    package_signature = artifact.with_name(artifact.name + '.sig')
    checksum = artifact.with_name(artifact.name + '.sha256')
    manifest = artifact.parent / updater_assets[1]
    manifest_signature = artifact.parent / updater_assets[2]
    source_receipt = artifact.with_name(artifact.name + '.signed-receipt.json')
    source_receipt_signature = source_receipt.with_name(source_receipt.name + '.sig')
    companions = {
        'package_signature': package_signature,
        'sha256_sidecar': checksum,
        'updater_manifest': manifest,
        'updater_manifest_signature': manifest_signature,
    }
    if receipt.get('source_commit'):
        companions.update({
            'source_receipt': source_receipt,
            'source_receipt_signature': source_receipt_signature,
        })
    else:
        report['missing'].append('source_commit_bound_signed_receipt')

    safe_companions = {}
    mandatory_missing = []
    if emit:
        emit('PACKAGE_REVIEW_STAGE=signature-check')
    for key, path in companions.items():
        safe = _regular_file(path)
        if safe is None:
            report['missing'].append(key)
            if key not in {'source_receipt', 'source_receipt_signature'}:
                mandatory_missing.append(key)
        else:
            safe_companions[key] = safe

    if mandatory_missing:
        report['previous_operation_evidence'] = _previous_job_evidence(
            app, artifact, report['sha256'], history_path)
        if report['previous_operation_evidence']:
            prior = report['previous_operation_evidence'][-1]
            report['build_evidence_verified'] = prior['build_evidence_verified']
            report['test_evidence_verified'] = prior['test_evidence_verified']
            if not prior['build_evidence_verified']:
                report['missing'].append('previous_build_evidence')
            if not prior['test_evidence_verified']:
                report['missing'].append('previous_test_evidence')
        else:
            report['build_evidence_verified'] = False
            report['test_evidence_verified'] = False
            report['previous_operation_evidence'] = []
            report['missing'].extend(('previous_build_evidence', 'previous_test_evidence'))
        report['managed_job_evidence'] = _find_managed_job(
            jobs_directory or (Path(__file__).resolve().parent / 'Jobs'), app, version, artifact)
        if report['managed_job_evidence']:
            managed = report['managed_job_evidence']
            report['build_evidence_verified'] = managed['build_evidence_verified']
            report['test_evidence_verified'] = managed['test_evidence_verified']
            if managed.get('continuation_stage'):
                report['continuation_stage'] = managed['continuation_stage']
        report['missing'].append('independent_windows_install_update_test')
        if emit:
            emit('PACKAGE_REVIEW_STAGE=evidence')
        return report

    declared_checksum = safe_companions['sha256_sidecar'].read_text(encoding='ascii').strip()
    if declared_checksum != f"{report['sha256']}  {artifact.name}":
        report['problems'].append('SHA-256 yan dosyası paketle uyuşmuyor')
        report['missing'].append('independent_windows_install_update_test')
        return report

    additional = [
        safe_companions['package_signature'],
        safe_companions['sha256_sidecar'],
        safe_companions['updater_manifest'],
        safe_companions['updater_manifest_signature'],
    ]
    if receipt.get('source_commit'):
        additional.extend((safe_companions['source_receipt'],
                           safe_companions['source_receipt_signature']))

    try:
        release_plan = make_release_plan(artifact, receipt, additional)
        review_signatures(release_plan, trusted_public_key)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        report['problems'].append('İmza veya güncelleme kanıtı doğrulanamadı: ' + str(exc))
    else:
        report['package_signature_verified'] = True
        report['updater_manifest_verified'] = True
        report['source_receipt_verified'] = bool(receipt.get('source_commit'))

    if emit:
        emit('PACKAGE_REVIEW_STAGE=previous-evidence')
    _append_previous_evidence(report, app, artifact, history_path)
    report['managed_job_evidence'] = _find_managed_job(
        jobs_directory or (Path(__file__).resolve().parent / 'Jobs'), app, version, artifact)
    if report['managed_job_evidence']:
        managed = report['managed_job_evidence']
        report['build_evidence_verified'] = managed['build_evidence_verified']
        report['test_evidence_verified'] = report['test_evidence_verified'] or managed['test_evidence_verified']
        if managed.get('continuation_stage') and not report['package_signature_verified']:
            report['continuation_stage'] = managed['continuation_stage']
        if managed.get('sign_evidence_verified'):
            report['package_signature_verified'] = True
    report['missing'].append('independent_windows_install_update_test')
    report['missing'].append('explicit_release_preflight_and_approval')
    if emit:
        emit('PACKAGE_REVIEW_STAGE=evidence')
    return report


def link_review_to_job(job, artifact, trusted_public_key, receipt_path=None,
                       expected_version=None, history_path=None, jobs_directory=None):
    """Store a recheckable review reference without promoting managed stages."""
    from common_job_workspace import validate, state
    from recovery_storage import write

    job, owner = validate(job)
    report = review_existing_package(owner['app'], artifact, trusted_public_key, receipt_path,
                                     expected_version=expected_version, history_path=history_path,
                                     jobs_directory=jobs_directory)
    if report['version'] != owner['version']:
        raise ValueError('İmzalı paket sürümü yönetilen işlemin sürümüyle uyuşmuyor')
    steps = state(job)['steps']
    managed = report.get('managed_job_evidence') or {}
    if 'build' in steps and (managed.get('job_path') != str(job)
                             or not managed.get('build_evidence_verified')):
        raise ValueError('Paket, yönetilen işin doğrulanmış build çıktısıyla uyuşmuyor')

    evidence_directory = job / 'review-evidence'
    if evidence_directory.is_symlink() or evidence_directory.is_junction():
        raise ValueError('Paket inceleme kanıt klasörü bağlantı olamaz')
    evidence_directory.mkdir(exist_ok=True)
    if not evidence_directory.is_dir():
        raise ValueError('Paket inceleme kanıt klasörü geçersiz')
    stored = {
        'schema': 1,
        'app': owner['app'],
        'version': owner['version'],
        'artifact_path': str(Path(artifact).expanduser().absolute()),
        'receipt_path': str(Path(receipt_path).expanduser().absolute()) if receipt_path else None,
        'trusted_public_key_path': str(Path(trusted_public_key).expanduser().absolute()),
        'artifact_sha256': report['sha256'],
        'review': report,
        'managed_build_recorded': bool(managed.get('build_evidence_verified')),
        'tests_recorded': bool(managed.get('test_evidence_verified')),
        'continuation_stage': managed.get('continuation_stage'),
        'release_eligible': False,
    }
    target = evidence_directory / 'signed-package-import.json'
    write(target, stored, exclusive=True)
    return {**stored, 'report_path': str(target)}
