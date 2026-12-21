"""Managed local workflow CLI. External mutations always need explicit flags."""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import json
import tempfile
from pathlib import Path


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument('action', choices=['source', 'test', 'build', 'sign', 'plan', 'draft', 'verify-draft', 'publish', 'audit', 'metadata', 'readiness', 'stage', 'migration-review', 'import-package', 'resume-review', 'drop-stale-evidence', 'recover-local-lock'])
    p.add_argument('--app')
    p.add_argument('--version')
    p.add_argument('--jobs', type=Path, default=Path(__file__).resolve().parents[2] / 'Jobs')
    p.add_argument('--job', type=Path)
    p.add_argument('--authorized', action='store_true')
    p.add_argument('--signing-config', type=Path)
    p.add_argument('--trusted-key', type=Path)
    p.add_argument('--additional', type=Path, action='append', default=[])
    p.add_argument('--approval', default='')
    p.add_argument('--first-release', action='store_true')
    p.add_argument('--test-evidence', type=Path)
    p.add_argument('--test-signature', type=Path)
    p.add_argument('--trusted-test-key', type=Path)
    p.add_argument('--clean', action='store_true')
    p.add_argument('--metadata-dir', type=Path)
    p.add_argument('--artifact', type=Path)
    p.add_argument('--receipt', type=Path)
    p.add_argument('--expected-version')
    p.add_argument('--trust-profile', type=Path, help='Bağımsız doğrulanmış uygulama güncelleme güven profili (salt okunur)')
    p.add_argument('--marker-sha256')
    p.add_argument('--confirm-processes-stopped', action='store_true')
    args = p.parse_args(argv)
    if args.action not in ('source', 'import-package') and not args.job:
        p.error('İş klasörü gerekli')
    from job_lock import locked
    from contextlib import nullcontext
    with (locked(args.job, operation=args.action) if args.job and args.action not in
          ('source', 'resume-review', 'drop-stale-evidence', 'recover-local-lock') else nullcontext()):
        return _run(args, p)


