"""Read-only discovery followed by temporary candidate download/inspection.

Never signs, uploads, dispatches workflows, or leaves the ZIP behind.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import json
from runner_artifact_select import select_candidate
from runner_artifact_download import download_candidate
from github_sync import REPOSITORIES
import re


def inspect_latest(app, *, commit=None, select=None, download=None):
    select = select or select_candidate
    download = download or download_candidate
    selected = select(app, commit=commit)
    if app not in REPOSITORIES or not isinstance(selected, dict):
        raise ValueError('Artifact seçimi doğrulanamadı')
    if (selected.get('app') != app or selected.get('repository') != REPOSITORIES[app] or
            selected.get('selected_automatically') is not True or
            type(selected.get('run_id')) is not int or selected['run_id'] <= 0 or
            type(selected.get('artifact_id')) is not int or selected['artifact_id'] <= 0 or
            not isinstance(selected.get('commit'), str) or
            not re.fullmatch(r'[0-9a-fA-F]{40}', selected['commit']) or
            not isinstance(selected.get('artifact_name'), str) or not selected['artifact_name'].strip()):
        raise ValueError('Artifact seçimi doğrulanamadı')
    if commit is not None and selected['commit'].lower() != commit.lower():
        raise ValueError('İstenen commit ile artifact uyuşmuyor')
    result = download(app, selected['run_id'], selected['artifact_id'], selected['commit'])
    if (not isinstance(result, dict) or
            result.get('artifact_id') != selected['artifact_id'] or
            result.get('downloaded') is not True or
            result.get('temporary_sources_deleted') is not True or
            result.get('release_eligible') is not False or
            result.get('signed') is not False or
            result.get('independent_digest_verified') is not False or
            result.get('run_id') != selected['run_id'] or
            result.get('app') != app):
        raise ValueError('Artifact indirme sonucu doğrulanamadı')
    return {'app': app, 'repository': selected['repository'],
            'run_id': selected['run_id'], 'artifact_id': selected['artifact_id'],
            'artifact_name': selected['artifact_name'], 'commit': selected['commit'],
            'inspection': result, 'signed': False, 'published': False,
            'release_eligible': False}


def main(argv=None):
    parser = argparse.ArgumentParser(description='Son başarılı GitHub artifact adayını geçici doğrular.')
    parser.add_argument('--app', required=True)
    parser.add_argument('--commit')
    args = parser.parse_args(argv)
    try:
        print(json.dumps(inspect_latest(args.app, commit=args.commit), ensure_ascii=False, indent=2))
        return 0
    except (ValueError, RuntimeError, OSError, KeyError) as exc:
        print(json.dumps({'error': str(exc)}, ensure_ascii=False))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
