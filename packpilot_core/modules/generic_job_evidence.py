"""Generic builders use the common owned ledger without receiving release rights."""
from contextvars import ContextVar
import copy
import hashlib
import json
import re
from pathlib import Path
import shutil
from zipfile import ZipFile

from build_receipt import sha256
from common_job_workspace import create, validate, record, state
from local_source_prepare import copy_project, _file_manifest, _source_fingerprint
from recovery_storage import read, write

ACTIVE = ContextVar('generic_managed_evidence', default=None)


def validate_source_test_transform(original_files, prepared_files, authorized_installers=()):
    """Accept only source-owned Inno recipe edits, never code/test changes.

    The complete original manifest is pinned by the previously verified test
    receipt. All files in the prepared build snapshot must still be present,
    with identical hashes except an explicitly discovered .iss recipe.
    """
    if not isinstance(original_files, dict) or not isinstance(prepared_files, dict):
        raise ValueError('Test kanıtı için kaynak manifesti eksik.')
    allowed = set(authorized_installers or ())
    if any(not isinstance(path, str) or not path.lower().endswith('.iss')
           or path not in original_files for path in allowed):
        raise ValueError('Test sonrası yalnızca keşfedilmiş Inno Setup tarifi değiştirilebilir.')
    if set(original_files) != set(prepared_files):
        raise ValueError('Test sonrası kaynak dosyaları eklendi veya silindi.')
    changed = {path for path in original_files if original_files[path] != prepared_files[path]}
    if not changed.issubset(allowed):
        raise ValueError('Test sonrası uygulama kodu veya test tarifi değişmiş; yeni test gerekli.')
    return sorted(changed)


def _validate_checks(checks, inputs):
    if not isinstance(checks, list) or not checks:
        raise ValueError('Yürütülmüş test denetimleri gerekli')
    for check in checks:
        if not isinstance(check, dict):
            raise ValueError('Test denetimi geçersiz')
        if check.get('kind') == 'profile-recipe':
            result = check.get('result', {})
            fingerprints = result.get('fingerprints')
            if (type(result.get('command_count')) is not int or result['command_count'] < 1
                    or not isinstance(fingerprints, dict) or not fingerprints
                    or any(inputs.get(name, {}).get('sha256') != digest for name, digest in fingerprints.items())):
                raise ValueError('Test tarifinin kaynak parmak izleri doğrulanamadı')
        elif check.get('kind') == 'source-test-reuse':
            proof = check.get('receipt', {})
            checksum = proof.get('checksum_sha256')
            payload = {key: value for key, value in proof.items() if key != 'checksum_sha256'}
            from project_test_receipts import _digest
            transformation = check.get('source_transform')
            if transformation is None:
                baseline_matches = proof.get('inputs', {}).get('source_sha256') == _source_fingerprint(inputs)
            else:
                baseline = transformation.get('original_files') if isinstance(transformation, dict) else None
                permitted = transformation.get('authorized_installers') if isinstance(transformation, dict) else None
                if not isinstance(baseline, dict) or not isinstance(permitted, list):
                    raise ValueError('Kaynak dönüşüm kanıtı eksik veya geçersiz.')
                validate_source_test_transform(baseline, inputs, permitted)
                baseline_matches = proof.get('inputs', {}).get('source_sha256') == _source_fingerprint(baseline)
            if (checksum != _digest(payload) or proof.get('passed') is not True
                    or not baseline_matches or proof.get('inputs', {}).get('schema') != 1):
                raise ValueError('Yeniden kullanılan test kanıtı kaynakla eşleşmiyor')
        elif check.get('kind') == 'compiled-behavior':
            result = check.get('result', {})
            if (result.get('passed') is not True or type(result.get('case_count')) is not int
                    or result['case_count'] < 1
                    or not isinstance(result.get('observations'), list)
                    or len(result['observations']) != result['case_count']
                    or result.get('contract_sha256') != inputs.get('pilotage-executable-tests.json', {}).get('sha256')
                    or not re.fullmatch(r'[0-9a-f]{64}', str(result.get('application_sha256', '')))):
                raise ValueError('Derlenmiş davranış testi sözleşmesi doğrulanamadı')
        else:
            command = check.get('command')
            if (type(check.get('exit_code')) is not int or check['exit_code'] != 0
                    or not isinstance(command, list) or not command
                    or not all(isinstance(item, str) for item in command)
                    or check.get('kind') not in {'pytest', 'doctest', 'generated-unittest', 'inferred-qt-window'}):
                raise ValueError('Başarılı test komutu kanıtı doğrulanamadı')


