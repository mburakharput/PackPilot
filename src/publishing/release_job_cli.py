"""Operator-approved GitHub draft and final publication for managed release jobs.

Every command revalidates the job ownership, bytes and signing/test evidence.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import json
from common_job_workspace import validate
from common_release_job import release_plan, draft, verify_draft, finalize
from common_release_final import approval_text


def execute(args):
    path, owner = validate(args.job, app=args.app)
    if args.action == 'link-review':
        if not args.review_directory:
            raise ValueError('İnceleme klasörü gerekli')
        from common_evidence_link import link_review
        receipt = link_review(path, args.review_directory)
        print('İnceleme kanıtı işe bağlandı (yayın onayı DEĞİL):', json.dumps(receipt, ensure_ascii=False))
    elif args.action == 'evidence-next':
        from common_evidence_next import next_actions
        print(json.dumps(next_actions(path), ensure_ascii=False, indent=2))
    elif args.action == 'evidence-status':
        from common_evidence_status import review_status
        print(json.dumps(review_status(path), ensure_ascii=False, indent=2))
    elif args.action == 'inspect':
        plan = release_plan(path)
        print('Hedef:', plan['repository'], plan['tag'])
        print('Kaynak:', plan['source_repository'], plan['source_commit'])
        for item in plan['files']:
            print('Dosya:', item['name'], item['sha256'])
        print('Yayın yapılmadı; yalnızca yerel dosyalar ve iş kaydı kontrol edildi.')
    elif args.action == 'export-sbom':
        if not args.trusted_key or not args.sbom_output:
            raise ValueError('SBOM için güvenilir açık anahtar ve çıktı yolu gerekli')
        from common_release_job import export_verified_job_sbom
        print(json.dumps(export_verified_job_sbom(path, args.trusted_key, args.sbom_output, kind=args.sbom_kind), ensure_ascii=False))
    elif args.action == 'draft':
        if not args.approve_draft or not args.trusted_key:
            raise ValueError('Taslak için açık onay ve güvenilir açık anahtar gereklidir')
        result = draft(path, (), args.trusted_key, authorized=True, notes=getattr(args, 'notes', None))
        print('GitHub taslak Release doğrulandı:', json.dumps(result, ensure_ascii=False))
    elif args.action == 'verify-draft':
        if not args.trusted_key:
            raise ValueError('Güvenilir açık anahtar gerekli')
        result = verify_draft(path, args.trusted_key)
        print('Taslak uzak bayt doğrulaması:', json.dumps(result, ensure_ascii=False))
    elif args.action == 'publish':
        if not all((args.trusted_key, args.approval)):
            raise ValueError('Güvenilir yayın açık anahtarı ve son onay gerekli')
        from common_job_workspace import state
        saved = state(path)['steps'].get('draft')
        if not saved:
            raise ValueError('Doğrulanmış taslak bulunamadı')
        from common_release_final import first_release_approval
        first_release = getattr(args, 'first_release', False)
        expected = approval_text(saved['plan'])
        if first_release:
            expected = first_release_approval(expected)
        if args.approval != expected:
            raise ValueError('Yayın onayı hedef ve dosya özetleriyle eşleşmiyor')
        result = finalize(path, args.trusted_key, approval=args.approval,
                          test_evidence=args.test_evidence, test_signature=args.test_signature,
                          trusted_test_key=args.trusted_test_key, clean=False,
                          **({'windows_test_override': args.windows_test_override}
                             if getattr(args, 'windows_test_override', None) else {}),
                          **({'first_release': True} if first_release else {}))
        print('GitHub yayını uzak baytlarla doğrulandı:', json.dumps(result, ensure_ascii=False))
    else:
        raise ValueError('Bilinmeyen eylem')
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('inspect', 'link-review', 'evidence-status', 'evidence-next', 'draft', 'verify-draft', 'publish', 'export-sbom'))
    parser.add_argument('--job', required=True)
    parser.add_argument('--app', required=True)
    parser.add_argument('--review-directory')
    parser.add_argument('--trusted-key')
    parser.add_argument('--sbom-output')
    parser.add_argument('--sbom-kind', choices=('cyclonedx','spdx'), default='cyclonedx')
    parser.add_argument('--approve-draft', action='store_true')
    parser.add_argument('--notes', help='Kullanıcı tarafından gözden geçirilmiş Türkçe sürüm notları')
    parser.add_argument('--approval')
    parser.add_argument('--first-release', action='store_true')
    parser.add_argument('--test-evidence')
    parser.add_argument('--test-signature')
    parser.add_argument('--trusted-test-key')
    parser.add_argument('--windows-test-override')
    args = parser.parse_args(argv)
    try:
        return execute(args)
    except (ValueError, OSError, KeyError, RuntimeError) as exc:
        print('YAYIN DURDURULDU:', str(exc))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
