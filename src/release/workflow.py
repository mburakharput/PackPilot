"""Non-publishing sequential UI workflow. No shell=True, no Actions, no upload."""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
from project_registry import registry_path
import argparse
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from path_safety import resolve_existing
from output_paths import default_output

from github_sync import REPOSITORIES
from catalog import VERIFIED_BUILD
from signing_manager import sign_artifact, key_status, SigningError
from artifact_guard import WINDOWS_OUTPUTS, ArtifactError
from windows_artifact_check import capture_before, validate_after

ROOT = Path(__file__).resolve().parents[2]

STANDARD_INNO_APPS = frozenset({'playlist-studio', 'kanalizasyon', 'mizansen', 'mediasist', 'rundows'})
WORKSPACE_OWNER_FILE = '.paketleme-workspace-owner.json'


def _reject_registered_legacy_route(app, *, registry=None):
    """Never run a user-managed project through name-based legacy routes.

    The old workflow remains for historical, explicitly catalogued jobs until
    their evidence/signing contracts are migrated. Registered projects must
    use the same technology-based pipeline regardless of their display name.
    """
    from project_registry import load
    path = Path(registry) if registry is not None else registry_path()
    if any(project['id'] == app for project in load(path)):
        raise ValueError(
            'Kayıtlı uygulama eski iş akışında çalıştırılamaz; '
            'genel teknoloji tabanlı paketleme hattını kullanın.')


def registered_candidate_command(source, app, version, output):
    """Read-only resolution of a registered candidate build command.

    Does not execute anything, sign artifacts, or approve publication.
    Existing generic candidate authorization remains mandatory at execution.
    """
    from common_local_build import _registered_generic_plan
    command = _registered_generic_plan(source, app, version, output,
                                       registry=registry_path())
    if command is None:
        raise ValueError('Uygulama kaydı bulunamadı; genel derleme için Uygulamalarım üzerinden kaydedin')
    return command



def registered_deliver_candidate(artifact, app, version, output, evidence, *, authorized=False):
    """Stage a registered application's exact schema=2 candidate, not a release.

    The old catalog cannot authorize delivery of a new registered app. This
    route reuses the same generic output evidence verifier as every project.
    """
    from project_registry import load
    registry = registry_path()
    project = next((entry for entry in load(registry)
                    if entry['id'] == app and entry['enabled']), None)
    if project is None:
        raise ValueError('Uygulama kaydı bulunamadı; genel çıktı teslimi yapılamaz')
    from common_job_build import stage_generic_candidate
    return stage_generic_candidate(artifact, output, app, version, evidence,
                                   authorized=authorized)


def _create_workspace_owner(workspace, app):
    workspace = resolve_existing(workspace)
    marker = workspace / WORKSPACE_OWNER_FILE
    owner = {'schema': 1, 'id': uuid.uuid4().hex, 'app': app, 'workspace': str(workspace)}
    with marker.open('x', encoding='utf-8') as stream:
        json.dump(owner, stream, ensure_ascii=True, sort_keys=True)
        stream.flush()
        os.fsync(stream.fileno())
    return owner


def _verify_workspace_owner(workspace, expected):
    workspace = Path(workspace)
    if any(p.is_symlink() or p.is_junction() for p in workspace.parents):
        raise ValueError('Çalışma alanının üst yolunda bağlantı bulundu; temizleme durduruldu')
    if (workspace.is_symlink() or getattr(workspace, 'is_junction', lambda: False)()
            or not workspace.is_dir()):
        raise ValueError('Geçici çalışma alanı güvenli değil; temizleme durduruldu')
    root = resolve_existing(workspace)
    marker = workspace / WORKSPACE_OWNER_FILE
    if marker.is_symlink() or getattr(marker, 'is_junction', lambda: False)() or not marker.is_file():
        raise ValueError('Geçici çalışma alanının sahiplik kaydı bulunamadı')
    actual = json.loads(marker.read_text(encoding='utf-8'))
    if actual != expected or actual.get('workspace') != str(root):
        raise ValueError('Geçici çalışma alanı sahipliği uyuşmuyor; temizleme durduruldu')
    for current, directories, filenames in os.walk(root, topdown=True, followlinks=False):
        base = Path(current)
        for name in (*directories, *filenames):
            path = base / name
            if path.is_symlink() or getattr(path, 'is_junction', lambda: False)():
                raise ValueError('İş alanında bağlantı bulundu; güvenli temizlik yapılamıyor')
            if not resolve_existing(path).is_relative_to(root):
                raise ValueError('İş alanı dışına çıkan yol algılandı; temizlik durduruldu')
    return root