def _verify_artifact(artifact, receipt, identity, version):
    from local_source_prepare import _path_has_link_component
    from build_receipt import verify_windows_pe
    artifact = Path(artifact)
    if _path_has_link_component(artifact) or not artifact.is_file():
        raise ValueError('Paket yolu normal bir dosya olmalı')
    delivery = receipt.get('delivery')
    if (not isinstance(delivery, dict) or not identity.get('app_id')
            or delivery.get('app_id') != identity['app_id'] or delivery.get('name') != identity.get('name')
            or delivery.get('version') != version or delivery.get('format') not in {'setup', 'portable', 'archive'}):
        raise ValueError('Paket uygulama kimliği veya teslim biçimi değişmiş')
    if artifact.suffix.lower() == '.exe':
        verify_windows_pe(artifact)
    elif artifact.suffix.lower() == '.zip':
        with ZipFile(artifact) as archive:
            if archive.testzip() is not None:
                raise ValueError('Paket ZIP bütünlüğü doğrulanamadı')
    else:
        raise ValueError('Paket dosyası desteklenen EXE veya ZIP biçiminde değil')


def begin(jobs, source, version, technology, identity, *, emit=print, lease_stack=None):
    job = create(jobs, 'generic-project', version)
    if lease_stack is not None:
        from job_lock import locked
        lease_stack.enter_context(locked(job, operation='generic-build:source'))
    # Copy only to the empty directory made by the common job owner protocol.
    (job / 'source').rmdir()
    copy_project(source, job / 'source')
    files, _ = _file_manifest(job / 'source')
    digest = _source_fingerprint(files)
    write(job / 'generic-inputs.json', {'schema': 1, 'files': files, 'source_sha256': digest,
        'technology': technology, 'identity': identity}, exclusive=True)
    record(job, 'source', {'kind': 'generic-snapshot', 'source_sha256': digest,
                           'inputs_sha256': sha256(job / 'generic-inputs.json'),
                           'app_id': identity.get('app_id'), 'technology': technology})
    if lease_stack is not None:
        from packpilot_core.managed_lease import advance_generic_phase
        advance_generic_phase(job, 'generic-build:test')
    emit('GENERIC_JOB_CREATED=' + str(job))
    return {'job': job, 'source': Path(source), 'files': files, 'sha256': digest,
            'technology': technology, 'checks': [], 'leased': lease_stack is not None}


