"""Read-only review of a GitHub-built package and job metadata.

GitHub API responses are not independent attestations. Never signs or publishes.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import json
import re
from github_sync import REPOSITORIES
from runner_evidence_review import review_run
from runner_artifact_auto import inspect_latest


def review_candidate(app, *, commit=None, evidence_review=None, artifact_inspection=None):
    if app not in REPOSITORIES:
        raise ValueError('Bilinmeyen uygulama')
    artifact_inspection = artifact_inspection or inspect_latest
    evidence_review = evidence_review or review_run
    package = artifact_inspection(app, commit=commit)
    if not isinstance(package, dict) or package.get('app') != app or package.get('repository') != REPOSITORIES[app]:
        raise ValueError('Artifact kaynağı eşleşmiyor')
    run_id = package.get('run_id')
    sha = package.get('commit')
    if type(run_id) is not int or run_id <= 0 or not isinstance(sha, str) or not re.fullmatch(r'[a-fA-F0-9]{40}', sha):
        raise ValueError('Derleme kimliği geçersiz')
    if commit is not None and sha.lower() != commit.lower():
        raise ValueError('İstenen commit ile artifact uyuşmuyor')
    inspection = package.get('inspection')
    if (not isinstance(inspection, dict) or inspection.get('downloaded') is not True or
            inspection.get('temporary_sources_deleted') is not True or
            inspection.get('app') != app or inspection.get('run_id') != run_id or
            inspection.get('artifact_id') != package.get('artifact_id') or
            inspection.get('signed') is not False or
            inspection.get('release_eligible') is not False or
            inspection.get('independent_digest_verified') is not False or
            package.get('signed') is not False or package.get('published') is not False or
            package.get('release_eligible') is not False or
            type(package.get('artifact_id')) is not int or package['artifact_id'] <= 0 or
            not isinstance(package.get('artifact_name'), str) or not package['artifact_name'].strip()):
        raise ValueError('Artifact geçici doğrulama tamamlanmadı')
    evidence = evidence_review(app, run_id, sha)
    if (not isinstance(evidence, dict) or evidence.get('app') != app or
        evidence.get('repository') != REPOSITORIES[app] or evidence.get('run_id') != run_id or
        evidence.get('commit') != sha.lower() or evidence.get('github_job_success_observed') is not True or
        evidence.get('signing_allowed') is not False or evidence.get('release_eligible') is not False or
        evidence.get('trusted_attestation') is not False):
        raise ValueError('GitHub iş kanıtı eşleşmiyor')
    return {
        'app': app, 'repository': REPOSITORIES[app], 'run_id': run_id,
        'commit': sha.lower(), 'artifact_id': package['artifact_id'],
        'artifact_name': package['artifact_name'],
        'artifact_inspected': True, 'github_job_success_observed': True,
        'independent_attestation_verified': False,
        'signing_allowed': False, 'release_eligible': False, 'published': False,
        'temporary_sources_deleted': True,
        'next_step': 'Bağımsız test ve izolasyon kanıtı olmadan imza/yayın yapılamaz',
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description='GitHub paket ve iş kanıtını birlikte denetler; imza/yayın yapmaz')
    parser.add_argument('--app', required=True)
    parser.add_argument('--commit')
    args = parser.parse_args(argv)
    try:
        print(json.dumps(review_candidate(args.app, commit=args.commit), ensure_ascii=False, indent=2))
        return 0
    except (ValueError, RuntimeError, KeyError, OSError) as exc:
        print(json.dumps({'error': str(exc)}, ensure_ascii=False))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