def _run(args, p):
    if args.action == 'source':
        from common_job_source import prepare
        if not args.app or not args.version:
            p.error('Uygulama ve sürüm gerekli')
        result = {'job': str(prepare(args.jobs, args.app, args.version))}
        print('JOB_CREATED=' + result['job'])
    else:
        if not args.job and args.action != 'import-package':
            p.error('İş klasörü gerekli')
        if args.job:
            from common_job_workspace import validate
            validate(args.job, args.app, args.version)
        if args.action == 'resume-review':
            from packpilot_core.services.job_review import review_managed_job
            result = review_managed_job(args.job, app=args.app, version=args.version, trusted_key=args.trusted_key)
        elif args.action == 'drop-stale-evidence':
            from packpilot_core.services.job_review import drop_stale_evidence
            result = drop_stale_evidence(args.job, app=args.app, version=args.version, trusted_key=args.trusted_key)
        elif args.action == 'recover-local-lock':
            from job_lock import recover_local
            result = recover_local(args.job, args.marker_sha256,
                                   processes_stopped=args.confirm_processes_stopped)
        elif args.action == 'stage':
            from common_release_job import release_plan
            from common_job_stage import stage
            result = {'staged_job': str(stage(args.jobs, release_plan(args.job, args.additional))),
                      'source_tests_verified': False}
        elif args.action == 'import-package':
            if not args.artifact or not args.app:
                p.error('Paket ve uygulama gerekli')
            if args.trust_profile is not None:
                from universal_existing_package_review import inspect_existing
                from recovery_storage import read
                profile = read(args.trust_profile)
                config = args.signing_config or Path.home() / '.paketleme-merkezi-signing.json'
                result = inspect_existing(args.app, args.artifact, config,
                                          trust_profile=profile, expected_version=args.expected_version)
                print(json.dumps(result, ensure_ascii=False, indent=2))
                return 0
            trusted_key = args.trusted_key
            temporary_key = None
            if not trusted_key:
                from automatic_signing import trusted_updater_public_pem
                temporary_key = tempfile.TemporaryDirectory(prefix='pm-package-trust-')
                trusted_key = Path(temporary_key.name) / 'trusted-updater.pem'
                trusted_key.write_bytes(trusted_updater_public_pem(args.app))
            try:
                from signed_package_import import link_review_to_job, review_existing_package
                if args.job:
                    result = link_review_to_job(args.job, args.artifact, trusted_key, args.receipt,
                                                expected_version=args.expected_version)
                else:
                    from recovery_storage import read
                    from common_job_workspace import create
                    receipt_path = args.receipt or Path(str(args.artifact) + '.receipt.json')
                    receipt = read(receipt_path)
                    # Schema=2 records bind identity inside delivery. Validate the
                    # candidate and digest before using those fields to create a job.
                    from build_receipt import verify_receipt as verify_build_receipt
                    normalized = verify_build_receipt(args.artifact, receipt)
                    if normalized.get('app') != args.app or not isinstance(normalized.get('version'), str):
                        raise ValueError('Paket makbuzu seçilen uygulama/sürümle eşleşmiyor')
                    receipt = normalized
                    if args.expected_version and receipt['version'] != args.expected_version:
                        raise ValueError('Paket sürümü seçili güncelleme hedefiyle uyuşmuyor')
                    # Review before creating a job so invalid packages leave no stale job record.
                    review = review_existing_package(args.app, args.artifact, trusted_key, receipt_path,
                                                     expected_version=args.expected_version,
                                                     jobs_directory=args.jobs,
                                                     emit=lambda stage: print(stage, flush=True))
                    managed = review.get('managed_job_evidence') or {}
                    managed_job_path = managed.get('job_path')
                    if (managed.get('continuation_stage') == 'sign'
                            and managed.get('test_evidence_verified') is True
                            and managed.get('build_evidence_verified') is True
                            and managed.get('job_path')):
                        from automatic_signing import signing_support, verify_signing_readiness
                        from signing_manager import key_status
                        signing_config = Path.home() / '.paketleme-merkezi-signing.json'
                        if not signing_support(args.app):
                            review['continuation_blocked'] = (
                                'Bu uygulamanın güncelleme imza sözleşmesi desteklenmiyor; paket yeniden derlenmedi.')
                        else:
                            job_path = Path(managed['job_path'])
                            try:
                                if key_status(signing_config, args.app) is None:
                                    review['continuation_blocked'] = (
                                        'İmza anahtarı kayıtlı değil; yeni anahtar oluşturulmadı ve imza aşaması başlatılmadı.')
                                else:
                                    verify_signing_readiness(args.app, job_path / 'source', signing_config,
                                                             expected_version=receipt['version'])
                                    print('PACKAGE_REVIEW_STAGE=resume-sign', flush=True)
                                    from common_job_sign import execute as sign_managed_job
                                    sign_managed_job(job_path, signing_config, trusted_key)
                                    print('PACKAGE_REVIEW_STAGE=resume-verify', flush=True)
                                    review = review_existing_package(
                                        args.app, args.artifact, trusted_key, receipt_path,
                                        expected_version=args.expected_version,
                                        jobs_directory=args.jobs)
                                    if (not review.get('package_signature_verified')
                                            or not review.get('updater_manifest_verified')):
                                        raise ValueError('Devam edilen imza kanıtı bağımsız doğrulamadan geçmedi')
                                    review['continued_from'] = 'sign'
                            except (OSError, ValueError, RuntimeError) as exc:
                                review['continuation_blocked'] = (
                                    'İmza aşaması güvenli biçimde sürdürülemedi: ' + str(exc))
                    job = (Path(managed_job_path) if managed_job_path
                           else create(args.jobs, args.app, receipt['version']))
                    continued_from = review.get('continued_from')
                    result = link_review_to_job(job, args.artifact, trusted_key, receipt_path,
                                                expected_version=args.expected_version,
                                                jobs_directory=args.jobs)
                    result['linked_job'] = str(job)
                    if continued_from:
                        result['continued_from'] = continued_from
                    if not managed_job_path:
                        result['created_job'] = str(job)
                        print('JOB_CREATED=' + str(job), flush=True)
            finally:
                if temporary_key is not None:
                    temporary_key.cleanup()
        elif args.action == 'readiness':
            from common_release_job import release_plan
            from release_readiness import review
            result = review(release_plan(args.job, args.additional), args.trusted_key,
                            test_evidence=args.test_evidence, test_signature=args.test_signature, trusted_test_key=args.trusted_test_key)
        elif args.action == 'audit':
            from common_recipe_audit import inspect_job
            result = inspect_job(args.job)
        elif args.action == 'migration-review':
            if not args.metadata_dir:
                p.error('Yerel metadata klasörü gerekli (--metadata-dir)')
            from metadata_migration_review import assess
            _, owner = validate(args.job)
            result = assess(owner['app'], owner['version'], args.metadata_dir)
        elif args.action == 'metadata':
            from common_job_workspace import validate
            from common_release_metadata_preflight import inspect_existing
            _, owner = validate(args.job)
            result = inspect_existing(owner['app'], owner['version'])
        elif args.action == 'verify-draft':
            from common_release_job import verify_draft
            result = verify_draft(args.job, args.trusted_key)
        elif args.action in ('test', 'build'):
            from common_job_test import execute as test
            from common_job_build import execute as build
            result = (test if args.action == 'test' else build)(args.job, authorized=args.authorized)
        elif args.action == 'sign':
            from common_job_sign import execute
            if not args.signing_config or not args.trusted_key:
                p.error('Kayıtlı anahtar ayarı ve bağımsız güvenilir açık anahtar gerekli')
            result = execute(args.job, args.signing_config, args.trusted_key)
        elif args.action == 'plan':
            from common_release_job import release_plan
            from common_release_final import approval_text
            result = release_plan(args.job, args.additional)
            result['required_final_approval'] = approval_text(result)
        elif args.action == 'draft':
            from common_release_job import draft
            result = draft(args.job, args.additional, args.trusted_key, authorized=args.authorized)
        else:
            from common_release_job import finalize
            result = finalize(args.job, args.trusted_key, approval=args.approval, test_evidence=args.test_evidence,
                              test_signature=args.test_signature, trusted_test_key=args.trusted_test_key, clean=args.clean,
                              **({'first_release': True} if args.first_release else {}))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (ValueError, OSError, RuntimeError) as exc:
        raise SystemExit(str(exc))