def record_controlled_signing_key_binding(source, before_bytes):
    """Authorize one audited *public-key-only* change in the disposable build tree.

    The managed job snapshot and source/test receipt remain pinned to their
    original hashes. This is not a blanket exclusion for release-config.json.
    """
    context = ACTIVE.get()
    if context is None:
        return
    source = Path(source)
    if source.resolve() != Path(context['source']).resolve():
        raise ValueError('İmza anahtarı değişikliği aktif kaynakla eşleşmiyor')
    name = 'release-config.json'
    original = context.get('controlled_config', {}).get(name, context['files'].get(name))
    if original is None or not isinstance(before_bytes, bytes):
        raise ValueError('Onaylı yayın yapılandırmasının kaynak kanıtı eksik')
    if (hashlib.sha256(before_bytes).hexdigest() != original['sha256']
            or len(before_bytes) != original['size']):
        raise ValueError('Yayın yapılandırması anahtar aktarımından önce değişmiş')
    from local_source_prepare import _path_has_link_component
    cfg = source / name
    if _path_has_link_component(cfg) or not cfg.is_file():
        raise ValueError('Yayın yapılandırma yolu güvenli değil')
    after_bytes = cfg.read_bytes()
    if len(after_bytes) > 128 * 1024:
        raise ValueError('Yayın yapılandırması boyut sınırını aşıyor')
    try:
        before = json.loads(before_bytes.decode('utf-8-sig'))
        after = json.loads(after_bytes.decode('utf-8-sig'))
    except (UnicodeError, ValueError) as exc:
        raise ValueError('Yayın yapılandırması JSON olarak doğrulanamadı') from exc
    if not isinstance(before, dict) or not isinstance(after, dict):
        raise ValueError('Yayın yapılandırması nesne olmalı')
    original_key = before.get('signing_public_key')
    bound_key = after.get('signing_public_key')
    if ('signing_public_key' not in before
            or not isinstance(bound_key, str)
            or re.fullmatch(r'[0-9a-f]{64}', bound_key) is None
            or bound_key == '0' * 64
            or (isinstance(original_key, str)
                and re.fullmatch(r'[0-9a-fA-F]{64}', original_key)
                and original_key != '0' * 64)
            or {k: v for k, v in before.items() if k != 'signing_public_key'}
                != {k: v for k, v in after.items() if k != 'signing_public_key'}):
        raise ValueError('Yalnızca boş Ed25519 açık anahtarının doldurulması onaylı')
    transformed = {'sha256': hashlib.sha256(after_bytes).hexdigest(), 'size': len(after_bytes)}
    if transformed == original or context.get('controlled_signing_bound'):
        raise ValueError('Yayın yapılandırması dönüşümü tekrarlı veya boş')
    context['controlled_config'] = {name: transformed}
    context['controlled_signing_bound'] = True
    print('CONTROLLED_SOURCE_CONFIG_BOUND=' + json.dumps({'path': name,
          'before_sha256': original['sha256'], 'after_sha256': transformed['sha256'],
          'scope': 'ed25519-public-key-only'}), flush=True)



def record_controlled_repository_binding(source, before_bytes, target):
    """Permit precisely the two public repository fields; preserve all other inputs."""
    from release_config_binding import decode, read_bytes, digest, target_fields, NAME_OF_CONFIG
    context = ACTIVE.get()
    if context is None:
        return
    source = Path(source)
    name = NAME_OF_CONFIG
    if source.resolve() != Path(context['source']).resolve():
        raise ValueError('Yayın deposu aktarımı aktif kaynakla eşleşmiyor')
    expected = context.get('controlled_config', {}).get(name, context['files'].get(name))
    if expected is None or digest(before_bytes) != expected or context.get('controlled_repository_bound'):
        raise ValueError('Yayın yapılandırması depo aktarımından önce değişmiş veya tekrarlı')
    before = decode(before_bytes)
    after_raw = read_bytes(source / name)
    if decode(after_raw) != {**before, **target_fields(target)}:
        raise ValueError('Yalnızca doğrulanmış yayın deposu alanları değiştirilebilir')
    context['controlled_config'] = {name: digest(after_raw)}
    context['controlled_repository_bound'] = True
    print('CONTROLLED_SOURCE_REPOSITORY_BOUND=' + json.dumps({
        'path': name, 'before_sha256': expected['sha256'],
        'after_sha256': digest(after_raw)['sha256'], **target_fields(target)}), flush=True)