def _verify_delivered_windows_output(app, source, output, started_at, signing_result=None,
                                    signing_config=None):
    from artifact_guard import WINDOWS_OUTPUTS
    from build_receipt import verify_receipt
    from recovery_storage import read

    if app not in WINDOWS_OUTPUTS:
        return None
    from windows_artifact_check import release_version
    from path_safety import resolve_existing
    output = Path(output).expanduser()
    if output.is_symlink() or getattr(output, 'is_junction', lambda: False)():
        raise ValueError('Nihai çıktı klasörü bağlantı olamaz')
    output.mkdir(parents=True, exist_ok=True)
    output = resolve_existing(output)

    def checked_output_file(path):
        path = Path(path)
        if (path.is_symlink() or getattr(path, 'is_junction', lambda: False)()
                or not path.is_file() or not path.resolve().is_relative_to(output)):
            raise ValueError('Nihai çıktı kanıtı güvenli, normal bir dosya değil')
        for parent in path.parents:
            if parent == output:
                break
            if parent.is_symlink() or getattr(parent, 'is_junction', lambda: False)():
                raise ValueError('Nihai çıktı kanıtında bağlantı klasörü bulundu')
        return path

    version = release_version(source, app)
    folder, template = WINDOWS_OUTPUTS[app]
    expected_name = template.format(version=version)
    candidates = []
    for path in output.rglob(expected_name):
        if path.is_symlink() or getattr(path, 'is_junction', lambda: False)() or not path.is_file():
            continue
        if not path.resolve().is_relative_to(output) or path.stat().st_mtime < started_at - 1:
            continue
        receipt_path = path.with_name(path.name + '.receipt.json')
        try:
            checked_output_file(path)
            checked_output_file(receipt_path)
            receipt = read(receipt_path)
            # Schema=2 stores app identity under delivery.app_id. Match only
            # after the signed-off receipt parser verifies and normalizes it.
            verified_receipt = verify_receipt(path, receipt)
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if verified_receipt.get('app') == app and verified_receipt.get('version') == version:
            candidates.append((path.resolve(), verified_receipt))
    if len(candidates) != 1:
        raise ValueError('Tek bir yeni ve makbuzla doğrulanmış Windows Setup bulunamadı')
    artifact, receipt = candidates[0]
    from build_receipt import sha256
    digest = sha256(artifact)
    if receipt.get('sha256') != digest:
        raise ValueError('Nihai Setup makbuzu dosya SHA-256 değeriyle uyuşmuyor')

    if signing_result is not None:
        if (signing_result.get('status') != 'verified'
                or signing_result.get('artifact_sha256') != digest
                or signing_config is None):
            raise ValueError('İmza kanıtı nihai Setup ile uyuşmuyor')
        from automatic_signing import verify_signing_readiness
        ready = verify_signing_readiness(app, source, signing_config, expected_version=version)
        with tempfile.TemporaryDirectory(prefix='pm-final-signature-check-') as temporary:
            trusted_pem = Path(temporary) / 'trusted-updater.pem'
            trusted_pem.write_bytes(ready['trusted_public_pem'])
            from signature_verify import verify_release_artifact
            signature = checked_output_file(artifact.with_name(artifact.name + '.sig'))
            verify_release_artifact(artifact, signature,
                                    trusted_pem, digest)
            from common_updater_compatibility import required_assets
            manifest_name, manifest_signature_name = required_assets(app, version)[1:]
            manifest = checked_output_file(artifact.parent / manifest_name)
            manifest_signature = checked_output_file(artifact.parent / manifest_signature_name)
            sha_sidecar = checked_output_file(artifact.with_name(artifact.name + '.sha256'))
            if sha_sidecar.read_text(encoding='utf-8').strip() != f'{digest}  {artifact.name}':
                raise ValueError('SHA-256 yan dosyası nihai Setup ile uyuşmuyor')
            from update_manifest import verify as verify_manifest
            verify_manifest(artifact, manifest, manifest_signature, trusted_pem, app, version)
            signed_receipt = checked_output_file(artifact.with_name(artifact.name + '.signed-receipt.json'))
            signed_receipt_sig = checked_output_file(signed_receipt.with_name(signed_receipt.name + '.sig'))
            signed_data = json.loads(signed_receipt.read_text(encoding='utf-8'))
            from common_artifact_receipt import verify as verify_artifact_receipt
            verify_artifact_receipt(artifact, signed_data)
            verify_release_artifact(signed_receipt, signed_receipt_sig, trusted_pem,
                                    sha256(signed_receipt))
    return {'artifact': str(artifact), 'app': app, 'version': version,
            'sha256': digest, 'receipt': receipt, 'signed': signing_result is not None}


