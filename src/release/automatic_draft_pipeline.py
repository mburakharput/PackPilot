"""Select a source, reuse common job engines, stop at a verified draft.

Generic packaging remains available separately. This orchestration admits only
registered profiles whose updater and Windows packaging contracts are known.
No publish operation is imported here.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import json
import subprocess
from pathlib import Path


def continue_draft(job, config, trusted_key, *, app, authorized=False):
    if not authorized:
        raise ValueError('İmzalama ve GitHub taslağı için açık onay gerekli')
    from job_lock import operation_scope
    with operation_scope(job, operation='draft'):
        return _continue_draft(job, config, trusted_key, app=app, authorized=authorized)


def _continue_draft(job, config, trusted_key, *, app, authorized=False):
    if not authorized:
        raise ValueError('İmzalama ve GitHub taslağı için açık onay gerekli')
    from managed_job_evidence import require_candidate, inspect_job
    from common_job_workspace import validate, state
    from common_release_job import release_plan, draft, verify_draft
    from common_release_signature_review import review
    from common_job_sign import execute as sign

    path, owner = validate(job, app=app)
    from operation_control import bind, checkpoint
    bind(source=path / 'source', job=path, trusted_key=trusted_key)
    checkpoint('İmza ve taslak kanıt kontrolü öncesi')
    require_candidate(path, app=app, trusted_key=trusted_key)
    steps = state(path)['steps']
    if steps.get('publish') or steps.get('remote_verify'):
        raise ValueError('Yayın kaydı olan iş otomatik taslak olarak değiştirilemez')
    if steps.get('sign'):
        checked = inspect_job(path, app=app, trusted_key=trusted_key)
        if 'sign' not in checked['verified_steps']:
            raise ValueError('Mevcut imza doğrulanamadı: ' + '; '.join(checked['issues']))
    else:
        sign(path, config, trusted_key)
    checkpoint('Taslak planı ve yükleme öncesi')
    plan = release_plan(path)
    review(plan, trusted_key)
    saved = state(path)['steps'].get('draft')
    if saved:
        # A stale repository mapping or changed file set may not resume another draft.
        if saved.get('plan') != plan:
            raise ValueError('Taslak planı değişmiş; otomatik devam engellendi')
    else:
        draft(path, (), trusted_key, authorized=True)
    remote = verify_draft(path, trusted_key)
    if remote.get('verified') is not True or remote.get('draft') is not True:
        raise ValueError('Uzak taslak doğrulanamadı')
    return {'job': str(path), 'app': app, 'version': owner['version'],
            'draft': True, 'published': False, 'remote_verified': True,
            'repository': plan['repository'], 'tag': plan['tag']}


def prepare(jobs, app, version, config, trusted_key, *, source=None,
            entrypoint=None, job=None, authorized=False, expected_source_sha256=None):
    if not authorized:
        raise ValueError('Kaynak yürütme, imzalama ve GitHub taslağı için açık onay gerekli')
    # Do not run a user-managed project through the historical fixed-profile
    # test/build/sign/draft contracts. This gate precedes all side effects.
    from workflow import _reject_registered_legacy_route
    _reject_registered_legacy_route(app)
    if job is not None and (source is not None or entrypoint is not None):
        raise ValueError('Mevcut iş ve yeni kaynak birlikte seçilemez')
    if expected_source_sha256 is not None:
        import re
        if source is None or not re.fullmatch(r'[0-9a-f]{64}', expected_source_sha256):
            raise ValueError('Kaynak özeti yalnız yerel kaynak için ve 64 haneli SHA-256 biçiminde geçerli.')
    from release_flow import kind_for
    if kind_for(app) == 'source-zip':
        raise ValueError('PackPilot kaynak ZIP akışı Windows Setup üretmez. Bu akışı Ed25519/Setup taslağına göndermeyin; önce doğrulanmış Windows EXE/Setup adayı oluşturun. Kaynak ZIP tek başına yayın adayı değildir.')
    from common_updater_compatibility import required_assets
    from managed_full_draft_pipeline import preflight_signing
    required_assets(app, version)  # Unknown packaging/updater contracts fail before execution.
    if job is not None:
        from common_job_workspace import validate, state
        path, _ = validate(job, app=app, version=version)
        if not state(path)['steps'].get('sign'):
            preflight_signing(app, config, trusted_key)
    elif source is None:
        preflight_signing(app, config, trusted_key)
        from managed_candidate_pipeline import prepare_candidate
        path = Path(prepare_candidate(jobs, app, version)['job'])
    else:
        preflight_signing(app, config, trusted_key)
        from local_delivery import prepare as local_candidate
        from draft_source_selection import describe, choose
        from generic_exe import workspace, unpack_project
        from archive_source import is_source_archive
        options = ({'expected_source_sha256': expected_source_sha256}
                   if expected_source_sha256 is not None else {})
        selection = describe(source)
        selected = Path(selection['source'])
        entrypoint = choose(selection, entrypoint)
        if is_source_archive(selected):
            Path(jobs).mkdir(parents=True, exist_ok=True)
            with workspace(Path(jobs)) as work:
                root = unpack_project(selected, work)
                entry = _entry(root, app, entrypoint)
                path = local_candidate(jobs, app, version, root, entry, **options)
        else:
            root = selected
            path = local_candidate(jobs, app, version, root, _entry(root, app, entrypoint), **options)
    print('JOB_CREATED=' + str(path), flush=True)
    return continue_draft(path, config, trusted_key, app=app, authorized=True)


def _entry(root, app, explicit):
    from managed_job_evidence import regular_child
    if explicit:
        return regular_child(root, explicit)
    from source_candidates import discover_candidates
    candidates = discover_candidates(root)['python_entries']
    if len(candidates) == 1:
        return regular_child(root, candidates[0])
    raise ValueError('Tek bir proje giriş dosyası belirlenemedi; açık seçim gerekli')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('app', 'version', 'config', 'trusted-key'):
        parser.add_argument('--' + name, required=True)
    parser.add_argument('--jobs', type=Path, default=Path(__file__).resolve().parents[2] / 'Jobs')
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--source', type=Path)
    source.add_argument('--job', type=Path)
    parser.add_argument('--entrypoint')
    parser.add_argument('--expected-source-sha256')
    parser.add_argument('--approve-draft', action='store_true')
    parser.add_argument('--cancel-file', type=Path)
    args = parser.parse_args(argv)
    try:
        from contextlib import nullcontext
        from operation_control import cancellation
        from job_lock import locked
        with cancellation(args.cancel_file), (locked(args.job, operation='draft') if args.job and args.approve_draft else nullcontext()):
            result = prepare(args.jobs, args.app, args.version, args.config, args.trusted_key,
                             source=args.source, entrypoint=args.entrypoint, job=args.job,
                             authorized=args.approve_draft, expected_source_sha256=args.expected_source_sha256)
        print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
        return 0
    except InterruptedError as exc:
        print('OTOMATİK AKIŞ İPTAL EDİLDİ: ' + str(exc), flush=True)
        return 130
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as exc:
        print('OTOMATİK AKIŞ DURDURULDU: ' + str(exc), flush=True)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