def record_build_generated_changes(context):
    """Pin build-tool rewrites to a completed, verified source recipe.

    Treat existing PyInstaller .spec recipe rewrites as *derived build inputs*,
    not silent edits to the immutable managed source snapshot. Other existing
    source files stay immutable, including JSON, scripts, dependencies and tests.
    The bytes and their checksums are recorded for final rechecks.
    """
    if context.get('technology') != 'source-windows-setup' or context.get('controlled_generated'):
        return
    actual, _ = _file_manifest(context['source'])
    original = context['files']
    controlled = context.get('controlled_config', {})
    allowed = {}
    for name, before in original.items():
        after = actual.get(name)
        if after == controlled.get(name, before):
            continue
        rel = Path(name)
        if (rel.suffix.lower() != '.spec' or not after or
                rel.is_absolute() or '..' in rel.parts):
            raise ValueError('Proje girdisi test/derleme sırasında değişti: ' + name)
        spec = Path(context['source']) / rel
        from local_source_prepare import _path_has_link_component
        if _path_has_link_component(spec) or not spec.is_file() or spec.stat().st_size > 256 * 1024:
            raise ValueError('Derleme tarifinin oluşturduğu dosya güvenli değil: ' + name)
        try:
            content = spec.read_text(encoding='utf-8-sig')
        except (OSError, UnicodeError) as exc:
            raise ValueError('PyInstaller çıktı tarifi okunamadı: ' + name) from exc
        # PyInstaller-generated specs have an identifiable source header and
        # two essential build declarations. Do not trust arbitrary .spec edits.
        if (not content.lstrip().startswith('# -*- mode: python') or
                'Analysis(' not in content or 'EXE(' not in content):
            raise ValueError('PyInstaller çıktısı olduğu doğrulanamayan kaynak değişikliği: ' + name)
        allowed[name] = after
    if allowed:
        context['controlled_generated'] = allowed
        print('CONTROLLED_BUILD_GENERATED=' + json.dumps({
            'scope': 'completed-source-recipe-pyinstaller-spec',
            'files': {name: {'before_sha256': original[name]['sha256'],
                             'after_sha256': value['sha256']}
                      for name, value in allowed.items()}}, ensure_ascii=False), flush=True)
    recheck_inputs(context)


def recheck_inputs(context):
    actual, _ = _file_manifest(context['source'])
    original = context['files']
    controlled = {**context.get('controlled_config', {}),
                  **context.get('controlled_generated', {})}
    for name, fingerprint in original.items():
        if actual.get(name) != controlled.get(name, fingerprint):
            raise ValueError('Proje girdisi test/derleme sırasında değişti: ' + name)
    from build_write_policy import check_new_outputs
    check_new_outputs(context['source'], actual, original, context['technology'],
                      generated_files=context.get('generated_files', ()),
                      expected_artifact=context.get('expected_artifact'))


def expect_next_type_declarations():
    context = ACTIVE.get()
    if context is not None:
        context.setdefault('generated_files', set()).add('next-env.d.ts')


def command_passed(kind, command):
    context = ACTIVE.get()
    if context is None:
        return
    recheck_inputs(context)
    context['checks'].append({'kind': kind, 'command': list(map(str, command)), 'exit_code': 0})


def profile_passed(result):
    context = ACTIVE.get()
    if context is None:
        return
    if type(result.get('command_count')) is not int or result['command_count'] < 1:
        raise ValueError('Test komutlarının yürütme kanıtı eksik')
    recheck_inputs(context)
    context['checks'].append({'kind': 'profile-recipe', 'result': copy.deepcopy(result)})


def reused_test_passed(receipt, *, baseline_files=None, authorized_installers=()):
    """Attach an original-source receipt with an audited private recipe edit."""
    context = ACTIVE.get()
    if context is None:
        return
    recheck_inputs(context)
    baseline = baseline_files if baseline_files is not None else context['files']
    permitted = list(authorized_installers)
    validate_source_test_transform(baseline, context['files'], permitted)
    if (receipt.get('passed') is not True or
            receipt.get('inputs', {}).get('source_sha256') != _source_fingerprint(baseline)):
        raise ValueError('Önceki test kanıtı bu kaynakla eşleşmiyor')
    check = {'kind': 'source-test-reuse', 'receipt': copy.deepcopy(receipt)}
    if baseline != context['files']:
        check['source_transform'] = {
            'original_files': copy.deepcopy(baseline),
            'authorized_installers': permitted,
        }
    context['checks'].append(check)