def commands(app, destination, expected_version='', package=True, output=None, playlist_review=False,
             publisher=None, local_source=None, local_entrypoint=None):
    _reject_registered_legacy_route(app)
    from catalog import SELF_APP
    if app == SELF_APP:
        if not (local_source and local_entrypoint and package and output):
            raise ValueError('PackPilot için yerel kaynak ve ayrı paket klasörü gerekli')
        prepare = [sys.executable, str(ROOT / 'src' / 'packaging' / 'local_source_prepare.py'), '--app', app,
                   '--source', str(local_source), '--destination', str(destination),
                   '--entrypoint', str(local_entrypoint)]
        check = [sys.executable, str(ROOT / 'src' / 'packaging' / 'packpilot_package.py'), str(destination), expected_version]
        return [
            ('Yerel kaynağı hazırla', prepare),
            ('Kaynakları ve sürümü doğrula', check),
            ('Uygulama testlerini çalıştır', [sys.executable, str(ROOT / 'src' / 'packaging' / 'profile_test_cli.py'),
                '--app', app, '--source', str(destination), '--expected-version', expected_version]),
            ('Yerel test paketini oluştur', [*check, '--output', str(output)]),
        ]
    if app not in REPOSITORIES:
        raise ValueError('Bilinmeyen uygulama')
    if playlist_review:
        raise ValueError('Dal incelemesi için istediğiniz dalın kaynak klasörünü ortak paketleyicide açın.')
    if package and app not in VERIFIED_BUILD:
        raise ValueError('Bu uygulamada doğrulanmış test paketi tarifi yok; yalnızca ön kontrol yapılabilir')
    destination = str(Path(destination).expanduser().resolve())
    stages = [
        ('Kaynakları GitHub’dan al / güncelle', [sys.executable, str(ROOT / 'src' / 'github' / 'github_sync.py'), '--app', app, '--destination', destination]),
        ('Kaynakları ve sürümü doğrula', [sys.executable, str(ROOT / 'src' / 'packaging' / 'paketleyici.py'), '--app', app, '--source', destination]),
    ]
    if local_source:
        prepare = [sys.executable, str(ROOT / 'src' / 'packaging' / 'local_source_prepare.py'), '--source', str(local_source),
                   '--destination', destination]
        if local_entrypoint:
            prepare.extend(['--app', app, '--entrypoint', str(local_entrypoint)])
        stages[0] = ('Yerel kaynağı tanı ve güvenli kopyasını doğrula', prepare)
        if app in {'ogretmen-asistani', 'video-rip-studio'}:
            stages[1][1].append('--local-copy')
    if expected_version:
        stages[1][1].extend(['--expected-version', expected_version])
    if package:
        stages.append(('Uygulama testlerini çalıştır',
                       [sys.executable, str(ROOT / 'src' / 'packaging' / 'profile_test_cli.py'), '--app', app,
                        '--source', destination, '--expected-version', expected_version]))
        if app == 'ogretmen-asistani':
            build = [sys.executable, str(ROOT / 'src' / 'packaging' / 'profile_build_cli.py'), '--app', app,
                     '--source', destination, '--expected-version', expected_version]
        elif app in STANDARD_INNO_APPS:
            build = [sys.executable, str(ROOT / 'src' / 'packaging' / 'playlist_standard_build.py'), '--app', app, '--source', destination]
            if publisher:
                build.extend(['--publisher', publisher])
        else:
            build = [sys.executable, str(ROOT / 'src' / 'packaging' / 'paketleyici.py'), '--app', app, '--source', destination, '--package']
        if app in {'izrota', 'e-okul-yardimcisi'}:
            build.extend(['--output', str(Path(output) if output else default_output(app))])
        if expected_version and app not in STANDARD_INNO_APPS and app != 'ogretmen-asistani':
            build.extend(['--expected-version', expected_version])
        stages.append(('Yerel test paketini oluştur', build))
    return stages


