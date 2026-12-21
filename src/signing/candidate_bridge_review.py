"""Live GitHub review + local artifact binding; never signs or authorizes release.

The provided digest must come from a source independent of GitHub metadata.
The local file is never executed, extracted, uploaded or altered.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import json
import re
from candidate_bridge import bind_candidate
from runner_candidate_review import review_candidate


def review_local_candidate(app, artifact, expected_sha256, *, reviewer=None):
    if not isinstance(expected_sha256, str) or not re.fullmatch(r'[a-fA-F0-9]{64}', expected_sha256):
        raise ValueError('Bağımsız SHA-256 geçersiz')
    reviewer = reviewer or review_candidate
    review = reviewer(app)
    if not isinstance(review, dict) or review.get('temporary_sources_deleted') is not True:
        raise ValueError('GitHub geçici indirme temizliği doğrulanmadı')
    result = bind_candidate(app, artifact, review,
                            expected_artifact_sha256=expected_sha256.lower())
    result['artifact_id'] = review.get('artifact_id')
    result['artifact_name'] = review.get('artifact_name')
    result['live_github_review_observed'] = True
    result['independent_digest_origin_verified'] = False
    result['signing_allowed'] = False
    result['release_eligible'] = False
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description='GitHub işi ve yerel paket eşleştirme; imzalama ve yayın yok')
    parser.add_argument('--app', required=True)
    parser.add_argument('--artifact', required=True)
    parser.add_argument('--independent-sha256', required=True)
    args = parser.parse_args(argv)
    try:
        result = review_local_candidate(args.app, args.artifact, args.independent_sha256)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ValueError, RuntimeError, OSError, KeyError) as exc:
        print(json.dumps({'error': str(exc)}, ensure_ascii=False))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