def compiled_passed(result):
    context = ACTIVE.get()
    if context is None:
        return
    if result.get('passed') is not True or type(result.get('case_count')) is not int or result['case_count'] < 1:
        raise ValueError('Derlenmiş uygulama test kanıtı eksik')
    recheck_inputs(context)
    context['checks'].append({'kind': 'compiled-behavior', 'result': copy.deepcopy(result)})


def _portable_entry(artifact, proof):
    # Derive the root from the actual EXE, never from an absolute receipt path.
    from portable_exe_support import verify_portable_distribution
    if not isinstance(proof, dict):
        raise ValueError('Taşınabilir dağıtım kanıtı eksik.')
    entry = proof.get('entry')
    if not isinstance(entry, str) or not entry or any(p in ('', '.', '..') for p in entry.split('/')) or '\\' in entry or ':' in entry:
        raise ValueError('Taşınabilir ana EXE göreli yolu eksik veya geçersiz; yeni derleme gerekli.')
    artifact = Path(artifact).absolute()
    parts = entry.split('/')
    if tuple(artifact.parts[-len(parts):]) != tuple(parts):
        raise ValueError('Taşınabilir ana EXE yolu eşleşmiyor.')
    root = artifact.parents[len(parts)-1]
    rows = verify_portable_distribution(root, artifact, proof)
    return root, entry, rows


def _copy_portable_output(job, artifact, proof):
    from path_safety import reject_reparse_path
    from portable_exe_support import verify_portable_distribution
    root, entry, rows = _portable_entry(artifact, proof)
    target_root = job / 'output'
    if any(target_root.iterdir()):
        raise ValueError('Yönetilen dağıtım hedefi boş olmalı.')
    for row in rows:
        rel = row['path']
        src = reject_reparse_path(root / rel)
        dest = reject_reparse_path(target_root / rel, allow_missing=True)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with src.open('rb') as incoming, dest.open('xb') as outgoing:
            shutil.copyfileobj(incoming, outgoing)
    target = target_root / entry
    verify_portable_distribution(target_root, target, proof)
    verify_portable_distribution(root, artifact, proof)
    return target, entry


def finish(context, artifact, receipt, *, tested):
    recheck_inputs(context)
    job, owner = validate(context['job'], app='generic-project')
    if receipt.get('source_sha256') != context['sha256'] or receipt.get('version') != owner['version']:
        raise ValueError('Genel paket kaydı farklı kaynak veya sürüme ait')
    artifact = Path(artifact)
    if artifact.name != receipt.get('artifact') or sha256(artifact) != receipt.get('sha256'):
        raise ValueError('Genel paket dosyası kanıtla uyuşmuyor')
    inputs = _bound_inputs(job, state(job)['steps'])
    if inputs['technology'] != context['technology']:
        raise ValueError('İş teknolojisi veya kimliği değişti')
    _verify_artifact(artifact, receipt, inputs['identity'], owner['version'])
    # A boolean or log line alone can never earn the test stage.
    if tested is True and context['checks']:
        _validate_checks(context['checks'], context['files'])
        report = {'schema': 1, 'source_sha256': context['sha256'],
                  'checks': context['checks'], 'report_kind': 'executed-checks-not-installation'}
        write(job / 'generic-tests.json', report, exclusive=True)
        record(job, 'test', {'source_sha256': context['sha256'], 'report': 'generic-tests.json',
                            'sha256': sha256(job / 'generic-tests.json'), 'checks': len(context['checks'])})
    if context.get('leased'):
        from packpilot_core.managed_lease import advance_generic_phase
        advance_generic_phase(job, 'generic-build:package')
    portable = receipt.get('portable_delivery')
    if portable is not None:
        if receipt['delivery']['format'] != 'portable':
            raise ValueError('Taşınabilir dağıtım biçimi uyuşmuyor.')
        target, entry = _copy_portable_output(job, artifact, portable)
    else:
        if receipt.get('delivery_mode') == 'portable_exe':
            raise ValueError('Taşınabilir dağıtım kanıtı eksik.')
        entry = artifact.name
        target = job / 'output' / artifact.name
        with artifact.open('rb') as incoming, target.open('xb') as outgoing:
            shutil.copyfileobj(incoming, outgoing)
    if sha256(target) != receipt['sha256']:
        raise ValueError('Yönetilen işteki paket kopyası doğrulanamadı')
    write(job / 'generic-build.json', receipt, exclusive=True)
    record(job, 'build', {'artifact': target.name, 'receipt': 'generic-build.json',
                          'receipt_sha256': sha256(job / 'generic-build.json'),
                          'source_sha256': context['sha256'], 'release_eligible': False,
                          **({'portable_entry': entry} if portable is not None else {})})
    return job