def eligible_test_artifact(app, destination, output=None):
    """Only deterministic, manifest-derived extension TEST ZIP files are supported."""
    _reject_registered_legacy_route(app)
    from catalog import SELF_APP
    if app == SELF_APP:
        from packpilot_package import archive_name
        vp = Path(destination) / 'metadata' / 'VERSION.txt'
        version = (vp if vp.is_file() else Path(destination) / 'VERSION.txt').read_text(encoding='utf-8').strip()
        return Path(output) / archive_name(version)
    prefixes = {'izrota': 'Izrota', 'e-okul-yardimcisi': 'E-Okul-Yardimcisi'}
    if app not in prefixes:
        raise SigningError('Bu projede otomatik imza için kesin çıktı yolu henüz doğrulanmadı')
    root = Path(destination).resolve()
    version = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))['version']
    if not isinstance(version, str) or not __import__('re').fullmatch(r'\d+\.\d+\.\d+(?:\.\d+)?', version):
        raise SigningError('Geçersiz manifest sürümü')
    return (Path(output) if output else root / 'dist') / f'{prefixes[app]}-{version}-Chrome-Edge-TEST.zip'


def execute(app, destination, expected_version='', package=True, runner=None, emit=print,
            sign_test=False, signing_config=None, output=None, playlist_review=False, publisher=None,
            local_source=None, source_verifier=None, local_entrypoint=None, sign_update=False,
            release_review=False, cancelled=None, authenticode='not-required',
            authenticode_thumbprint=None):
    _reject_registered_legacy_route(app)
    cancelled = cancelled or (lambda: False)
    if playlist_review:
        raise ValueError('Dal incelemesi için istediğiniz dalın kaynak klasörünü ortak paketleyicide açın.')
    if sign_test:
        if not package or not signing_config:
            raise SigningError('İmzalama için test paketleme ve kayıtlı ayar yolu gerekli')
        if app not in {'izrota', 'e-okul-yardimcisi'}:
            raise SigningError('Otomatik imza yalnızca doğrulanmış eklenti test paketleri için açık')
        if key_status(signing_config, app) is None:
            raise SigningError('Bu uygulamanın imza anahtarı tanıtılmamış')
    if sign_update:
        from automatic_signing import signing_support
        if not package or not signing_config or not signing_support(app):
            raise SigningError('Bu uygulama için doğrulanmış otomatik Windows updater imzası yok')
    # The checkout may not exist until stage 1; snapshot immediately before BUILD.
    windows_before = None
    original_signature = None
    signing = None
    source_evidence = None
    test_runs = []
    final_output_evidence = None
    if package and app in {'izrota', 'e-okul-yardimcisi'}:
        try:
            previous = eligible_test_artifact(app, destination, output or default_output(app))
            if previous.exists():
                stat = previous.stat()
                original_signature = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
        except (OSError, ValueError, KeyError, json.JSONDecodeError):
            pass  # Source may not have been cloned yet.
    runner = runner or subprocess.run
    workflow_started_at = time.time()
    verified_source_commit = None
    stage_plan = commands(app, destination, expected_version, package, output,
                          playlist_review, publisher, local_source, local_entrypoint)
    for index, (title, command) in enumerate(stage_plan, 1):
        from operation_control import bind, checkpoint
        if Path(destination).is_dir():
            bind(source=destination)
        try:
            checkpoint(title, cancelled=cancelled)
        except InterruptedError:
            emit('İPTAL: Güvenli aşama sınırında durduruldu; sonraki işlem başlatılmadı.')
            return 130
        if cancelled():
            emit('İPTAL: Güvenli aşama sınırında durduruldu; sonraki işlem başlatılmadı.')
            return 130
        if package and app in WINDOWS_OUTPUTS and title == 'Yerel test paketini oluştur':
            try:
                windows_before = capture_before(destination, app, expected_version)
            except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
                emit('Windows çıktı ön kontrolü başarısız: ' + str(exc))
                return 1
        emit(f'[{index}] {title}')
        result = runner(command, cwd=str(ROOT), text=True, capture_output=True, encoding='utf-8', errors='replace')
        if result.stdout:
            emit(result.stdout.rstrip())
        if result.stderr:
            emit(result.stderr.rstrip())
        if result.returncode != 0:
            emit('DURDURULDU: Başarısız aşamadan sonra işlem yapılmadı.')
            return result.returncode
        if local_source and local_entrypoint and index < len(stage_plan):
            try:
                from local_source_prepare import verify_prepared_project
                receipt = verify_prepared_project(destination, app)
                source_evidence = receipt
                verified_source_commit = (receipt['commit_sha']
                                          if receipt.get('commit_verified') else None)
            except (OSError, ValueError, KeyError) as exc:
                emit('Yerel kaynak doğrulanamadı; sonraki aşama başlatılmadı: ' + str(exc))
                return 1
            emit('LOCAL_SOURCE_VERIFIED=' + receipt['source_sha256'])
        if not local_source and index < len(stage_plan):
            try:
                from github_sync import verify_source_receipt
                receipt = (source_verifier or verify_source_receipt)(app, destination)
                source_evidence = receipt
            except (OSError, ValueError, subprocess.CalledProcessError,
                    subprocess.TimeoutExpired) as exc:
                emit('GitHub kaynağı doğrulanamadı; sonraki aşama başlatılmadı: ' + str(exc))
                return 1
            emit('GitHub commit doğrulandı: ' + receipt['commit_sha'])
            verified_source_commit = receipt['commit_sha']
        if title == 'Uygulama testlerini çalıştır':
            test_runs.append({'name': title, 'status': 'passed',
                              'source_commit': verified_source_commit})
        if sign_update and title == 'Kaynakları ve sürümü doğrula':
            try:
                emit('SIGNING_STAGE=key-check')
                from automatic_signing import verify_signing_readiness
                ready = verify_signing_readiness(app, destination, signing_config,
                                                 expected_version=expected_version or None)
            except Exception as exc:
                emit('İmza güveni doğrulanamadı; test/build aşamasına geçilmedi: ' + str(exc))
                return 1
            emit('SIGNING_STAGE=key-verified:' + ready['trusted_key_fingerprint'])
    from operation_control import checkpoint
    try:
        checkpoint('Paket doğrulama ve imza öncesi', cancelled=cancelled)
    except InterruptedError:
        emit('İPTAL: Güvenli aşama sınırında durduruldu; sonraki işlem başlatılmadı.')
        return 130
    if cancelled():
        emit('İPTAL: Paketleme aşaması bitti; sonraki işlem başlatılmadı.')
        return 130
    if windows_before is not None:
        try:
            version, before = windows_before
            installer, sha = validate_after(destination, app, version, before)
            from windows_output_stage import stage
            installer, build_data = stage(installer, output or default_output(app), app, version)
            emit('Yeni Windows kurulum adayı doğrulandı: ' + installer.name)
            emit('SHA-256: ' + sha)
            emit('Windows aday paketi otomatik imzalanmadı; gerçek kurulum ve anahtar geçişi doğrulaması gerekli.')
        except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
            emit('Windows paket doğrulaması başarısız: ' + str(exc))
            return 1
    if package and app in WINDOWS_OUTPUTS and not sign_update:
        from automatic_signing import signing_support
        supported = signing_support(app)
        emit('AUTO_SIGNING_UNAVAILABLE=' + json.dumps({
            'app': app, 'status': 'skipped' if supported else 'unsupported',
            'published': False,
            'reason': ('Otomatik imzalama bu işlem için etkinleştirilmedi; paket imzasız adaydır.'
                       if supported else
                       'Uygulamanın mevcut updater imza zinciri doğrulanmadı; paket imzasız adaydır.')},
            ensure_ascii=True, separators=(',', ':')))
    if sign_update:
        try:
            from automatic_signing import sign_candidate
            emit(f'[{len(stage_plan) + 1}] Kurulum dosyası imzalanıyor ve updater manifesti doğrulanıyor')
            signing = sign_candidate(app, destination, output or default_output(app),
                                     signing_config, started_at=workflow_started_at,
                                     source_commit=verified_source_commit, emit=emit,
                                     authenticode=authenticode,
                                     authenticode_thumbprint=authenticode_thumbprint)
            emit('AUTO_SIGNING_EVIDENCE=' + json.dumps(signing, ensure_ascii=True,
                                                        separators=(',', ':')))
            emit('SIGNING_STAGE=verified')
        except Exception as exc:
            emit('İmza başarısız; yayın kanıtı oluşturulmadı: ' + str(exc))
            return 1
    if sign_test:
        artifact = eligible_test_artifact(app, destination, output or default_output(app))
        if not artifact.is_file():
            raise SigningError('Test paketi bulunamadı; imza oluşturulmadı')
        stat = artifact.stat()
        if original_signature == (stat.st_mtime_ns, stat.st_size, stat.st_ino):
            raise SigningError('Test paketi bu işlemde yenilenmedi; eski paketi imzalamak engellendi')
        result = sign_artifact(signing_config, app, artifact)
        emit('Yerel TEST imzası doğrulandı, SHA-256: ' + result['sha256'])
    if windows_before is not None:
        try:
            final_output_evidence = _verify_delivered_windows_output(
                app, destination, output or default_output(app), workflow_started_at,
                signing if sign_update else None, signing_config if sign_update else None)
            emit('FINAL_OUTPUT_VERIFIED=' + json.dumps({
                'app': app, 'version': final_output_evidence['version'],
                'sha256': final_output_evidence['sha256'],
                'signed': final_output_evidence['signed'],
                'artifact': final_output_evidence['artifact']},
                ensure_ascii=True, separators=(',', ':')))
        except Exception as exc:
            emit('Nihai Windows çıktısı doğrulanamadı; geçici çalışma alanı korunacak: ' + str(exc))
            return 1
    if release_review:
        from auto_release_readiness import assess_candidate, blocked_report
        try:
            if final_output_evidence is None:
                from release_flow import kind_for
                reason = ('Bu uygulama tarayıcı mağazası paketidir; GitHub Windows updater yayını '
                          'için doğrulanmış bir sözleşme yok.' if kind_for(app) == 'extension' else
                          'Bu işlemde doğrulanmış Windows GitHub Release adayı üretilmedi; '
                          'uygulamaya özel dağıtım biçimi ayrı değerlendirilmelidir.')
                report = blocked_report(
                    app, expected_version, reason)
            else:
                report = assess_candidate(
                    app, destination,
                    {**final_output_evidence,
                     'output_root': str(Path(output or default_output(app)).expanduser().resolve())},
                    source_evidence, build_command=next(
                        (command for title, command in stage_plan
                         if title == 'Yerel test paketini oluştur'), []),
                    test_runs=test_runs, signing_evidence=signing,
                    local_source=bool(local_source))
        except Exception as exc:
            report = blocked_report(app, expected_version,
                                    'Yayın kanıtları güvenli biçimde incelenemedi: ' + str(exc))
        emit('AUTO_RELEASE_READINESS=' + json.dumps(
            report, ensure_ascii=True, separators=(',', ':')))
    if package and app in {'izrota', 'e-okul-yardimcisi'}:
        from common_artifact_receipt import create
        from receipt_store import store
        artifact = eligible_test_artifact(app, destination, output or default_output(app))
        info = artifact.stat()
        if original_signature == (info.st_mtime_ns, info.st_size, info.st_ino):
            raise ValueError('Test paketi bu işlemde yenilenmedi; eski çıktı başarı sayılmadı')
        data = create(artifact, app, expected_version or json.loads((Path(destination) / 'manifest.json').read_text(encoding='utf-8'))['version'])
        store(artifact, data)
        emit('PAKET KONUMU: ' + str(Path(output) if output else default_output(app)))
    emit('TAMAMLANDI: Yalnızca yerel kontrol/test paketi. Resmî yayın yapılmadı.')
    return 0


