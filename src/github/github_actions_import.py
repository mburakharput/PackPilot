"""Import a successful, explicitly selected GitHub Actions candidate without publishing.

GitHub's artifact digest protects transfer consistency; it is NOT an independent
attestation of build integrity or permission to sign or publish.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import hashlib
import json
import re
import subprocess
import tempfile
import time
import shutil
from pathlib import Path

from github_sync import REPOSITORIES
from runner_artifact_download import _get, MAX_DOWNLOAD, SHA256
from runner_artifact_verify import inspect_artifact


def select_recent_run(app, *, call=None):
    """Select the newest successful pull-request/manual build with one unexpired candidate."""
    if app not in REPOSITORIES:
        raise ValueError('Bilinmeyen uygulama')
    call = call or subprocess.run
    repo = REPOSITORIES[app]
    listing = _get(call, f'repos/{repo}/actions/runs?per_page=30&status=completed')
    runs = listing.get('workflow_runs', [])
    if not isinstance(runs, list):
        raise ValueError('GitHub işlem listesi geçersiz')
    for run in runs:
        if not isinstance(run, dict) or run.get('event') not in ('pull_request', 'workflow_dispatch') or run.get('conclusion') != 'success':
            continue
        run_id = run.get('id')
        if type(run_id) is not int or run_id <= 0:
            continue
        artifacts = _get(call, f'repos/{repo}/actions/runs/{run_id}/artifacts?per_page=100').get('artifacts', [])
        matches = [a for a in artifacts if isinstance(a, dict) and a.get('name') == f'{repo.split("/")[-1]}-windows-candidate' and a.get('expired') is False]
        if len(matches) == 1:
            return run_id
    raise ValueError('Son 30 işlemde indirilebilir başarılı aday bulunamadı')


def import_candidate(app, run_id, destination, *, call=None, stream_factory=None, local_zip=None):
    if app not in REPOSITORIES or type(run_id) is not int or run_id <= 0:
        raise ValueError('Uygulama veya GitHub derleme numarası geçersiz')
    repo = REPOSITORIES[app]
    call = call or subprocess.run
    run = _get(call, f'repos/{repo}/actions/runs/{run_id}')
    commit = run.get('head_sha', '')
    if (run.get('id') != run_id or run.get('event') not in ('pull_request', 'workflow_dispatch') or
        run.get('status') != 'completed' or run.get('conclusion') != 'success' or
        not isinstance(commit, str) or not re.fullmatch('[0-9a-fA-F]{40}', commit)):
        raise ValueError('Başarılı ve doğrulanabilir bir Actions derlemesi seçilmeli')
    result = _get(call, f'repos/{repo}/actions/runs/{run_id}/artifacts?per_page=100')
    options = [a for a in result.get('artifacts', []) if isinstance(a, dict) and
               type(a.get('id')) is int and a['id'] > 0 and a.get('expired') is False and
               a.get('name') == f'{REPOSITORIES[app].split("/")[-1]}-windows-candidate']
    if len(options) != 1:
        raise ValueError('Bu derlemeye ait tek ve geçerli Windows aday paketi bulunamadı')
    artifact = options[0]
    if artifact.get('workflow_run', {}).get('id', run_id) != run_id:
        raise ValueError('Artifact ve derleme kimliği eşleşmiyor')
    match = SHA256.fullmatch(str(artifact.get('digest', '')))
    if not match:
        raise ValueError('GitHub artifact SHA-256 eksik')
    destination = Path(destination).expanduser().resolve()
    destination.mkdir(parents=True, exist_ok=True)
    archive = destination / f'{app}-actions-{run_id}-candidate.zip'
    report_path = destination / f'{app}-actions-{run_id}-inspection.json'
    if archive.exists() or report_path.exists():
        raise FileExistsError('Aynı aday zaten bu klasörde mevcut; üzerine yazılmadı')
    if local_zip is not None:
        source = Path(local_zip).expanduser().resolve()
        if not source.is_file() or source.suffix.lower() != '.zip' or source.is_symlink():
            raise ValueError('Geçerli bir ZIP dosyası seçilmeli')
        if source.stat().st_size > MAX_DOWNLOAD:
            raise ValueError('ZIP boyutu izin verilen sınırı aşıyor')
    else:
        source = None
    stream_factory = stream_factory or (lambda cmd: subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL))
    with tempfile.TemporaryDirectory(prefix='paketleme-actions-import-') as temp:
        staging = Path(temp) / 'candidate.zip'
        size = 0
        hasher = hashlib.sha256()
        total = artifact.get('size_in_bytes')
        if type(total) is not int or total <= 0 or total > MAX_DOWNLOAD:
            total = None
        started = time.monotonic()
        last_report = 0.0
        if source is None:
            command = ['gh', 'api', '--method', 'GET', '-H', 'Accept: application/vnd.github+json',
                       f'repos/{repo}/actions/artifacts/{artifact["id"]}/zip']
            process = stream_factory(command)
            incoming = process.stdout
        else:
            process = None
            incoming = source.open('rb')
        try:
            with incoming, staging.open('xb') as output:
                while True:
                    block = incoming.read(1024 * 1024)
                    if not block:
                        break
                    size += len(block)
                    if size > MAX_DOWNLOAD:
                        raise ValueError('Artifact izin verilen boyutu aşıyor')
                    hasher.update(block)
                    output.write(block)
                    now = time.monotonic()
                    if now - last_report >= 1 or (total is not None and size >= total):
                        elapsed = max(now - started, .001)
                        speed = size / elapsed
                        complete = f'{100 * size / total:.1f}%' if total else 'yüzde bilinmiyor'
                        remaining = f'{max(0, (total-size) / max(speed,1)):.0f} sn' if total else 'bilinmiyor'
                        total_text = f'{total / 1048576:.1f} MB' if total else '? MB'
                        print(f'İndirme: {size / 1048576:.1f} / {total_text} | {complete} | {speed / 1048576:.2f} MB/sn | Kalan ~{remaining}', flush=True)
                        last_report = now
            if process is not None and process.wait() != 0:
                raise RuntimeError('GitHub aday paketi indirilemedi; eksik dosya kullanılmadı')
        except BaseException:
            if process is not None and process.poll() is None:
                process.kill()
                process.wait()
            raise
        if hasher.hexdigest() != match.group(1).lower():
            raise ValueError('İndirilen ZIP GitHub SHA-256 ile eşleşmiyor')
        inspected = inspect_artifact(app, staging, commit=commit, expected_sha256=match.group(1), run_id=run_id)
        inspected.update({'artifact_id': artifact['id'], 'artifact_name': artifact['name'],
                          'source_event': run['event'], 'github_digest_verified': True,
                          'independent_digest_verified': False, 'signed': False,
                          'release_eligible': False, 'published': False})
        # GitHub PR workflows can build an ephemeral merge commit. Verify the
        # actual Git object and its parents, not merely a compare/ancestry hint.
        inspected['provenance_commit_relation'] = 'exact_run_head' if inspected['provenance_commit_matches_run'] else 'unverified'
        if not inspected['provenance_commit_matches_run']:
            candidate_commit = inspected.get('provenance_commit')
            if run['event'] == 'pull_request' and isinstance(candidate_commit, str) and re.fullmatch(r'[0-9a-fA-F]{40}', candidate_commit):
                try:
                    comparison = _get(call, f'repos/{repo}/compare/{commit}...{candidate_commit}')
                    merge = _get(call, f'repos/{repo}/commits/{candidate_commit}')
                    parent_shas = [parent.get('sha', '').lower() for parent in merge.get('parents', [])]
                    if (comparison.get('status') == 'ahead' and comparison.get('ahead_by') == 1
                            and comparison.get('behind_by') == 0 and comparison.get('files') == []
                            and comparison.get('merge_base_commit', {}).get('sha', '').lower() == commit.lower()
                            and merge.get('sha', '').lower() == candidate_commit.lower()
                            and len(parent_shas) == 2 and commit.lower() in parent_shas
                            and all(re.fullmatch(r'[0-9a-f]{40}', sha) for sha in parent_shas)
                            and merge.get('commit', {}).get('tree', {}).get('sha', '').lower()
                            == _get(call, f'repos/{repo}/commits/{commit}').get('commit', {}).get('tree', {}).get('sha', '').lower()):
                        inspected['provenance_commit_relation'] = 'verified_pr_merge'
                except (ValueError, OSError, RuntimeError, KeyError, TypeError, AttributeError):
                    pass
        inspected['provenance_commit_verified'] = inspected['provenance_commit_relation'] in ('exact_run_head', 'verified_pr_merge')
        # Source commit continuity is distinct from independently attested
        # artifact integrity, package signing and final release approval.
        inspected['trusted_source_verified'] = inspected['provenance_commit_verified']
        inspected['release_eligible'] = False
        inspected['warning'] = ('Kaynak commit GitHub üzerinden doğrulandı; ancak bağımsız derleme kanıtı, '
                                'uygun manifest imzası ve yayın ön kontrolleri olmadan bu ZIP yayınlanamaz.'
                                if inspected['provenance_commit_verified'] else
                                'Kaynak commit ilişkisi doğrulanamadı; ZIP yalnızca inceleme içindir.')
        # Only a fully inspected archive is persisted. No extraction and no signing.
        staging.replace(archive)
        try:
            report_path.write_text(json.dumps(inspected, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
        except BaseException:
            archive.unlink(missing_ok=True)
            raise
    inspected['archive_path'] = str(archive)
    inspected['report_path'] = str(report_path)
    return inspected


def main(argv=None):
    parser = argparse.ArgumentParser(description='GitHub Actions aday ZIP içe aktar (imza/yayın yok)')
    parser.add_argument('--app', required=True, choices=sorted(REPOSITORIES))
    parser.add_argument('--run-id', type=int, help='Boşsa en son başarılı PR veya manuel derleme seçilir')
    parser.add_argument('--destination', required=True)
    parser.add_argument('--local-zip', help='İndirilmiş GitHub Actions artifact ZIP dosyasını doğrudan seç')
    args = parser.parse_args(argv)
    try:
        run_id = args.run_id if args.run_id is not None else select_recent_run(args.app)
        print(json.dumps(import_candidate(args.app, run_id, args.destination, local_zip=args.local_zip), ensure_ascii=False, indent=2))
        return 0
    except (ValueError, OSError, RuntimeError) as exc:
        print(json.dumps({'error': str(exc)}, ensure_ascii=False))
        return 2

if __name__ == '__main__':
    raise SystemExit(main())