def _bound_inputs(job, steps):
    from managed_job_evidence import regular_child
    source = steps.get('source', {})
    path = regular_child(job, 'generic-inputs.json')
    raw = path.read_bytes()
    inputs = json.loads(raw.decode('utf-8-sig'))
    if (not isinstance(inputs, dict) or inputs.get('schema') != 1
            or not isinstance(inputs.get('identity'), dict)
            or source.get('inputs_sha256') != hashlib.sha256(raw).hexdigest()
            or source.get('app_id') != inputs['identity'].get('app_id')
            or source.get('technology') != inputs.get('technology')):
        raise ValueError('Genel girdi kanıtı eksik veya değişmiş. Kaynağı yeniden hazırlayın.')
    return inputs


def inspect_job(job):
    from managed_job_evidence import regular_child
    job, owner = validate(job, app='generic-project')
    verified, issues = [], []
    steps = state(job)['steps']
    result = {'app': owner['app'], 'version': owner['version'], 'path': str(job),
        'recorded_steps': tuple(steps), 'verified_steps': verified, 'issues': issues,
        'remote_verification_required': False, 'release_eligible': False}
    try:
        inputs = _bound_inputs(job, steps)
        actual, _ = _file_manifest(job / 'source')
        digest = _source_fingerprint(actual)
        if (actual != inputs.get('files') or digest != inputs.get('source_sha256')
                or steps.get('source', {}).get('source_sha256') != digest):
            raise ValueError('Genel işin kaynak kopyası değişmiş')
        verified.append('source')
        test = steps.get('test')
        if test:
            report = regular_child(job, test.get('report'))
            data = read(report)
            if (test.get('report') != 'generic-tests.json' or test.get('source_sha256') != digest
                    or data.get('schema') != 1 or data.get('report_kind') != 'executed-checks-not-installation'
                    or sha256(report) != test.get('sha256') or data.get('source_sha256') != digest):
                raise ValueError('Genel test raporu kaynağa bağlı değil veya değişmiş')
            checks = data.get('checks')
            if (not isinstance(checks, list) or not checks or type(test.get('checks')) is not int
                    or test['checks'] != len(checks)):
                raise ValueError('Genel test yürütme kanıtları eksik')
            _validate_checks(checks, actual)
            verified.append('test')
        build = steps.get('build')
        if build:
            record_file = regular_child(job, build.get('receipt'))
            receipt = read(record_file)
            portable = receipt.get('portable_delivery')
            if portable is not None:
                if not isinstance(portable, dict) or not build.get('portable_entry') or build['portable_entry'] != portable.get('entry'):
                    raise ValueError('Tam taşınabilir dağıtım kanıtı eksik; yeni derleme gerekli.')
                artifact = regular_child(job / 'output', build['portable_entry'])
                from portable_exe_support import verify_portable_distribution
                verify_portable_distribution(job / 'output', artifact, portable)
            else:
                if receipt.get('delivery_mode') == 'portable_exe':
                    raise ValueError('Taşınabilir dağıtım kanıtı eksik.')
                artifact = regular_child(job / 'output', build.get('artifact'))
            if (build.get('receipt') != 'generic-build.json' or build.get('source_sha256') != digest
                    or build.get('release_eligible') is not False
                    or sha256(record_file) != build.get('receipt_sha256')
                    or receipt.get('schema') != 2 or receipt.get('source_sha256') != digest
                    or receipt.get('version') != owner['version']
                    or receipt.get('artifact') != artifact.name or build.get('artifact') != artifact.name
                    or sha256(artifact) != receipt.get('sha256')):
                raise ValueError('Genel derleme kanıtı kaynak/paket ile uyuşmuyor')
            _verify_artifact(artifact, receipt, inputs['identity'], owner['version'])
            if receipt.get('release_config_binding') is not None:
                from release_config_binding import effective_config
                effective_config(job / 'source', receipt['release_config_binding'])
            verified.append('build')
        if any(step in steps for step in ('sign', 'draft', 'publish', 'remote_verify')):
            issues.append('Genel adayda imza veya yayın yetkisi yok')
    except (OSError, ValueError, KeyError, TypeError) as exc:
        issues.append(str(exc))
    return result