def _retain_failed_workspace(path, owner):
    path = Path(path)
    is_junction = getattr(path, 'is_junction', lambda: False)
    if not path.is_dir() or path.is_symlink() or is_junction():
        raise ValueError('Başarısız çalışma alanı güvenli biçimde korunamıyor')
    _verify_workspace_owner(path, owner)
    retained = path.with_name(path.name + '-failed-' + uuid.uuid4().hex)
    os.replace(path, retained)
    owner['workspace'] = str(resolve_existing(retained))
    marker = retained / WORKSPACE_OWNER_FILE
    try:
        from recovery_storage import write
        write(marker, owner)
    except OSError:
        pass
    return retained


def _cleanup_owned_workspace(path, owner):
    from cleanup_support import checked_rmtree
    root = _verify_workspace_owner(path, owner)
    checked_rmtree(root, owner_check=lambda: _verify_workspace_owner(path, owner))


def main(*, workspace_parent=None):
    parser = argparse.ArgumentParser(description='Tek tuşla yerel kaynak eşitleme ve TEST paketleme')
    parser.add_argument('--app', choices=sorted(REPOSITORIES), required=True)
    parser.add_argument('--destination', required=True)
    parser.add_argument('--fresh-workspace', action='store_true',
                        help='Her çalıştırmada yeni geçici klon oluştur ve bitince temizle')
    parser.add_argument('--output', help='Kalıcı test paketi çıktı klasörü')
    parser.add_argument('--expected-version', default='')
    parser.add_argument('--publisher', help='Önceden onaylanan yayıncı adı')
    parser.add_argument('--playlist-review', action='store_true', help='Geçici Playlist Studio geliştirme dalında Windows Setup adayı dene')
    parser.add_argument('--check-only', action='store_true', help='Paket oluşturmadan kaynakları kontrol et')
    parser.add_argument('--sign-test', action='store_true', help='Doğrulanmış eklenti TEST paketini yerel imzala')
    parser.add_argument('--sign-update', action='store_true',
                        help='Mevcut Windows updater sözleşmesine uygun biçimde imzala ve manifesti doğrula')
    parser.add_argument('--release-review', action='store_true',
                        help='Paket sonrası salt okunur yayın uygunluğu raporu oluştur')
    parser.add_argument('--require-authenticode', action='store_true',
                        help='Ed25519 imzasından önce Authenticode imzasını Windows ile doğrula')
    parser.add_argument('--authenticode-thumbprint', help='Beklenen 40 haneli sertifika SHA-1 parmak izi')
    parser.add_argument('--signing-config', help='Anahtar yolu yapılandırması')
    parser.add_argument('--local-source', help='Kullanıcının yerel proje klasörü (yalnızca kopyalanır)')
    parser.add_argument('--local-entrypoint', help='Kullanıcının seçtiği proje giriş dosyası')
    parser.add_argument('--cancel-file', type=Path, help='Aşama sınırında güvenli durdurma isteği')
    args = parser.parse_args()
    if args.playlist_review:
        parser.error('Dal incelemesi için istediğiniz dalın kaynak klasörünü ortak paketleyicide açın.')
    if args.fresh_workspace:
        temporary = Path(tempfile.mkdtemp(prefix='PaketlemeMerkezi-', dir=workspace_parent))
        try:
            owner = _create_workspace_owner(temporary, args.app)
        except (OSError, ValueError) as exc:
            print('WORKSPACE_CLEANUP=failed; workspace path: ' + str(temporary)
                  + '; sahiplik kaydı oluşturulamadı: ' + str(exc))
            return 1
        destination = temporary / args.app
        try:
            result = execute(args.app, destination, args.expected_version, not args.check_only,
                             sign_test=args.sign_test, signing_config=args.signing_config,
                             output=args.output, playlist_review=args.playlist_review,
                             publisher=args.publisher, local_source=args.local_source,
                             local_entrypoint=args.local_entrypoint, sign_update=args.sign_update,
                             release_review=args.release_review,
                             authenticode='required' if args.require_authenticode else 'not-required',
                             authenticode_thumbprint=args.authenticode_thumbprint,
                             cancelled=(lambda: args.cancel_file.exists()) if args.cancel_file else None)
        except BaseException:
            try:
                retained = _retain_failed_workspace(temporary, owner)
                print('Başarısız çalışma alanı yeniden deneme için korundu: ' + str(retained))
                print('WORKSPACE_CLEANUP=retained; workspace path: ' + str(retained))
            except (OSError, ValueError) as exc:
                from cleanup_support import report_failure
                report_failure(exc, temporary)
            raise
        if result == 0 and args.cancel_file and args.cancel_file.exists():
            result = 130
        if result != 0:
            try:
                retained = _retain_failed_workspace(temporary, owner)
                print('Başarısız çalışma alanı yeniden deneme için korundu: ' + str(retained))
                print('WORKSPACE_CLEANUP=retained; workspace path: ' + str(retained))
            except (OSError, ValueError) as exc:
                from cleanup_support import report_failure
                report_failure(exc, temporary)
            return result
        try:
            _cleanup_owned_workspace(temporary, owner)
        except (OSError, ValueError) as exc:
            from cleanup_support import report_failure
            report_failure(exc, temporary)
            return 1
        print('WORKSPACE_CLEANUP=completed; owner-verified temporary workspace removed')
        return 0
    return execute(args.app, args.destination, args.expected_version, not args.check_only,
                   sign_test=args.sign_test, signing_config=args.signing_config, output=args.output,
                   playlist_review=args.playlist_review, publisher=args.publisher,
                   local_source=args.local_source, local_entrypoint=args.local_entrypoint,
                   sign_update=args.sign_update, release_review=args.release_review,
                   authenticode='required' if args.require_authenticode else 'not-required',
                   authenticode_thumbprint=args.authenticode_thumbprint,
                   cancelled=(lambda: args.cancel_file.exists()) if args.cancel_file else None)


if __name__ == '__main__':
    raise SystemExit(main())
