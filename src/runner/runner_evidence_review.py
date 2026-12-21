"""Read-only review of a GitHub run. Never upgrades metadata to trusted attestation."""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import json
from runner_evidence import inspect_build_evidence


def review_run(app, run_id, commit, *, inspect=None):
    inspect = inspect or inspect_build_evidence
    evidence = inspect(app, run_id, commit)
    if (evidence.get('app') != app or evidence.get('run_id') != run_id or
            evidence.get('commit') != commit.lower() or
            evidence.get('observed_success') is not True):
        raise ValueError('GitHub işlem kanıtı eşleşmedi')
    return {
        'app': app, 'repository': evidence['repository'], 'run_id': run_id,
        'commit': commit.lower(), 'jobs': evidence['job_metadata'],
        'github_job_success_observed': True,
        'trusted_attestation': False, 'signing_allowed': False,
        'release_eligible': False, 'published': False,
        'next_step': 'Bağımsız test/izolasyon kanıtı doğrulanmadan imza veya yayın yapılamaz',
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description='GitHub derleme kanıtlarını salt okunur incele')
    parser.add_argument('--app', required=True)
    parser.add_argument('--run-id', type=int, required=True)
    parser.add_argument('--commit', required=True)
    args = parser.parse_args(argv)
    try:
        print(json.dumps(review_run(args.app, args.run_id, args.commit), ensure_ascii=False, indent=2))
        return 0
    except (ValueError, RuntimeError, KeyError, OSError) as exc:
        print(json.dumps({'error': str(exc)}, ensure_ascii=False))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
