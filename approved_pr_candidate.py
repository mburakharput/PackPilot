"""Approve a verified PR merge, then create a fresh tested main-branch candidate.

This operation never signs or publishes. UI approval is required before invocation.
"""
import argparse
import json
from pathlib import Path
from github_pr_merge import merge_approved_pr
from managed_candidate_pipeline import prepare_candidate


def merge_then_prepare(app, number, expected_sha, version, jobs, *, merger=merge_approved_pr, preparer=prepare_candidate):
    if not version or not version.strip():
        raise ValueError('Paket sürümü belirtilmedi')
    if not expected_sha:
        raise ValueError('PR commit kimliği belirtilmedi')
    repo, message = merger(app, number, expected_sha)
    print('PR_BIRLESTIRILDI=' + repo + '#' + str(number), flush=True)
    if message:
        print(message, flush=True)
    try:
        result = preparer(Path(jobs), app, version)
    except Exception as exc:
        raise RuntimeError('PR birleştirildi; ANCAK paket hazırlığı başarısız. PR tekrar birleştirilmemeli: ' + str(exc)) from exc
    result['merged_pr'] = number
    result['repository'] = repo
    result['note'] = 'Testli aday hazır; imza ve GitHub yayını YOK'
    return result


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--app', required=True)
    parser.add_argument('--pr', required=True, type=int)
    parser.add_argument('--expected-sha', required=True)
    parser.add_argument('--version', required=True)
    parser.add_argument('--jobs', type=Path, default=Path(__file__).parent / 'Jobs')
    parser.add_argument('--approve-merge-build', action='store_true')
    args = parser.parse_args(argv)
    if not args.approve_merge_build:
        parser.error('PR birleştirme ve derleme için açık kullanıcı onayı gerekli')
    print(json.dumps(merge_then_prepare(args.app, args.pr, args.expected_sha, args.version, args.jobs), ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
