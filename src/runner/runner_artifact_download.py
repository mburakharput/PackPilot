"""Download an Actions artifact from an explicitly verified run to a temporary file.

A download from GitHub is only a candidate, NOT a publishable or signed release.
Does not dispatch workflows, extract archives, sign, or publish.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path

from github_sync import REPOSITORIES
from runner_artifact_verify import inspect_artifact

SHA40 = re.compile(r'^[0-9a-fA-F]{40}$')
SHA256 = re.compile(r'^sha256:([a-fA-F0-9]{64})$')
MAX_DOWNLOAD = 2 * 1024**3


def _get(call, endpoint):
    try:
        p = call(['gh', 'api', '--method', 'GET', endpoint], capture_output=True,
                 text=True, timeout=40, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise RuntimeError('GitHub sorgusu başarısız') from None
    if p.returncode:
        raise RuntimeError('GitHub kaynağına erişilemiyor')
    try:
        result = json.loads(p.stdout)
    except (ValueError, TypeError):
        raise RuntimeError('GitHub yanıtı geçersiz') from None
    if not isinstance(result, dict):
        raise RuntimeError('GitHub yanıtı geçersiz')
    return result


def download_candidate(app, run_id, artifact_id, commit, *, call=None, stream_factory=None,
                       independent_sha256=None):
    """Verify run and artifact relationship before streaming ZIP, then inspect.

    Any digest supplied solely by GitHub metadata does not count as independent
    attestation. Temporary artifact is deleted even when verification fails.
    """
    if app not in REPOSITORIES or type(run_id) is not int or run_id <= 0 or type(artifact_id) is not int or artifact_id <= 0:
        raise ValueError('Uygulama veya işlem kimliği geçersiz')
    if not isinstance(commit, str) or not SHA40.fullmatch(commit):
        raise ValueError('Commit geçersiz')
    if independent_sha256 is not None and not re.fullmatch('[a-fA-F0-9]{64}', independent_sha256):
        raise ValueError('Bağımsız SHA-256 geçersiz')
    repo = REPOSITORIES[app]
    call = call or subprocess.run
    run = _get(call, f'repos/{repo}/actions/runs/{run_id}')
    if (run.get('id') != run_id or run.get('event') != 'workflow_dispatch' or
        run.get('status') != 'completed' or run.get('conclusion') != 'success' or
        str(run.get('head_sha', '')).lower() != commit.lower()):
        raise ValueError('Başarılı manuel derleme ve commit eşleşmiyor')
    data = _get(call, f'repos/{repo}/actions/runs/{run_id}/artifacts?per_page=100')
    artifacts = data.get('artifacts')
    if not isinstance(artifacts, list):
        raise ValueError('Artifact listesi geçersiz')
    matches = [a for a in artifacts if isinstance(a, dict) and a.get('id') == artifact_id and a.get('expired') is False]
    if len(matches) != 1:
        raise ValueError('Artifact bu işleme ait değil veya süresi dolmuş')
    artifact = matches[0]
    if artifact.get('workflow_run', {}).get('id', run_id) != run_id:
        raise ValueError('Artifact işlem kimliği uyuşmuyor')
    digest_field = artifact.get('digest')
    match = SHA256.fullmatch(digest_field) if isinstance(digest_field, str) else None
    if not match and independent_sha256 is None:
        raise ValueError('Artifact için SHA-256 mevcut değil')
    if match and independent_sha256 is not None and match.group(1).lower() != independent_sha256.lower():
        raise ValueError('Bağımsız SHA-256 GitHub artifact özetiyle çelişiyor')
    expected = independent_sha256 or match.group(1)
    stream_factory = stream_factory or (lambda argv: subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL))
    endpoint = f'repos/{repo}/actions/artifacts/{artifact_id}/zip'
    with tempfile.TemporaryDirectory(prefix='paketleme-artifact-') as directory:
        target = Path(directory) / 'artifact.zip'
        command = ['gh', 'api', '--method', 'GET', '-H', 'Accept: application/vnd.github+json', endpoint]
        try:
            process = stream_factory(command)
            size = 0
            with target.open('wb') as out:
                while True:
                    block = process.stdout.read(1024 * 1024)
                    if not block:
                        break
                    size += len(block)
                    if size > MAX_DOWNLOAD:
                        process.kill()
                        process.wait()
                        raise ValueError('Artifact indirme boyut sınırı aşıldı')
                    out.write(block)
            if process.wait() != 0:
                raise RuntimeError('Artifact indirilemedi')
        except OSError:
            raise RuntimeError('Artifact indirme aracı çalışmadı') from None
        result = inspect_artifact(app, target, commit=commit, expected_sha256=expected, run_id=run_id)
    result['artifact_id'] = artifact_id
    result['github_digest_verified'] = bool(match)
    result['independent_digest_verified'] = independent_sha256 is not None
    result['temporary_sources_deleted'] = True
    result['downloaded'] = True
    result['release_eligible'] = False
    result['signed'] = False
    return result


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description='GitHub artifact adayını geçici indir ve doğrula; yayın yapmaz.')
    parser.add_argument('--app', required=True, choices=sorted(REPOSITORIES))
    parser.add_argument('--run-id', required=True, type=int)
    parser.add_argument('--artifact-id', required=True, type=int)
    parser.add_argument('--commit', required=True)
    parser.add_argument('--independent-sha256')
    args = parser.parse_args(argv)
    try:
        result = download_candidate(args.app, args.run_id, args.artifact_id, args.commit,
                                    independent_sha256=args.independent_sha256)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ValueError, RuntimeError, OSError) as exc:
        print(json.dumps({'error': str(exc)}, ensure_ascii=False))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
