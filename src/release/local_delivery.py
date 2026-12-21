"""Local snapshot -> tests -> fresh package -> verified GitHub candidate draft.

Candidate tags are intentionally outside the updater release namespace. This
module never publishes, pushes source code or claims a GitHub source commit.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import json
import subprocess
from pathlib import Path

from build_receipt import sha256
from catalog import SELF_APP
from common_job_workspace import create, validate, record, state
from common_release_layout import layout
from local_source_prepare import prepare_project, _file_manifest, _source_fingerprint
from recovery_storage import read, write


def recheck_inputs(job):
    path, owner = validate(job)
    evidence = read(path / 'local-inputs.json')
    expected = evidence['files']
    if _source_fingerprint(expected) != evidence['source_sha256']:
        raise ValueError('Yerel kaynak kanıtı değişmiş')
    source = path / 'source'
    for name, info in expected.items():
        target = source / name
        if (not target.is_file() or target.is_symlink()
                or any(p.is_junction() or p.is_symlink() for p in (target, *target.parents))
                or not target.resolve().is_relative_to(source.resolve())
                or target.stat().st_size != info['size'] or sha256(target) != info['sha256']):
            raise ValueError('Derleme girdisi değişmiş: ' + name)
    actual, _ = _file_manifest(source)
    from artifact_guard import WINDOWS_OUTPUTS
    generated = WINDOWS_OUTPUTS.get(owner['app'], ('dist', ''))[0]
    unexpected = [name for name in actual if name not in expected
                  and name.split('/')[0] != generated]
    if unexpected:
        raise ValueError('Kaynakta beklenmeyen yeni girdi: ' + unexpected[0])
    if state(path)['steps']['source'].get('source_sha256') != evidence['source_sha256']:
        raise ValueError('İş ve kaynak kanıtı uyuşmuyor')
    return evidence


def execute_local_tests(path, *, tester=None, emit=print):
    """One real recipe execution and source-bound command-exit evidence writer."""
    from profile_test_cli import execute
    from test_recipes import describe
    from common_job_workspace import validate
    import xml.etree.ElementTree as ET
    path, owner = validate(path)
    app, version = owner['app'], owner['version']
    evidence = read(path / 'local-inputs.json')
    recheck_inputs(path)
    recipe = describe(path / 'source', app, version)
    result = (tester or execute)(app, path / 'source', version, emit=emit)
    if type(result.get('command_count')) is not int or result['command_count'] < 1:
        raise ValueError('Başarılı test komutu kanıtı yok')
    recheck_inputs(path)
    if describe(path / 'source', app, version) != recipe:
        raise ValueError('Test sırasında tarif değişti')
    report = path / 'local-tests.xml'
    suite = ET.Element('testsuite', tests=str(result['command_count']), failures='0', errors='0')
    for number in range(result['command_count']):
        ET.SubElement(suite, 'testcase', name=f'command-exit-{number + 1}')
    ET.ElementTree(suite).write(report, encoding='utf-8', xml_declaration=True)
    record(path, 'test', {**result, 'source_sha256': evidence['source_sha256'],
        'report': report.name, 'sha256': sha256(report), 'tests': result['command_count'],
        'recipe': recipe, 'report_kind': 'command-exit-checks'})
    return result


def prepare(jobs, app, version, source, entrypoint, *, runner=None, tester=None,
            emit=print, cancelled=None, expected_source_sha256=None):
    # The legacy candidate workflow is retained only for historic catalogued
    # jobs.  Reject user-managed applications *before* creating a job, copying
    # sources or writing evidence; the shared generic engine owns those jobs.
    from workflow import _reject_registered_legacy_route
    _reject_registered_legacy_route(app)
    from catalog import VERIFIED_BUILD
    from workflow import commands, eligible_test_artifact
    from common_artifact_receipt import create as receipt
    from windows_artifact_check import capture_before, validate_after
    from windows_output_stage import stage
    from artifact_guard import WINDOWS_OUTPUTS
    from local_source_prepare import project_root_for_entry
    from path_safety import resolve_existing

    if app not in VERIFIED_BUILD:
        raise ValueError('Bu proje için doğrulanmış derleme tarifi yok')
    if resolve_existing(source) != project_root_for_entry(entrypoint):
        raise ValueError('Seçilen kaynak klasörü ve giriş dosyası uyuşmuyor')
    run = runner or subprocess.run
    cancelled = cancelled or (lambda: False)
    path = create(jobs, app, version)
    emit('[1] Yerel kaynak hazırlanıyor')
    emit('İş klasörü: ' + str(path))
    (path / 'source').rmdir()  # Only the empty directory created above.
    prepared = prepare_project(source, path / 'source', app, entrypoint)
    files, _ = _file_manifest(path / 'source')
    evidence = {'source_sha256': _source_fingerprint(files), 'files': files}
    if evidence['source_sha256'] != prepared['source_sha256']:
        raise ValueError('Yerel kaynak özeti uyuşmuyor')
    if expected_source_sha256 is not None and evidence['source_sha256'] != expected_source_sha256:
        raise ValueError('Seçilen kaynak Setup’ın paket kaydındaki kaynakla eşleşmiyor.')
    write(path / 'local-inputs.json', evidence, exclusive=True)
    record(path, 'source', {'kind': 'local-snapshot', 'source_sha256': evidence['source_sha256'], 'commit': None})
    from operation_control import bind, checkpoint
    bind(source=path / 'source', job=path)
    emit('JOB_CREATED=' + str(path))
    emit('LOCAL_SOURCE_RECEIPT=' + json.dumps({
        'source_type': 'local', 'app': app, 'version': version,
        'application_name': prepared['application_name'], 'technology': prepared['technology'],
        'project_root': str(path / 'source'), 'entrypoint': prepared['entrypoint'],
        'source_sha256': evidence['source_sha256'], 'commit_verified': False}, separators=(',', ':')))
    plan = commands(app, path / 'source', version, output=path / 'output',
                    local_source=source, local_entrypoint=entrypoint)
    # The first step has already copied and independently fingerprinted source.
    for index, (title, command) in enumerate(plan[1:], 2):
        checkpoint(title, cancelled=cancelled)
        if cancelled():
            raise InterruptedError('Güvenli aşama sınırında iptal edildi; iş korundu: ' + str(path))
        recheck_inputs(path)
        emit(f'[{index}] ' + title)
        if title == 'Uygulama testlerini çalıştır':
            execute_local_tests(path, tester=tester, emit=emit)
            continue
        is_build = title == 'Yerel test paketini oluştur'
        before = capture_before(path / 'source', app, version) if is_build and app in WINDOWS_OUTPUTS else None
        result = run(command, cwd=str(Path(__file__).resolve().parents[2]), check=False, capture_output=True,
                     text=True, encoding='utf-8', errors='replace')
        if result.stdout:
            emit(result.stdout.rstrip())
        if result.stderr:
            emit(result.stderr.rstrip())
        if result.returncode:
            raise RuntimeError(title + ' başarısız; iş korundu: ' + str(path))
        recheck_inputs(path)
        if is_build:
            if not state(path)['steps'].get('test'):
                raise ValueError('Test kanıtı olmadan paket kabul edilemez')
            if before:
                candidate, _ = validate_after(path / 'source', app, before[0], before[1])
                artifact, _ = stage(candidate, path / 'output', app, version)
            else:
                artifact = eligible_test_artifact(app, path / 'source', path / 'output')
            data = receipt(artifact, app, version)
            data.update(source_kind='local-snapshot', source_sha256=evidence['source_sha256'])
            write(artifact.with_name(artifact.name + '.receipt.json'), data)
            record(path, 'build', {'artifact': artifact.name, 'receipt': data})
            if app == SELF_APP:
                emit('FINAL_OUTPUT_VERIFIED=' + json.dumps({'artifact': str(artifact), 'sha256': data['sha256']}, ensure_ascii=False))
    if not state(path)['steps'].get('build'):
        raise ValueError('Yeni paket oluşturulmadı')
    return path


def upload(job, *, authorized=False, api=None, emit=print):
    """Upload only tested immutable candidate files, with independent byte checks."""
    import tempfile
    import uuid
    from common_release_draft import _read_remote_object
    from release_remote_integrity import gh
    from common_artifact_receipt import verify
    if not authorized:
        raise ValueError('GitHub dosya yüklemesi için açık onay gerekli')
    path, owner = validate(job)
    inputs = recheck_inputs(path)
    steps = state(path)['steps']
    tests, build = steps.get('test'), steps.get('build')
    if not tests or not build or tests.get('source_sha256') != inputs['source_sha256']:
        raise ValueError('Aynı kaynak için test ve derleme kanıtı gerekli')
    artifact = path / 'output' / build['artifact']
    verify(artifact, build['receipt'])
    if build['receipt'].get('source_sha256') != inputs['source_sha256']:
        raise ValueError('Paket başka yerel kaynağa ait')
    info = layout(owner['app'], owner['version'])
    saved = read(path / 'candidate-upload.json')
    if saved:
        import re
        if (saved.get('repository') != info.release_repository
                or not re.fullmatch(re.escape(info.tag) + r'-candidate-[0-9a-f]{12}', saved.get('tag', ''))):
            raise ValueError('Aday taslak hedefi değiştirilmiş')
    names = [artifact.name, artifact.name + '.receipt.json', 'candidate-evidence.json']
    evidence = {'schema': 1, 'app': owner['app'], 'version': owner['version'],
                'source_kind': 'local-snapshot', 'source_sha256': inputs['source_sha256'],
                'artifact_sha256': build['receipt']['sha256'], 'test_mode': tests['mode'],
                'test_commands_passed': tests['command_count'],
                'signed': False, 'published': False, 'updater_release': False}
    metadata = path / 'output' / names[-1]
    if metadata.exists() and read(metadata) != evidence:
        raise ValueError('Aday metadata değişmiş; mevcut taslak üzerine yazılmadı')
    if not metadata.exists():
        write(metadata, evidence, exclusive=True)
    files = [path / 'output' / name for name in names]
    expected = {p.name: sha256(p) for p in files}
    if saved and (saved['files'] != expected or saved['source_sha256'] != inputs['source_sha256']):
        raise ValueError('Yükleme planı değişmiş; eski taslak kullanılmadı')
    if not saved:
        saved = {'tag': info.tag + '-candidate-' + uuid.uuid4().hex[:12],
                 'repository': info.release_repository, 'files': expected,
                 'source_sha256': inputs['source_sha256']}
        write(path / 'candidate-upload.json', saved, exclusive=True)
    call = api or gh
    endpoint = f"repos/{saved['repository']}/releases/tags/{saved['tag']}"
    remote = _read_remote_object(call, endpoint)
    if remote is None:
        tag = _read_remote_object(call, f"repos/{saved['repository']}/git/ref/tags/{saved['tag']}")
        if tag is not None:
            raise ValueError('GitHub etiketi zaten kullanılıyor')
        recheck_inputs(path)
        if any(sha256(p) != expected[p.name] for p in files):
            raise ValueError('Dosyalar onaydan sonra değişmiş')
        notes = ('Yerel kaynaktan TEST adayı. Kaynak GitHub commit\'i olarak sunulmaz.\n'
                 'Kaynak SHA-256: ' + inputs['source_sha256'] + '\n'
                 'Paket ve test kanıtları inceleme içindir. İmzasız aday; updater yayını değildir.\n'
                 'Son yayın ayrıca imza politikası, bağımsız Windows testleri ve açık onay gerektirir.')
        call('release', 'create', saved['tag'], '--repo', saved['repository'], '--draft', '--prerelease',
             '--title', info.tag + ' · yerel TEST adayı', '--notes', notes)
        remote = _read_remote_object(call, endpoint)
    if not remote or remote.get('draft') is not True or remote.get('prerelease') is not True or remote.get('tag_name') != saved['tag']:
        raise ValueError('GitHub taslağının kimliği veya durumu uyuşmuyor')
    from common_release_draft import _verify_draft_owner
    _verify_draft_owner(remote, call)
    assets = remote.get('assets', [])
    remote_names = [a.get('name') for a in assets]
    if len(set(remote_names)) != len(remote_names) or set(remote_names) - set(expected):
        raise ValueError('Taslak beklenmeyen dosya içeriyor; üzerine yazılmadı')
    def download_check(wanted):
        with tempfile.TemporaryDirectory(prefix='pilotage-candidate-check-') as folder:
            call('release', 'download', saved['tag'], '--repo', saved['repository'], '--dir', folder)
            actual = list(Path(folder).iterdir())
            if {p.name for p in actual} != set(wanted):
                raise ValueError('İndirilen taslak dosya kümesi uyuşmuyor')
            for p in actual:
                if p.is_symlink() or p.is_junction() or not p.is_file() or sha256(p) != expected[p.name]:
                    raise ValueError('Uzak aday dosyası değiştirilmiş: ' + p.name)
    if remote_names:
        download_check(remote_names)
    missing = [p for p in files if p.name not in remote_names]
    if missing:
        recheck_inputs(path)
        if any(sha256(p) != expected[p.name] for p in files):
            raise ValueError('Yüklenecek dosya değişmiş')
        call('release', 'upload', saved['tag'], '--repo', saved['repository'], *map(str, missing))
    remote = _read_remote_object(call, endpoint)
    if (not remote or remote.get('draft') is not True or remote.get('prerelease') is not True
            or remote.get('tag_name') != saved['tag']
            or len(remote.get('assets', [])) != len(expected)
            or {a.get('name') for a in remote['assets']} != set(expected)):
        raise ValueError('Son uzak taslak durumu doğrulanamadı')
    download_check(expected)
    result = {**saved, 'verified': True, 'draft': True, 'published': False,
              'updater_release': False, 'job': str(path),
              'url': f"https://github.com/{saved['repository']}/releases/tag/{saved['tag']}"}
    actual_url = remote.get('html_url', '')
    if isinstance(actual_url, str) and actual_url.startswith(f"https://github.com/{saved['repository']}/releases/"):
        result['url'] = actual_url
    write(path / 'candidate-upload-verified.json', result)
    emit('CANDIDATE_DRAFT_VERIFIED=' + json.dumps(result, separators=(',', ':')))
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app', required=True)
    parser.add_argument('--version', required=True)
    parser.add_argument('--source')
    parser.add_argument('--entrypoint')
    parser.add_argument('--job', type=Path, help='Yalnız yüklemeyi tekrar denemek için mevcut iş')
    parser.add_argument('--jobs', type=Path, default=Path(__file__).resolve().parents[2] / 'Jobs')
    parser.add_argument('--approve-draft', action='store_true')
    parser.add_argument('--build-only', action='store_true')
    parser.add_argument('--authorized', action='store_true')
    parser.add_argument('--cleanup-source', action='store_true')
    parser.add_argument('--cancel-file', type=Path)
    args = parser.parse_args(argv)
    if args.cleanup_source:
        if not args.authorized or not args.job:
            parser.error('Kaynak kopyası temizliği için seçili iş ve açık onay gerekli')
        try:
            validate(args.job, args.app, args.version)
            print('JOB_CREATED=' + str(args.job), flush=True)
            cleanup_source(args.job, authorized=True,
                           cancelled=lambda: bool(args.cancel_file and args.cancel_file.exists()))
            print('WORKSPACE_CLEANUP=completed; yalnız yönetilen kaynak kopyası temizlendi')
            print('TAMAMLANDI: Özgün proje, paket ve kanıtlar korundu.')
            return 0
        except InterruptedError as exc:
            print(str(exc), flush=True)
            return 130
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
            from cleanup_support import report_failure
            report_failure(exc, Path(args.job) / 'source')
            print('TEMİZLİK DURDURULDU: ' + str(exc), flush=True)
            return 1
    if args.app == SELF_APP and not args.build_only:
        parser.error('PackPilot yalnız bu bilgisayarda paketlenebilir')
    if args.build_only and not args.authorized:
        parser.error('Yerel test ve derleme için açık onay gerekli')
    if not args.build_only and not args.approve_draft:
        parser.error('Yerel test/derleme ve GitHub taslağı için açık onay gerekli')
    cancelled = lambda: bool(args.cancel_file and args.cancel_file.exists())
    try:
        if not args.build_only:
            from release_remote_integrity import gh
            gh('auth', 'status')
        if args.job:
            job, _ = validate(args.job, args.app, args.version)
        else:
            if not args.source or not args.entrypoint:
                parser.error('Kaynak ve giriş dosyası gerekli')
            job = prepare(args.jobs, args.app, args.version, args.source, args.entrypoint, cancelled=cancelled)
        from operation_control import bind, checkpoint
        bind(source=job / 'source', job=job)
        checkpoint('Teslim veya taslak yükleme öncesi', cancelled=cancelled)
        if cancelled():
            raise InterruptedError('Yükleme başlamadan iptal edildi; iş korundu: ' + str(job))
        if args.build_only:
            print('TAMAMLANDI: Yerel test paketi hazır; GitHub üzerinde değişiklik yapılmadı. İş: ' + str(job))
            return 0
        print('[5] GitHub taslağı yükleniyor ve doğrulanıyor', flush=True)
        print(json.dumps(upload(job, authorized=True), ensure_ascii=False, indent=2))
        return 0
    except InterruptedError as exc:
        print(str(exc), flush=True)
        return 130
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as exc:
        print('YEREL TASLAK DURDURULDU: ' + str(exc), flush=True)
        return 1


def cleanup_source(job, *, authorized=False, api=None, cancelled=None):
    """Read remote bytes again, then remove only this job's disposable source."""
    import shutil
    import tempfile
    from release_remote_integrity import gh
    from common_release_layout import layout
    from common_artifact_receipt import verify
    from common_release_draft import _read_remote_object
    if not authorized:
        raise ValueError('Kaynak kopyası temizliği için açık onay gerekli')
    cancelled = cancelled or (lambda: False)
    if cancelled():
        raise InterruptedError('Kaynak temizliği iptal edildi; dosyalar korundu')
    path, owner = validate(job)
    inputs = recheck_inputs(path)
    result = read(path / 'candidate-upload-verified.json')
    plan = read(path / 'candidate-upload.json')
    info = layout(owner['app'], owner['version'])
    import re
    if (not result or not plan or not result.get('verified') or result.get('published') is not False
            or result.get('draft') is not True or result.get('files') != plan.get('files')
            or result.get('repository') != info.release_repository
            or plan.get('repository') != info.release_repository
            or result.get('tag') != plan.get('tag')
            or result.get('source_sha256') != inputs['source_sha256']
            or plan.get('source_sha256') != inputs['source_sha256']
            or not re.fullmatch(re.escape(info.tag) + r'-candidate-[0-9a-f]{12}', plan.get('tag', ''))):
        raise ValueError('Bu işe bağlı doğrulanmış aday yüklemesi gerekli')
    build = state(path)['steps']['build']
    verify(path / 'output' / build['artifact'], build['receipt'])
    for name, digest in plan['files'].items():
        if Path(name).name != name or sha256(path / 'output' / name) != digest:
            raise ValueError('Yüklenen adayın yerel dosyası değişmiş')
    source = path / 'source'
    if source.parent != path or source.name != 'source' or not source.resolve().is_relative_to(path.resolve()):
        raise ValueError('Temizlik sınırı doğrulanamadı')
    for item in source.rglob('*'):
        if (item.is_symlink() or item.is_junction() or item.suffix.lower() in {'.key', '.pem', '.pfx', '.p12'}
                or item.name.startswith('.env')):
            raise ValueError('Bağlantı veya gizli dosya bulunan kaynak kopyası silinmedi')
    call = api or gh
    remote = _read_remote_object(call, f"repos/{plan['repository']}/releases/tags/{plan['tag']}")
    if (not remote or remote.get('tag_name') != plan['tag'] or remote.get('draft') is not True
            or remote.get('prerelease') is not True
            or len(remote.get('assets', [])) != len(plan['files'])
            or {a.get('name') for a in remote['assets']} != set(plan['files'])):
        raise ValueError('Temizlik öncesi uzak taslak doğrulanamadı')
    with tempfile.TemporaryDirectory(prefix='pilotage-cleanup-check-') as temp:
        call('release', 'download', plan['tag'], '--repo', plan['repository'], '--dir', temp)
        actual = list(Path(temp).iterdir())
        if {p.name for p in actual} != set(plan['files']):
            raise ValueError('Temizlik öncesi indirilen dosya kümesi uyuşmuyor')
        for item in actual:
            if item.is_symlink() or item.is_junction() or not item.is_file() or sha256(item) != plan['files'][item.name]:
                raise ValueError('Temizlik öncesi uzak dosya özeti uyuşmuyor')
    recheck_inputs(path)
    if cancelled():
        raise InterruptedError('Kaynak temizliği iptal edildi; dosyalar korundu')
    # Every recursive deletion target is the validated, owned /Jobs/job-.../source.
    from cleanup_support import checked_rmtree
    checked_rmtree(source, owner_check=lambda: recheck_inputs(path), protect_env=True)
    source.mkdir()
    write(path / 'local-source-cleaned.json', {'source_sha256': result['source_sha256'],
                                              'verified_candidate_tag': plan['tag'], 'outputs_preserved': True})
    return True


if __name__ == '__main__':
    raise SystemExit(main())