def verify_delivery(artifact, receipt, *, required=False):
    """Reopen durable evidence at GUI completion; worker messages grant no rights."""
    selected = receipt.get('managed_job')
    if not selected:
        if required:
            raise ValueError('Otomatik paketin ortak iş kaydı eksik')
        return None
    original = Path(selected)
    if not original.exists():
        replacement = Path.home() / '.package-pilotage' / 'Jobs' / original.name
        if not replacement.exists():
            raise ValueError('Derleme iş klasörü bulunamadı: ' + original.name
                             + '. Setup ile birlikte iş klasörünü ve sahiplik kaydını geri yükleyin.')
        selected = replacement
    job, _ = validate(selected, app='generic-project')
    from packpilot_core.services.job_review import reviewed_job_snapshot
    with reviewed_job_snapshot(job, app='generic-project', version=receipt.get('version')) as inspected:
        if inspected['operation_status']['marker_present']:
            raise ValueError('Genel paket işi kullanımda veya kesilmiş; önce işlem kilidini inceleyin')
        if (inspected['issues'] or 'build' not in inspected['verified_steps']
                or (receipt.get('tests_passed') is True and 'test' not in inspected['verified_steps'])):
            raise ValueError('Ortak işin derleme kanıtı yeniden doğrulanamadı')
        built = state(job)['steps']['build']
        from managed_job_evidence import regular_child
        stored_path = regular_child(job, 'generic-build.json')
        if sha256(stored_path) != built.get('receipt_sha256'):
            raise ValueError('Teslim sırasında derleme kaydı değişti')
        stored = read(stored_path)
        from path_safety import reject_reparse_path
        actual = reject_reparse_path(Path(artifact).absolute())
        if not actual.is_file() or actual.stat().st_nlink != 1:
            raise ValueError('Teslim dosyası normal, tek bağlantılı dosya olmalı')
        if (Path(artifact).name != built['artifact']
                or sha256(artifact) != stored['sha256']
                or any(receipt.get(key) != stored.get(key)
                       for key in ('artifact', 'sha256', 'source_sha256', 'version', 'delivery', 'tests_passed', 'release_config_binding', 'portable_delivery', 'delivery_mode'))):
            raise ValueError('Teslim dosyası ortak işin kaynak/paket kaydıyla eşleşmiyor')
        if stored.get('portable_delivery') is not None:
            _portable_entry(artifact, stored['portable_delivery'])
        return job
