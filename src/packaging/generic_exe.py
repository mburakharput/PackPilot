"""Build an unsigned Windows candidate from an explicitly approved source."""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import stat
import zipfile
import subprocess
import sys
from contextlib import contextmanager, ExitStack
from contextvars import ContextVar

_CANCELLED = ContextVar("packaging_cancelled", default=None)
_RECOVERY_JOB = ContextVar("packpilot_recovery_job", default=None)
_RECOVERY_ARTIFACT = ContextVar("packpilot_recovery_artifact", default=None)
_RECOVERY_PLAN = ContextVar("packpilot_recovery_plan", default=None)
_RECOVERY_LEASES = ContextVar("packpilot_recovery_leases", default=None)
from uuid import uuid4

from build_receipt import sha256, verify_windows_pe
from archive_source import is_source_archive, convert_to_zip
from local_source_prepare import (PROJECT_MARKERS, copy_project, project_root_for_entry,
                                  _file_manifest, _path_has_link_component, _source_fingerprint)
from path_safety import resolve_existing
from recovery_storage import write

from packpilot_core.services.source_archive_service import (
    REPO, repository, checked_file, choose_entry, is_reserved,
    validate_zip_inventory, unpack_project, package_name,
    zip_project_entries, preview_project_type, suggest_package_name,
)


def run(command, cwd, **kwargs):
    from operation_control import checkpoint
    checkpoint('Yerel komut öncesi', cancelled=_CANCELLED.get())
    timeout = kwargs.pop('timeout', 3600)
    kwargs['env'] = {**kwargs.get('env', os.environ),
                     'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8'}
    from process_tree import run_owned_command
    return run_owned_command(command, cwd=cwd, check=True, timeout=timeout,
                             cancelled=_CANCELLED.get(), **kwargs)


def run_source_windows_recipe(command, cwd, **kwargs):
    """Stream source-owned compiler output with bounded failure diagnostics."""
    from collections import deque
    from operation_control import checkpoint
    from process_tree import run_owned_command_streaming
    checkpoint('Kaynak Windows derlemesi öncesi', cancelled=_CANCELLED.get())
    timeout = kwargs.pop('timeout', 3600)
    environment = {**kwargs.pop('env', os.environ),
                   'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8'}
    lines = deque(maxlen=120)
    try:
        return run_owned_command_streaming(
            command, cwd=cwd, env=environment, timeout=timeout,
            cancelled=_CANCELLED.get(), on_line=lines.append, **kwargs)
    except subprocess.CalledProcessError as error:
        error.packpilot_lines = tuple(lines)
        raise


def verified_build_work(phase, offset, share, label):
    """Count only completed, observable work in the current build stage.

    These segments are bounded, ordered estimates; they are never a claim that
    an external compiler has reported its internal percentage.
    """
    from packaging_contract import emit_progress
    print('BUILD_WORK_STEP=' + json.dumps({'phase': phase, 'label': label},
                                          ensure_ascii=False), flush=True)
    return emit_progress(phase, 1, 1, 'steps',
                         work_offset=offset, work_share=share)


# PyInstaller 5/6 logs a milestone only after its corresponding archive is
# finished. Never count "Building ..." or "Analyzing ..." start messages.
_PYINSTALLER_MILESTONES = (
    ('analysis', re.compile(r'\bBuilding Analysis\b.*\bcompleted successfully\b', re.I),
     'python-analysis-complete', .15, .20, 'PyInstaller modül analizi tamamlandı'),
    ('pyz', re.compile(r'\bBuilding PYZ\b.*\bcompleted successfully\b', re.I),
     'python-pyz-complete', .35, .10, 'Python modül arşivi oluşturuldu'),
    ('pkg', re.compile(r'\bBuilding PKG\b.*\bcompleted successfully\b', re.I),
     'python-pkg-complete', .45, .12, 'Uygulama paket arşivi oluşturuldu'),
)


class PyInstallerMilestones:
    """Emit idempotent, ordered evidence; do not infer missing milestones."""
    def __init__(self):
        self.completed = set()

    def accept(self, line):
        for name, pattern, phase, offset, share, label in _PYINSTALLER_MILESTONES:
            if name not in self.completed and pattern.search(line):
                self.completed.add(name)
                verified_build_work(phase, offset, share, label)
                return name
        return None


def check_cancel(args):
    if args.cancel_file and args.cancel_file.exists():
        raise InterruptedError('İşlem aşama sonunda durduruldu.')
    from operation_control import checkpoint
    checkpoint('Paketleme aşama sınırı', cancelled=_CANCELLED.get())


def resolve_project_sdk_environment(source, environment, *, selection_file=None, resolver=None):
    """Bind validated project SDK selections to this isolated build process only."""
    if resolver is None:
        from packpilot_core.services.sdk_requirements import resolve_project_toolchains
        resolver = resolve_project_toolchains
    result = resolver(source, environment, selection_file=selection_file)
    rows = result.get('requirements', [])
    if rows:
        print('PROJECT_SDK_REQUIREMENTS=' + json.dumps(rows, ensure_ascii=False), flush=True)
        print('PROJECT_SDK_SELECTION=' + json.dumps(result.get('selected', {}), ensure_ascii=False), flush=True)
    if not result.get('ready', False):
        failures = result.get('failures') or rows
        details = '; '.join(f"{row.get('tool')}: {row.get('detail', row.get('status', 'doğrulanamadı'))}"
                            for row in failures)
        raise ValueError('Projenin beyan ettiği SDK gereksinimleri doğrulanamadı: ' + details)
    return result.get('environment', dict(environment)), result



def new_directory(parent, prefix, *, token_len=8):
    """Create a unique short workspace directory to avoid Windows MAX_PATH (LNK1104) overflows."""
    for _ in range(16):
        path = parent / (prefix + uuid4().hex[:token_len])
        try:
            path.mkdir()
            return path
        except FileExistsError:
            continue
    path = parent / (prefix + uuid4().hex)
    path.mkdir()
    return path


@contextmanager
def workspace(output, *, status=None):
    from owned_workspace import register, cleanup, failure
    from packaging_contract import emit_progress
    path = new_directory(output, 'pp-')
    owner = register(path)
    job_token = _RECOVERY_JOB.set(None)
    artifact_token = _RECOVERY_ARTIFACT.set(None)
    plan_token = _RECOVERY_PLAN.set(None)
    try:
        yield path
    except BaseException:
        job, candidate = _RECOVERY_JOB.get(), _RECOVERY_ARTIFACT.get()
        if job is not None and (candidate is not None or _RECOVERY_PLAN.get() is not None):
            try:
                from artifact_recovery import recover, recover_planned_outputs
                if candidate is not None:
                    saved = recover(candidate, job, stage='post-build-validation')
                else:
                    planned = _RECOVERY_PLAN.get()
                    saved = recover_planned_outputs(path, job, engine=planned['engine'],
                                                    output_kind=planned['output_kind'])
            except (OSError, ValueError) as error:
                print('BUILD_RECOVERY_NOT_AVAILABLE=' + str(error)[:200], flush=True)
            else:
                print('BUILD_RECOVERY_PRESERVED=' + str(saved) +
                      ' (hata kanıtı; yayınlanabilir değil)', flush=True)
        raise
    finally:
        _RECOVERY_JOB.reset(job_token)
        _RECOVERY_ARTIFACT.reset(artifact_token)
        _RECOVERY_PLAN.reset(plan_token)
        emit_progress('cleanup', 0, 1, 'workspaces')
        try:
            cleanup(path, output, owner)
        except (OSError, ValueError) as exc:
            detail = failure(exc, path)
            if status is not None:
                status.update(detail)
            print('WORKSPACE_CLEANUP=failed;workspace path: ' + str(path)
                  + ';code=' + str(detail['code']) + ';reason=' + detail['reason'], flush=True)
            print('WORKSPACE_CLEANUP_DETAIL=' + json.dumps(detail, ensure_ascii=True), flush=True)
        else:
            if status is not None:
                status.update(status='completed', path=str(path))
            emit_progress('cleanup', 1, 1, 'workspaces')
            print('WORKSPACE_CLEANUP=completed', flush=True)



def build(args):
    from generic_job_evidence import ACTIVE
    evidence_token = ACTIVE.set(None)
    token = _CANCELLED.set(lambda: bool(args.cancel_file and args.cancel_file.exists()))
    try:
        with ExitStack() as leases:
            lease_token = _RECOVERY_LEASES.set(leases)
            try:
                return _build(args)
            finally:
                _RECOVERY_LEASES.reset(lease_token)
    finally:
        _CANCELLED.reset(token)
        ACTIVE.reset(evidence_token)


def _build(args):
    if os.name != 'nt':
        raise ValueError('Bu paketleme akışı için Windows gerekli.')
    if not args.authorized:
        raise ValueError('Kaynak kodunu çalıştırmadan önce açık onay gerekli.')
    args.name = package_name(args.name or 'Proje testleri')
    if ((args.output and _path_has_link_component(args.output))
            or (args.source and _path_has_link_component(args.source))):
        raise ValueError('Kaynak ve çıktı yolları bağlantı içeremez.')
    test_only = getattr(args, 'test_only', False)
    inspect_only = getattr(args, 'inspect_only', False)
    portable_exe_mode = getattr(args, 'delivery_mode', 'auto') == 'portable_exe'
    if portable_exe_mode:
        args.package_format = 'portable'
    from package_customization_rules import DEFAULTS, DEFAULT_SETUP_NAME_PATTERN, parse_preferences, validate_settings
    customization = {} if portable_exe_mode else parse_preferences(getattr(args, 'customization_json', None))
    approved_setup = None
    if not portable_exe_mode and getattr(args, 'approved_setup', None):
        from approved_setup import read
        approved, approved_setup = read(args.approved_setup, args.approved_setup_sha256)
        if (approved['name'], approved['version'], approved['publisher']) != (args.name, args.version, args.publisher):
            raise ValueError('Paket kimliği onaylanan betikle eşleşmiyor.')
        if approved['output'] and Path(approved['output']).resolve() != Path(args.output).resolve():
            raise ValueError('Çıktı klasörü onaylanan betikle eşleşmiyor.')
        customization = {key: approved[key] for key, default in DEFAULTS.items() if approved[key] != default}
    if args.package_format == 'portable':
        if customization.get('setup_name') == DEFAULT_SETUP_NAME_PATTERN:
            customization = {key: value for key, value in customization.items() if key != 'setup_name'}
        if customization:
            raise ValueError('Taşınabilir çıktı için kurulum özelleştirmeleri desteklenmiyor.')
        approved_setup = None
    elif (customization or approved_setup) and args.package_format == 'auto':
        args.package_format = 'setup'
    output = resolve_existing(args.output) if args.output else None
    if not (test_only or inspect_only) and (output is None or not output.is_dir()):
        raise ValueError('Paket için bir çıktı klasörü seçin.')
    local = resolve_existing(args.source) if args.source else None
    if local is not None and not (local.is_file() or local.is_dir()):
        raise ValueError('Dosya veya klasör seçin.')
    selected_entry = None
    is_zip = bool(local and local.is_file() and is_source_archive(local))
    if local and local.is_file() and not is_zip:
        project = project_root_for_entry(local)
        if local.suffix.lower() != '.py':
            local = project
        elif any((project / marker).exists() for marker in PROJECT_MARKERS):
            selected_entry = local.relative_to(project).as_posix()
            local = project
    if output is not None and local is not None and local.is_dir() and output.is_relative_to(local):
        raise ValueError('Çıktı klasörünü kaynak klasörünün dışında seçin.')
    commit = None
    source_git = {'commit_verified': False, 'commit_sha': None}
    cleanup_status = {}
    # Keep compiler/test paths short even when the final output is deeply nested.
    import tempfile
    work_parent = resolve_existing(tempfile.gettempdir())
    if _path_has_link_component(work_parent):
        raise ValueError('Geçici çalışma alanının üst yolu bağlantı içeremez.')
    with workspace(work_parent, status=cleanup_status) as work:
        source = work / 'source'
        metadata_root = None
        print('[1] Kaynak dosyaları hazırlanıyor.' if portable_exe_mode else '[1] Kaynak dosyaları hazırlanıyor', flush=True)

        def source_progress(message):
            check_cancel(args)
            if not message.startswith('PACKAGING_PROGRESS='):
                from packaging_contract import emit_progress
                emit_progress('source-preparation')
            print(message, flush=True)

        if args.github:
            repo = repository(args.github)
            checkout = work / 'checkout'
            url = 'https://github.com/' + repo + '.git'
            run(['git', '-c', 'core.hooksPath=NUL', '-c', 'protocol.file.allow=never',
                 'clone', '--depth', '1', '--', url, str(checkout)], work)
            commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=checkout, text=True).strip()
            expected_commit = getattr(args, 'expected_commit', None)
            if expected_commit and commit.lower() != expected_commit.lower():
                raise ValueError('GitHub kaynağı ön izlemeden sonra değişti. Kaynağı yeniden kontrol edin.')
            print('GitHub commit doğrulandı: ' + commit, flush=True)
            source_git = {'commit_verified': True, 'commit_sha': commit}
            from project_roots import resolve_project_root
            metadata_root = checkout if getattr(args, 'component', None) is not None else resolve_project_root(checkout)
        elif is_zip:
            metadata_root = unpack_project(local, work)
        elif local.is_file():
            if getattr(args, 'component', None) is not None:
                raise ValueError('Tek kaynak dosyasında uygulama bileşeni seçilemez.')
            source.mkdir()
            shutil.copy2(local, source / local.name)
        else:
            from project_roots import resolve_project_root
            metadata_root = local if getattr(args, 'component', None) is not None else resolve_project_root(local)
        if metadata_root is not None:
            if getattr(args, 'component', None) is not None:
                from source_components import component_directory
                metadata_root = component_directory(metadata_root, args.component)
            copy_project(metadata_root, source, progress=source_progress)
        if not args.github and metadata_root is not None:
            from local_source_prepare import _git_evidence
            source_git = _git_evidence(metadata_root)
            if source_git['commit_verified']:
                commit = source_git['commit_sha']
                print('GitHub commit doğrulandı: ' + commit, flush=True)
        check_cancel(args)
        print('[2] Proje teknolojisi doğrulanıyor.' if portable_exe_mode else '[2] Proje türünü ve yapılandırmayı kontrol et', flush=True)
        from technology_detection import detect_project
        detected = detect_project(source)
        technology = detected['primary']
        if technology == 'unknown' and any(source.glob('*.py')):
            technology = 'python'
        profile = {}
        if (source / 'RELEASE-INFO.json').is_file():
            from source_manifest_readers import local_profile
            from technology_detection import _project_files
            profile = local_profile(source, {p.relative_to(source).as_posix() for p in _project_files(source)})
        from source_windows_recipe import discover as discover_windows_recipe
        # Source-owned recipes take priority over legacy name-bound recipes,
        # including multi-component applications and non-catalog projects.
        # Test-only runs use the same read-only discovery without approving or
        # executing a build script.
        is_portable_mode = getattr(args, 'delivery_mode', 'auto') == 'portable_exe'
        custom_recipe = None
        from project_windows_payload import discover as discover_payload
        rust_payload = None
        if technology == 'rust' and not inspect_only and not test_only:
            from project_windows_payload import discover_rust
            rust_payload = discover_rust(source, getattr(args, 'recipe', None))
            if rust_payload:
                # Native source scripts with declared version support work even
                # when their Inno paths are supplied dynamically via /D and /O.
                custom_recipe = None
        if not rust_payload and (technology != 'rust' or test_only or inspect_only):
            custom_recipe = (discover_windows_recipe(source)
                             if args.package_format in ('setup', 'auto') and not is_portable_mode else None)
        payload_recipe = rust_payload or (discover_payload(source)
                          if not custom_recipe and (technology != 'rust' or test_only or inspect_only)
                          and args.package_format in ('setup', 'auto')
                          and (not profile.get('composite') or (source / 'windows-build.json').is_file()) else None)
        # The expert test receipt belongs to the immutable ORIGINAL source,
        # before private Inno Setup release metadata is rewritten. Capture the
        # full original manifest as well for a checked transformation ledger.
        from local_source_prepare import _file_manifest
        original_source_files, _ = _file_manifest(source)
        original_source_hash = _source_fingerprint(original_source_files)
        if inspect_only:
            from source_manifest_readers import local_profile
            identity_hints = profile or local_profile(source, set(original_source_files))
            print('SOURCE_INSPECTED=' + json.dumps({
                'technology': identity_hints.get('technology') or technology,
                'source_version': identity_hints.get('version', ''),
                'recipe': identity_hints.get('recipe', ''),
                'commit': commit, 'sha256': original_source_hash,
            }, ensure_ascii=False), flush=True)
            return 0
        from project_test_receipts import verified_receipt
        preexisting_test_receipt, preexisting_test_reason = (None, '')
        if not test_only:
            preexisting_test_receipt, preexisting_test_reason = verified_receipt(source)
        # Every composite project must bring its own inspectable Windows recipe.
        # An application name or historical profile can never select a compiler.
        if profile.get('composite') and not (test_only or custom_recipe or payload_recipe):
            raise ValueError(
                'Çok bileşenli proje için uygulamadan bağımsız, doğrulanabilir '
                'bir Windows derleme tarifi bulunamadı. '
                'installer/build-windows.ps1 ve eşleşen Inno Setup tanımını '
                'kontrol edin. Uygulamaya özel eski derleyiciler kullanılmaz.')
        rust_version_changed = False
        from rust_electron_adapter import try_selected as _rust_electron_pair
        if (technology == 'rust' or _rust_electron_pair(source)) and not test_only:
            from rust_release_version import prepare as prepare_rust_version
            from generic_windows_setup import resolve_version
            from rust_windows_adapter import declared_version
            args.version = resolve_version(source, args.version or declared_version(source, getattr(args, 'recipe', None)),
                                           git_root=metadata_root if source_git['commit_verified'] else None)
            args.rust_version_transform = prepare_rust_version(source, args.version, getattr(args, 'recipe', None))
            rust_version_changed = bool(args.rust_version_transform['files'])
        target_version = None
        original_installer = None
        if (custom_recipe or payload_recipe) and getattr(args, 'managed_jobs', None) is None:
            args.managed_jobs = getattr(args, 'source_recipe_jobs', None)
        if custom_recipe:
            technology = 'source-windows-setup'
            # The package form is authoritative for display identity. Use
            # source metadata only if the user did not supply that field.
            args.name = package_name(args.name or custom_recipe['name'])
            args.publisher = args.publisher or custom_recipe['publisher']
            args.version = args.version or custom_recipe['version']
            args.app_id = custom_recipe['app_id'] or getattr(args, 'app_id', '')
            # User-selected release version is authoritative for supported recipes.
            # Resolve before fingerprinting and before running tests or compilers.
            if args.version and not test_only:
                from source_windows_recipe import retarget_release, target_version_argument
                target_version = target_version_argument(source, custom_recipe, args.version)
                if (customization or approved_setup) and target_version is None:
                    original_installer = (custom_recipe, (source / custom_recipe['installer']).read_bytes())
                custom_recipe, args._recipe_version_env = retarget_release(
                    source, custom_recipe, args.version, os.environ)
            if not test_only:
                from source_windows_recipe import retarget_identity
                custom_recipe = retarget_identity(
                    source, custom_recipe, args.name, args.publisher,
                    {**os.environ, **getattr(args, '_recipe_version_env', {})})
        # Compile-time customization is applied only to the private copied
        # source, after binding the authoritative user-selected version.
        if payload_recipe:
            technology = 'source-windows-setup'
            if customization.get('uninstall_data', 'recipe') != 'recipe' and not payload_recipe['uninstall_data_files']:
                raise ValueError('Kaldırma tercihi için proje, kullanıcıya ait veri dosyalarını bildirmeli.')
        if customization:
            if custom_recipe and not test_only:
                from inno_package_customization import apply as apply_inno_customization
                custom_recipe, args._recipe_version_env = apply_inno_customization(
                    source, custom_recipe, customization,
                    {**os.environ, **getattr(args, '_recipe_version_env', {})},
                    retarget_output=original_installer is None)
            elif not test_only:
                # PackPilot-generated Inno recipes are adapted at creation time.
                errors = validate_settings(customization, adapter='inno-payload' if payload_recipe else 'inno')
                if errors:
                    raise ValueError('Bu kaynak için seçilen paket seçenekleri desteklenmiyor: ' + '; '.join(errors))
        if detected['issues']:
            raise ValueError(detected['issues'][0])
        files, _ = _file_manifest(source)
        source_hash = _source_fingerprint(files)
        if getattr(args, 'rust_version_transform', None):
            ledger = args.rust_version_transform['files']
            if set(files) != set(original_source_files) or {n for n in files if files[n] != original_source_files[n]} != set(ledger) or any(
                    ledger[n]['before_sha256'] != original_source_files[n]['sha256'] or ledger[n]['after_sha256'] != files[n]['sha256'] for n in ledger):
                raise ValueError('Rust hedef sürümü dışındaki kaynak girdileri değişti.')
        print(f'Algılanan teknoloji: {technology}', flush=True)
        from project_technology_label import local_label
        # Inno Setup describes *how the source is packaged*, not its framework.
        # A profile filled from setup.iss must never override real source evidence.
        primary_label = local_label(source, detected['primary'])
        profile_label = profile.get('technology') or ''
        if (primary_label in {'Teknoloji belirlenemedi', 'Birden fazla teknoloji'}
                and profile_label and profile_label not in {'Windows · Inno Setup', 'Teknoloji belirlenemedi'}):
            technology_label = profile_label
        elif primary_label != 'Teknoloji belirlenemedi':
            technology_label = primary_label
        else:
            technology_label = 'Windows · Inno Setup' if (custom_recipe or payload_recipe) else primary_label
        print('PROJECT_TECHNOLOGY='+json.dumps({'label':technology_label},ensure_ascii=False),flush=True)
        # Technology-neutral resource discovery. This never executes project code
        # or silently installs runtimes; unsupported ecosystems remain report-only.
        from universal_resource_audit import inspect_source
        resource_report = inspect_source(source)
        print('SOURCE_RESOURCE_AUDIT=' + json.dumps(resource_report, ensure_ascii=False), flush=True)
        try:
            from packpilot_core.services.dependency_graph import analyze_project_graph
            dep_graph = analyze_project_graph(source)
            print('PROJECT_DEPENDENCY_GRAPH=' + json.dumps(dep_graph.to_dict(), ensure_ascii=False), flush=True)
        except (OSError, ValueError):
            pass
        # Some declared paths (Electron main, Next.js output) are generated at build time.
        # Report missing sources now; validate concrete deliverables after build instead.
        if resource_report['declared_resources_missing']:
            print('SOURCE_RESOURCE_REVIEW_REQUIRED=' + json.dumps(
                {'missing_or_generated': resource_report['declared_resources_missing']},
                ensure_ascii=False), flush=True)
        env = os.environ.copy()
        env, sdk_resolution = resolve_project_sdk_environment(
            source, env, selection_file=getattr(args, 'sdk_selection_file', None))
        args.sdk_resolution = {key: value for key, value in sdk_resolution.items() if key != 'environment'}
        tool_temp = work / 't'
        tool_temp.mkdir()
        env.update(TEMP=str(tool_temp), TMP=str(tool_temp))
        if technology == 'rust':
            env['CARGO_TARGET_DIR'] = str(work / 'ct')
        if technology == 'dotnet':
            env.setdefault('DOTNET_CLI_HOME', str(work / 'dotnet-home'))
        if technology == 'electron':
            env.setdefault('ELECTRON_CACHE', str(work / 'electron-cache'))
            env.setdefault('electron_config_cache', env['ELECTRON_CACHE'])
            env.setdefault('ELECTRON_BUILDER_CACHE', str(work / 'builder-cache'))
        if custom_recipe:
            env.update(getattr(args, '_recipe_version_env', {}))
        if custom_recipe or payload_recipe:
            env['PSModuleAnalysisCachePath'] = str(work / 'powershell-module-cache')
        self_payload = payload_recipe and all((source / item).is_file() for item in (
            'packpilot_package.py', 'tools/build_packpilot_payload.py', 'frozen_cli.py'))
        if self_payload and (not test_only or getattr(args, 'preflight_build', False)):
            env['PILOTAGE_BUILD_PYTHON'] = preflight_packpilot_build(source, work, env, require_tests=test_only)
        if payload_recipe and not getattr(sys, 'frozen', False) and not env.get('PILOTAGE_BUILD_PYTHON'):
            env['PILOTAGE_BUILD_PYTHON'] = sys.executable
        if metadata_root is not None:
            from project_build_inputs import required_public_settings, selected_values
            filename, names = required_public_settings(metadata_root, technology)
            if args.config_file and not names:
                raise ValueError('Seçili proje için bu yapılandırma dosyası gerekli görünmüyor.')
            if names:
                if args.config_file:
                    if _path_has_link_component(args.config_file):
                        raise ValueError('Yapılandırma dosyası yolu bağlantı içeremez.')
                    env.update(selected_values(args.config_file, names))
                missing = [key for key in names if not env.get(key)]
                if missing:
                    response = getattr(args, 'input_response_file', None)
                    print('PROJECT_INPUT_REQUIRED=' + json.dumps({'filename': filename, 'fields': missing,
                          'waiting': response is not None}), flush=True)
                    if response is None:
                        raise ValueError(f'{filename} dosyası gerekli. Eksik alanlar: ' + ', '.join(missing))
                    from live_project_input import wait_for_config
                    selected = wait_for_config(response, missing, lambda: check_cancel(args))
                    current_files, _ = _file_manifest(source)
                    if _source_fingerprint(current_files) != source_hash:
                        raise ValueError('Dosya beklenirken çalışma kaynağı değişti.')
                    env.update(selected_values(selected, names))
                    print('PROJECT_INPUT_RESUMED=Yapılandırma doğrulandı; aynı çalışma alanında devam ediliyor.', flush=True)
        if test_only:
            from operation_control import bind
            bind(source=source, job=None)
            if getattr(args, 'reuse_test_evidence', False) and verified_receipt(source)[0] is not None:
                print('PROJECT_TESTS_PASSED=Mevcut kaynak ve test ortamı doğrulandı.', flush=True)
                print('PROJECT_TEST_EVIDENCE=Geçerli test kanıtı tekrar kullanıldı.', flush=True)
                return 0
            if getattr(args, 'preflight_build', False) and allows_compiled_test_gate(source):
                print('PROJECT_TESTS_DEFERRED=Tanımlı EXE davranış testleri derleme sonrası zorunlu.', flush=True)
                return 0
            from project_test_receipts import describe_inputs
            test_baseline_inputs = describe_inputs(source)
            test_baseline_files, _ = _file_manifest(source)
            tested = planned_project_checks(source, env, work=work)
            if tested is not True:
                raise ValueError('Test tarifi bulunamadı.' if tested is None else 'Proje testleri başarısız.')
            check_cancel(args)
            from project_test_receipts import record_success
            record_success(source, baseline_inputs=test_baseline_inputs,
                           baseline_files=test_baseline_files)
            print('PROJECT_TEST_EVIDENCE=Başarılı test kanıtı kaydedildi.', flush=True)
            return 0
        # Expert Mode has a mandatory test gate, but navigation itself remains free.
        # Automatic Mode may keep its existing in-pipeline test execution.
        # Do NOT query the receipt against the retargeted private source. The
        # baseline was verified against the original SHA-256 and test recipe.
        args._source_test_receipt = preexisting_test_receipt
        evidence_reason = preexisting_test_reason
        args._preverified_source_tests = args._source_test_receipt is not None
        compiled_gate_required = False
        if args._preverified_source_tests:
            if args._source_test_receipt['inputs']['source_sha256'] != original_source_hash:
                raise ValueError('Test kanıtı özgün kaynak parmak iziyle eşleşmiyor.')
            if rust_version_changed:
                # Test evidence was for the original source. A retargeted
                # Cargo package must be tested again, not granted old evidence.
                args._preverified_source_tests = False
                args._source_test_receipt = None
                args._rust_original_test_gate_verified = True
                print('PROJECT_TEST_EVIDENCE_INVALIDATED=Rust hedef sürümü değişti; yeni testler zorunlu.', flush=True)
            else:
                from generic_job_evidence import validate_source_test_transform
                authorized = (custom_recipe['installer'],) if custom_recipe else ()
                validate_source_test_transform(original_source_files, files, authorized)
        if args._preverified_source_tests:
            print('PROJECT_TEST_EVIDENCE_REUSED=Kaynak testleri önceki aşamada geçti; aynı sonuç kullanılıyor.', flush=True)
        elif getattr(args, 'require_test_evidence', False) and not getattr(args, '_rust_original_test_gate_verified', False):
            compiled_gate_required = allows_compiled_test_gate(source)
            if not compiled_gate_required:
                raise ValueError('Test Merkezi başarı kanıtı gerekli. ' + evidence_reason)
        from generic_windows_setup import choose_icon, resolve_version, installer_compiler, create_installer
        args.version = resolve_version(source, args.version,
                                       git_root=metadata_root if source_git['commit_verified'] else None)
        from packaging_contract import identity, emit_progress
        source_url = 'https://github.com/' + repository(args.github) if args.github and custom_recipe else ''
        app_id = getattr(args, 'app_id', '')
        fallback_app_id = ''
        if payload_recipe and payload_recipe['neutral']:
            app_id = payload_recipe['app_id'] or app_id
        if not app_id and local is not None and not getattr(args, 'project_url', ''):
            from uuid import NAMESPACE_URL, uuid5
            fallback_app_id = str(uuid5(NAMESPACE_URL, 'windows-build:' + os.path.normcase(str(local))))
        args.delivery_identity = identity(source, args.name, args.version, args.publisher,
                                          repository(args.github) if args.github and not custom_recipe else None,
                                          project_url=source_url or getattr(args, 'project_url', ''),
                                          app_id=app_id,
                                          license_file=getattr(args, 'license_file', None),
                                          allow_missing_url=bool(local or custom_recipe or payload_recipe),
                                          prefer_publisher=bool(approved_setup), fallback_app_id=fallback_app_id)
        args.publisher = args.delivery_identity['publisher']
        args.delivery_identity['source_technology']=technology_label
        if customization and not custom_recipe:
            args.delivery_identity['package_customization'] = customization
        if approved_setup and not custom_recipe:
            args.delivery_identity['approved_setup'] = approved_setup
        if payload_recipe:
            args.delivery_identity['uninstall_data_files'] = payload_recipe['uninstall_data_files']
        if custom_recipe:
            # The Build action already authorizes the discovered plan. Do not
            # request a second interactive approval for the same local action.
            # Pin the plan to this prepared, immutable source snapshot.
            print('SOURCE_RECIPE_DISCOVERED=' + json.dumps(custom_recipe, ensure_ascii=False), flush=True)
            current_files, _ = _file_manifest(source)
            if _source_fingerprint(current_files) != source_hash:
                raise ValueError('Windows tarifi keşfinden sonra kaynak değişti.')
        managed = None
        if getattr(args, 'managed_jobs', None) is not None:
            from generic_job_evidence import begin, ACTIVE
            managed = begin(args.managed_jobs, source, args.version, technology, args.delivery_identity,
                            lease_stack=_RECOVERY_LEASES.get())
            _RECOVERY_JOB.set(managed['job'])
            if custom_recipe:
                managed['expected_artifact'] = custom_recipe['artifact']
            ACTIVE.set(managed)
            if getattr(args, '_preverified_source_tests', False):
                from generic_job_evidence import reused_test_passed
                reused_test_passed(args._source_test_receipt,
                                   baseline_files=original_source_files,
                                   authorized_installers=(custom_recipe['installer'],) if custom_recipe else ())
        from operation_control import bind
        bind(source=source, job=managed['job'] if managed else None)
        from release_config_binding import bind as bind_release_config, github_source_repository
        args.release_config_binding = None
        rust_archive = False
        if technology == 'rust' and not (custom_recipe or payload_recipe):
            from rust_windows_adapter import ARCHIVES, plan as rust_plan
            rust_archive = rust_plan(source, work, getattr(args, 'recipe', None),
                                     portable_only=portable_exe_mode).get('output_kind') in ARCHIVES
        if not portable_exe_mode and not rust_archive and technology not in {'browser-extension', 'web', 'node', 'nextjs'}:
            args.release_config_binding = bind_release_config(
                source, Path.home() / '.package-pilotage' / 'release-center.json',
                source_repository=(repository(args.github) if args.github else
                                   github_source_repository(args.delivery_identity.get('url'))))
            if args.release_config_binding:
                print('SOURCE_RELEASE_REPOSITORY_BOUND=' + json.dumps(args.release_config_binding), flush=True)

        if rust_payload or technology not in {'browser-extension', 'web', 'node', 'source-windows-setup'}:
            from generic_windows_setup import FALLBACK_ICON
            if choose_icon(source, args.icon) == FALLBACK_ICON:
                from project_brand_icon import prepare_automatic_icon
                args.icon = prepare_automatic_icon(source, work)
            else:
                from windows_icon import prepare_icon
                args.icon = prepare_icon(choose_icon(source,args.icon),work/'selected-application-icon.ico')
        print('PACKAGE_IDENTITY=' + json.dumps(
            {key: value for key, value in args.delivery_identity.items() if key != 'approved_setup'},
            ensure_ascii=True), flush=True)
        from executable_tests import read_contract
        args.compiled_test_evidence = None
        args.compiled_test_contract_sha256 = (sha256(source / 'pilotage-executable-tests.json')
                                              if read_contract(source) is not None else None)
        if custom_recipe and args.compiled_test_contract_sha256:
            raise ValueError('Bu Windows tarifi derlenmiş uygulama test sözleşmesini çalıştıramıyor.')
        if args.entry and technology != 'python' and not (custom_recipe or payload_recipe):
            raise ValueError('Başlangıç dosyası yalnız Python projelerinde seçilebilir.')
        python_spec = None
        if args.recipe and not (custom_recipe or payload_recipe):
            if technology == 'python' and Path(args.recipe).suffix.casefold() == '.spec':
                python_spec = checked_file(source, args.recipe)
                if python_spec.stat().st_size > 512 * 1024:
                    raise ValueError('PyInstaller tarifi inceleme boyutu sınırını aşıyor.')
            elif technology not in {'dotnet', 'rust'}:
                raise ValueError('Derleme tarifi Python .spec, .NET projesi veya Cargo hedefi olmalı.')
        is_python = not (custom_recipe or payload_recipe) and bool(args.entry or selected_entry or technology == 'python')
        args.build_tools = []
        compiler = installer_compiler(args.package_format) if is_python else None
        if compiler:
            args.build_tools.append({'tool': 'Inno Setup', 'path': str(compiler)})
        if (customization or approved_setup) and not (custom_recipe or is_python) and technology in ('browser-extension', 'web', 'node', 'nextjs'):
            raise ValueError('Bu teknoloji Windows Setup özelleştirmelerini desteklemiyor.')
        if customization and is_python and compiler is None:
            raise ValueError('Kurulum tercihleri için Inno Setup gerekli; taşınabilir EXE üzerinde kurulum ayarı uygulanamaz.')
        if is_python and not compiler and args.package_format == 'auto':
            print('Inno Setup bulunamadı. Taşınabilir Windows EXE hazırlanıyor.', flush=True)
        if portable_exe_mode:
            from portable_exe_support import PORTABLE_SKIPPED_SETUP_NOTE, PORTABLE_SKIPPED_PATCH_NOTE
            print('[3] Bağımlılıklar kontrol ediliyor.', flush=True)
            print('KURULUM_ATLANDI=' + PORTABLE_SKIPPED_SETUP_NOTE, flush=True)
            print('YAMA_ATLANDI=' + PORTABLE_SKIPPED_PATCH_NOTE, flush=True)
            print('[4] Regresyon testleri çalıştırılıyor.', flush=True)
        else:
            print('[3] Proje hazırlığı ve testler', flush=True)
        # Cache keys are now derived from the exact private source transform, lockfiles,
        # selected SDK versions, build script and release settings. Reuse remains closed
        # until a recipe passes real Windows acceptance (Stage 13).
        args._distribution_cache_key = None
        args._distribution_cache_context = None
        args._distribution_cache_adapter = None
        args._distribution_cache_version = None
        args._distribution_cache_candidate = None
        if getattr(args, 'use_build_cache', False):
            try:
                from packpilot_core.services.build_cache_context import build_distribution_context
                from packpilot_core.services.build_distribution_cache import (
                    DistributionCache, compute_distribution_key, production_cache_allowed)
                args.package_customization = customization
                current_source_files, _ = _file_manifest(source)
                current_source_hash = _source_fingerprint(current_source_files)
                cache_context, cache_adapter, cache_version = build_distribution_context(
                    source, original_source_sha256=original_source_hash,
                    source_transform_sha256=current_source_hash, target_version=args.version,
                    technology=detected.get('primary') or technology, args=args, environment=env,
                    sdk_resolution=getattr(args, 'sdk_resolution', None),
                    recipe=payload_recipe or custom_recipe,
                    release_binding=getattr(args, 'release_config_binding', None))
                cache_key = compute_distribution_key(cache_context)
                args._distribution_cache_key = cache_key
                args._distribution_cache_context = cache_context
                args._distribution_cache_adapter = cache_adapter
                args._distribution_cache_version = cache_version
                if not production_cache_allowed(cache_adapter, cache_version):
                    reason = 'Gerçek Windows kabulinden geçmiş üretim tarifi allowlist içinde değil'
                elif not (portable_exe_mode and payload_recipe and payload_recipe.get('rust_native')):
                    reason = 'Bu paketleme yolu için doğrulanmış portable dağıtım tüketicisi yok'
                else:
                    cache_root = getattr(args, 'cache_dir', None) or (Path.home() / '.package-pilotage' / 'distribution-cache')
                    distribution_cache = DistributionCache(cache_root)
                    cached = distribution_cache.stage(cache_key, work / 'distribution-cache-hit')
                    if cached is not None:
                        args._distribution_cache_candidate = cached
                        print('BUILD_CACHE_HIT_CANDIDATE=' + json.dumps({
                            'key': cache_key, 'adapter': cache_adapter, 'adapter_version': cache_version,
                            'file_count': cached['file_count'], 'total_bytes': cached['total_bytes']}, ensure_ascii=False), flush=True)
                    else:
                        print('BUILD_CACHE_MISS=' + cache_key + '; güvenli derleme başlatılıyor.', flush=True)
                    reason = None
                if reason:
                    print('BUILD_CACHE_BYPASS=' + reason + '; key=' + cache_key + '; güvenli yeni derleme.', flush=True)
            except Exception as exc:
                print('BUILD_CACHE_BYPASS=Bağlam veya cache doğrulanamadı: ' + str(exc), flush=True)
        if custom_recipe:
            from source_windows_recipe import build as build_windows_recipe, find_tools, installer_application
            tools = find_tools()
            args.build_tools.extend({'tool': name, 'path': path} for name, path in tools.items())
            print('[4] Kaynaktan keşfedilen Windows tarifi çalıştırılıyor', flush=True)
            emit_progress('technology-build')
            artifact = build_windows_recipe(
                source, custom_recipe, env, run=run_source_windows_recipe, tools=tools,
                preverified_tests=bool(getattr(args, '_preverified_source_tests', False)),
                signing_config=getattr(args, 'signing_config', None),
                signing_app=getattr(args, 'signing_app', None),
                recovery_dir=managed['job'] if managed is not None else None,
                package_version=args.version, target_version=target_version,
                original_installer=original_installer, approved_setup=approved_setup,
                portable_only=(getattr(args, 'delivery_mode', 'auto') == 'portable_exe'))
            args.delivery_identity['format'] = 'setup'
            args.delivery_identity['installer_preferences_applied'] = True
            application = installer_application(source, source / custom_recipe['installer'])
            if getattr(args, 'release_config_binding', None) and application is not None:
                from release_config_binding import verify_python_payload
                verify_python_payload(args, source, application, allow_unverified=True)
            if application is not None:
                from packaging_contract import pe_architecture
                args.delivery_identity['architecture'] = pe_architecture(application)
            if managed is not None:
                from generic_job_evidence import record_build_generated_changes
                record_build_generated_changes(managed)
            tested = completed_project_checks(args, source, env)
        elif payload_recipe:
            from project_windows_payload import build as build_payload
            is_portable = getattr(args, 'delivery_mode', 'auto') == 'portable_exe'
            print('[4] Uygulama dosyaları hazırlanıyor', flush=True)
            rust_script = payload_recipe.get('rust_native', False)
            update_target = None
            script_portable = is_portable or args.package_format == 'portable'
            if rust_script:
                from rust_windows_adapter import _tauri_manifest
                if _tauri_manifest(source):
                    from portable_exe_support import check_webview2_runtime
                    args.webview2_status = check_webview2_runtime()
                    print('WEBVIEW2_RUNTIME_STATUS=' + json.dumps(args.webview2_status, ensure_ascii=False), flush=True)
                from release_config_binding import current_target, github_source_repository
                if payload_recipe.get('update_repository_parameter'):
                    update_target = current_target(
                        Path.home() / '.package-pilotage' / 'release-center.json',
                        source_repository=(repository(args.github) if args.github else
                                           github_source_repository(args.delivery_identity.get('url'))))
                if payload_recipe.get('update_repository_parameter') and update_target is None:
                    raise ValueError('UpdateRepository için Yayın Merkezi ayarlarında doğrulanmış depo ID kaydı gerekli.')
                binding = getattr(args, 'release_config_binding', None)
                if binding and update_target and (binding['repository_id'] != update_target['id'] or binding['repository'] != update_target['repository']):
                    raise ValueError('Rust betiğinin yayın deposu derleme sırasında değişti.')
                if (customization or approved_setup or binding) and not script_portable:
                    # A source-owned installer cannot claim to have applied the
                    # common installer settings/JSON binding. Use common Inno.
                    if not payload_recipe.get('skip_installer_parameter'):
                        raise ValueError('Rust betiği ortak Setup ayarları için SkipInstaller desteklemeli.')
                    script_portable = True
                # Tests use a separate Cargo target directory; the source script
                # owns its own release output location. Do not leak our test target.
                env = {k: v for k, v in env.items() if k not in ('CARGO_TARGET_DIR', 'CARGO_BUILD_TARGET_DIR')}
                test_env = {**env, 'CARGO_TARGET_DIR': str(work / 'cargo-test-target')}
                if not getattr(args, '_preverified_source_tests', False):
                    from packpilot_core.adapters.planned_builder import _managed_prebuild_tests
                    _managed_prebuild_tests(args, source, test_env, {})
                    if rust_version_changed and not getattr(args, 'preverified_project_recipe', None) and not args.compiled_test_contract_sha256:
                        raise ValueError('Hedef sürüm için yürütülmüş yeni proje testi gerekli.')
                else:
                    # Source scripts may assume npm dependencies are installed.
                    from rust_windows_adapter import _tauri_manifest, tauri_frontend_root
                    cfg = _tauri_manifest(source)
                    if cfg:
                        frontend = tauri_frontend_root(source, cfg)
                        if (frontend / 'package-lock.json').is_file():
                            run_source_windows_recipe(['npm.cmd', '--prefix', str(frontend), 'ci'], source, env=env)
            cached_candidate = getattr(args, '_distribution_cache_candidate', None)
            if cached_candidate is not None and rust_script and script_portable and portable_exe_mode:
                payload = Path(cached_candidate['path'])
                entrypoint = cached_candidate.get('entrypoint') or payload_recipe.get('executable')
                if not entrypoint:
                    exes = [item for item in payload.rglob('*.exe') if item.is_file()]
                    entrypoint = exes[0].relative_to(payload).as_posix() if len(exes) == 1 else None
                relative_entry = Path(str(entrypoint)) if entrypoint else None
                if (relative_entry is None or relative_entry.is_absolute() or '..' in relative_entry.parts
                        or relative_entry.suffix.casefold() != '.exe'):
                    print('BUILD_CACHE_REJECTED=Giriş EXE yolu tekil ve güvenli değil; kaynak derlemesi yapılacak.', flush=True)
                    cached_candidate = None
                else:
                    executable = payload / relative_entry
                    if not executable.is_file() or not executable.resolve().is_relative_to(payload.resolve()):
                        print('BUILD_CACHE_REJECTED=Giriş EXE cache kopyasında bulunamadı; kaynak derlemesi yapılacak.', flush=True)
                        cached_candidate = None
                    else:
                        from build_receipt import verify_windows_pe as _verify_cached_windows_pe
                        _verify_cached_windows_pe(executable)
                        from source_postbuild_bridge import verify_setup_version_information
                        verify_setup_version_information(executable, {'version': args.version}, app_executable=True)
                        payload_recipe['application_executable'] = executable
                        payload_recipe['script_produced_setup'] = False
                        print('BUILD_CACHE_REUSED=Tam dağıtım cache kopyası yeniden doğrulandı; proje testleri yine çalıştırılacak.', flush=True)
            if cached_candidate is None:
                executable, payload = build_payload(source, payload_recipe, args.version, env,
                                                    run=run_source_windows_recipe,
                                                    portable_only=script_portable,
                                                    **({'update_repository': update_target} if rust_script else {}))
            if rust_script:
                from candidate_validation import verify_candidate
                app = payload_recipe.get('application_executable', executable)
                verify_candidate(app.parent, 'rust', output_kind='rust-windows-payload-candidate')
                from packaging_contract import pe_architecture
                args.delivery_identity['architecture'] = pe_architecture(app)
                # Version already verified on the untouched compiler output.
                # Only an unsigned fresh application can receive user branding.
                if not payload_recipe.get('script_produced_setup'):
                    from native_metadata import ensure_generated_identity
                    args.application_metadata = ensure_generated_identity(executable, args.delivery_identity, choose_icon(source, args.icon), work_root=work)
                    from source_postbuild_bridge import verify_setup_version_information
                    verify_setup_version_information(executable, {'version': args.version}, app_executable=True)
            from release_config_binding import copy_payload
            if not payload_recipe.get('script_produced_setup'):
                copy_payload(args, source, payload)
            elif args.compiled_test_contract_sha256:
                executable_for_test = payload_recipe.get('application_executable')
                if not executable_for_test:
                    raise ValueError('Setup uygulama davranış testi için ana EXE gerekli.')
            run_compiled_tests(args, source, payload_recipe.get('application_executable', executable), work, env)
            tested = completed_project_checks(args, source, test_env if rust_script else env)
            if is_portable:
                args.portable_payload_dir = payload
                if rust_script and getattr(args, '_distribution_cache_key', None):
                    try:
                        args._distribution_cache_entrypoint = Path(executable).relative_to(Path(payload)).as_posix()
                        args._distribution_cache_payload = Path(payload)
                    except ValueError:
                        args._distribution_cache_entrypoint = None
                        args._distribution_cache_payload = None
                args.delivery_identity['format'] = 'portable_exe'
                args.delivery_identity['portable_output_kind'] = (
                    'Tek dosya EXE' if len([p for p in payload.iterdir() if p.is_file()]) == 1
                    else 'Bağımlılıklarıyla çalıştırılabilir uygulama'
                )
                artifact = executable
            elif rust_script and (args.package_format == 'portable' or (args.package_format == 'auto'
                    and not payload_recipe.get('script_produced_setup') and not (customization or approved_setup)
                    and not installer_compiler('auto'))):
                from candidate_validation import verify_candidate
                verify_candidate(payload, 'rust', output_kind='rust-windows-payload-candidate')
                artifact = work / (args.name + '.zip')
                with zipfile.ZipFile(artifact, 'x', compression=zipfile.ZIP_DEFLATED) as archive:
                    from candidate_validation import _files_in
                    for item in _files_in(payload):
                        archive.write(item, item.relative_to(payload).as_posix())
                args.delivery_identity['format'] = 'archive'
            elif payload_recipe.get('script_produced_setup'):
                args.delivery_identity['format'] = 'setup'
                args.delivery_identity['installer_preferences_applied'] = True
                artifact = executable
            else:
                compiler = installer_compiler('setup')
                args.build_tools.append({'tool': 'Inno Setup', 'path': str(compiler)})
                artifact = create_installer(work, executable, payload, args.name, args.version,
                                            args.publisher, choose_icon(source, args.icon), compiler,
                                            metadata=args.delivery_identity, cancelled=_CANCELLED.get())
        elif is_python:
            if local is not None and local.is_dir():
                args.changed_project_files = local_git_changes(local)
            if python_spec is not None:
                from source_spec_paths import spec_entry
                entry_path = spec_entry(original_source_files, python_spec.read_text(encoding='utf-8-sig'),
                                        python_spec.relative_to(source).as_posix(), args.name)
                if not entry_path or (args.entry and checked_file(source, args.entry) != source / entry_path):
                    raise ValueError('PyInstaller tarifinin başlangıç dosyası tekil ve seçilen girişle uyumlu olmalı.')
                entry = checked_file(source, entry_path)
            else:
                entry = choose_entry(source, args.entry or selected_entry or (local.name if local and local.is_file() and not is_zip else None))
            _RECOVERY_PLAN.set({'engine': 'PyInstaller', 'output_kind': 'python-executable-candidate'})
            if python_spec is None:
                artifact, tested = python_build(args, work, source, entry)
            else:
                artifact, tested = python_build(args, work, source, entry, spec=python_spec)
            technology = 'python'
            from candidate_validation import verify_candidate
            python_evidence = verify_candidate(artifact, 'python')
            print('CANDIDATE_INTEGRITY_VERIFIED=' + json.dumps({
                'technology': 'python', 'file_count': python_evidence['file_count'],
                'inventory_sha256': python_evidence['inventory_sha256'],
                'release_eligible': False}, ensure_ascii=False), flush=True)
            if compiler:
                check_cancel(args)
                payload = getattr(args, 'pilotage_installed_payload', None)
                if payload is not None and artifact.parent.resolve() != payload.resolve():
                    shutil.copy2(artifact, payload / artifact.name)
                artifact = create_installer(work, artifact, payload, args.name, args.version,
                                            args.publisher, choose_icon(source, args.icon), compiler,
                                            metadata=getattr(args, 'delivery_identity', None), cancelled=_CANCELLED.get())
        elif technology == 'browser-extension':
            if args.package_format == 'setup':
                raise ValueError('Tarayıcı eklentisi için ZIP paketi seçin.')
            artifact, tested = extension_build(args, work, source, files), None
        else:
            artifact = planned_build(args, work, source, env)
            tested = None
        if (customization or approved_setup) and not args.delivery_identity.get('installer_preferences_applied'):
            raise ValueError('Bu derleme, onaylanan kurulum ayarlarıyla Windows Setup üretmedi.')
        _RECOVERY_ARTIFACT.set(artifact)
        check_cancel(args)
        if artifact.suffix.lower() == '.exe':
            verify_windows_pe(artifact)
        else:
            with zipfile.ZipFile(artifact) as archive:
                if archive.testzip() is not None:
                    raise ValueError('Paket arşivi doğrulanamadı.')
        from packaging_contract import measured_sha256, delivery_evidence
        digest = measured_sha256(artifact)
        print('BUILD_TOOLS=' + json.dumps(args.build_tools, ensure_ascii=False), flush=True)
        if not is_python and technology not in {'browser-extension', 'source-windows-setup'}:
            tested = completed_project_checks(args, source, env)
            check_cancel(args)
        if compiled_gate_required and not (args.compiled_test_evidence or {}).get('passed'):
            raise ValueError('Bu derleme motoru zorunlu EXE davranış testini doğrulayamadı.')
        if tested is None:
            print('PROJECT_TESTS_SKIPPED=Tanımlı test bulunamadı.', flush=True)
        if portable_exe_mode:
            print('[6] Çalıştırılabilir uygulama dosyaları hazırlanıyor.', flush=True)
            print('[7] Çıktı bütünlüğü doğrulanıyor.', flush=True)
        else:
            print('[5] Paket ve dosya özeti doğrulanıyor', flush=True)
        if artifact.suffix.lower() == '.exe':
            from packaging_contract import verify_pe_metadata
            compiled_identity = args.delivery_identity
            compiled_metadata = verify_pe_metadata(artifact, compiled_identity)
        else:
            compiled_metadata = None
        from packaging_contract import capabilities
        adapter_contract = capabilities(technology)
        print('ADAPTER_DELIVERY_CONTRACT=' + json.dumps(adapter_contract), flush=True)
        delivery = delivery_evidence(artifact, args.delivery_identity, technology,
                                     setup=(False if portable_exe_mode
                                            else (args.delivery_identity.get('format') == 'setup' or technology == 'electron')))
        if tested is False or (rust_version_changed and tested is not True):
            raise ValueError('Proje testleri başarısız veya hedef sürüm için doğrulanmadı; teslim engellendi.')
        if getattr(args, 'rust_version_transform', None):
            actual_inputs, _ = _file_manifest(source)
            controlled = (managed or {}).get('controlled_config', {})
            binding = getattr(args, 'release_config_binding', None)
            expected = {**files, **({'release-config.json': binding['after']} if binding else {}), **controlled}
            if any(actual_inputs.get(n) != value for n, value in expected.items()):
                raise ValueError('Rust test/derleme işlemi doğrulanmış kaynak girdisini değiştirdi.')
        release_binding = None
        if getattr(args, 'release_config_binding', None):
            from release_config_binding import read_bytes, decode, digest as config_digest
            proof = args.release_config_binding
            raw_config = read_bytes(source / 'release-config.json')
            actual = config_digest(raw_config)
            expected = (managed or {}).get('controlled_config', {}).get('release-config.json', proof['after'])
            if actual != expected:
                raise ValueError('Yayın yapılandırması derleme sırasında değişti')
            release_binding = {**proof, 'final': actual}
            if (managed or {}).get('controlled_signing_bound'):
                release_binding['bound_public_key'] = decode(raw_config)['signing_public_key']
            if release_binding.get('payload_verified') is not True:
                print('SOURCE_RELEASE_CONFIG_PAYLOAD_UNVERIFIED=JSON geçici kaynakta doğrulandı; Setup içeriği ayrıca doğrulanmalı.', flush=True)
            if managed is not None:
                from release_config_binding import effective_config
                effective_config(managed['job'] / 'source', release_binding)
        portable_staged = None
        if portable_exe_mode:
            from portable_exe_support import stage_portable_delivery
            print('[8] SHA-256 özetleri hesaplanıyor.', flush=True)
            print('[9] Çıktı hedef klasöre aktarılıyor.', flush=True)
            payload_dir = getattr(args, 'portable_payload_dir', None) or getattr(args, 'pilotage_installed_payload', None)
            portable_staged = stage_portable_delivery(
                artifact=artifact,
                payload_dir=payload_dir,
                output_root=output,
                app_name=args.name,
                version=args.version,
                architecture=delivery.get('architecture'),
                technology=technology,
            )
            target_dir = portable_staged['target_dir']
            target = portable_staged['target_exe']
            digest = portable_staged['exe_sha256']
            delivery['format'] = 'portable'
            delivery['portable_output_kind'] = portable_staged['output_kind']
            delivery['portable_output_kind_label'] = portable_staged['output_kind_label']
            delivery['setup_skipped'] = True
            delivery['patch_skipped'] = True
            print('PORTABLE_OUTPUT_SUMMARY=' + json.dumps({
                'output_kind': portable_staged['output_kind'],
                'output_kind_label': portable_staged['output_kind_label'],
                'exe_path': str(target),
                'output_dir': str(portable_staged['portable_dir'] or target_dir),
                'exe_size': portable_staged['exe_size'],
                'file_count': portable_staged['file_count'],
                'architecture': delivery.get('architecture'),
                'sha256': digest,
                'inventory_sha256': portable_staged['inventory_sha256'],
            }, ensure_ascii=False), flush=True)
        else:
            target_dir = new_directory(output, args.name + '-')
            arch = delivery['architecture'] or 'any'
            kind = delivery['format'].capitalize()
            filename = f'{args.name}-{args.version}-{kind}-{arch}{artifact.suffix}'
            if delivery['format'] == 'setup':
                from generic_test_receipt import setup_delivery_filename
                if customization:
                    delivery['package_customization'] = customization
                filename = setup_delivery_filename(delivery, args.version)
            target = target_dir / filename
            shutil.copy2(artifact, target)
            if sha256(target) != digest:
                raise ValueError('Çıktı dosyası derlenen EXE ile eşleşmiyor.')
        receipt_dir = output / '.pilotage-receipts'
        if _path_has_link_component(receipt_dir):
            raise ValueError('Teslim kaydı yolu bağlantı içeremez.')
        receipt_dir.mkdir(exist_ok=True)
        receipt_path = receipt_dir / (target_dir.name + '.json')
        receipt_data = {
            'schema': 2, 'artifact': target.name, 'sha256': digest,
            'delivery_mode': getattr(args, 'delivery_mode', 'auto'),
            'delivery': delivery, 'source_git': source_git,
            'compiled_metadata': compiled_metadata, 'adapter_contract': adapter_contract,
            'architecture_evidence': {
                'application_pe_architecture': (getattr(args, 'application_metadata', None) or {}).get('pe_machine_architecture'),
                'setup_launcher_pe_architecture': (compiled_metadata or {}).get('pe_machine_architecture') if delivery['format'] == 'setup' else None,
                'target_install_architecture': delivery.get('architecture'),
                'note': 'Setup çalıştırıcısının mimarisi ile kurulan uygulamanın hedef mimarisi farklı olabilir.'},
            'application_metadata': getattr(args, 'application_metadata', None),
            'source_sha256': source_hash, 'github_commit': commit,
            'source_component': getattr(args, 'component', None),
            'tests_passed': tested, 'technology': technology,
            'version': args.version, 'publisher': args.publisher,
            'signed': True if delivery['signature_status'] == 'valid' else False if delivery['signature_status'] in {'unsigned', 'not-applicable'} else None, 'published': False,
            'runtime_smoke_passed': getattr(args, 'runtime_smoke_passed', None),
            'installation_verified': None,
            'build_tools': args.build_tools,
            'project_test_plan': getattr(args, 'project_test_plan', []),
            'compiled_test_evidence': getattr(args, 'compiled_test_evidence', None),
            'python_startup_checks': getattr(args, 'python_startup_checks', None),
            'runtime_payload_evidence': getattr(args, 'runtime_payload_evidence', None),
            'derived_input_evidence': getattr(args, 'derived_input_evidence', None),
            'webview2_status': getattr(args, 'webview2_status', None),
            'setup_skipped': bool(portable_exe_mode),
            'patch_skipped': bool(portable_exe_mode),
        }
        if portable_staged is not None:
            receipt_data['portable_delivery'] = {
                'output_kind': portable_staged['output_kind'],
                'output_kind_label': portable_staged['output_kind_label'],
                'exe_path': str(portable_staged['target_exe']),
                'portable_dir': str(portable_staged['portable_dir']) if portable_staged['portable_dir'] else None,
                'exe_size': portable_staged['exe_size'],
                'file_count': portable_staged['file_count'],
                'inventory_sha256': portable_staged['inventory_sha256'],
                'inventory': portable_staged['inventory'],
                'entry': portable_staged['entry'],
            }
        if getattr(args, 'rust_version_transform', None):
            receipt_data['rust_version_transform'] = {**args.rust_version_transform, 'original_source_sha256': original_source_hash}
        if release_binding is not None:
            receipt_data['release_config_binding'] = release_binding
        if managed is not None:
            from generic_job_evidence import finish
            job = finish(managed, target, receipt_data, tested=tested)
            receipt_data['managed_job'] = str(job)
            print('GENERIC_JOB_VERIFIED=' + json.dumps({'job': str(job),
                'source_sha256': source_hash, 'test_evidence_recorded': bool(tested is True and managed['checks']),
                'release_eligible': False}, ensure_ascii=False), flush=True)
        write(receipt_path, receipt_data, exclusive=True)
        if (getattr(args, 'use_build_cache', False) and portable_exe_mode and tested is True
                and portable_staged is not None and delivery.get('format') == 'portable'
                and getattr(args, '_distribution_cache_key', None)
                and getattr(args, '_distribution_cache_adapter', None) == 'rust-native-script'
                and getattr(args, '_distribution_cache_entrypoint', None)):
            try:
                from packpilot_core.services.build_distribution_cache import (
                    DistributionCache, production_cache_allowed)
                if production_cache_allowed(args._distribution_cache_adapter, args._distribution_cache_version):
                    cache_root = getattr(args, 'cache_dir', None) or (Path.home() / '.package-pilotage' / 'distribution-cache')
                    stored = DistributionCache(cache_root).put(
                        args._distribution_cache_key, args._distribution_cache_payload, verified=True,
                        adapter=args._distribution_cache_adapter,
                        adapter_version=args._distribution_cache_version,
                        entrypoint=args._distribution_cache_entrypoint)
                    print('BUILD_CACHE_STORED=' + json.dumps(stored, ensure_ascii=False), flush=True)
            except Exception as exc:
                print('BUILD_CACHE_STORE_BYPASS=Cache kaydı güvenli biçimde tamamlanamadı: ' + str(exc), flush=True)
    receipt_data['cleanup'] = cleanup_status
    write(receipt_path, receipt_data)
    if portable_exe_mode:
        print('[10] İşlem başarıyla tamamlandı.', flush=True)
    print('FINAL_OUTPUT_VERIFIED=' + json.dumps({'artifact': str(target), 'sha256': digest}, ensure_ascii=False))
    return report_completion(delivery, cleanup_status)


def report_completion(delivery, cleanup_status):
    complete = cleanup_status.get('status') == 'completed'
    prefix = 'TAMAMLANDI: ' if complete else 'KISMEN_TAMAMLANDI: '
    if delivery.get('setup_skipped'):
        kind_label = delivery.get('portable_output_kind_label', 'Taşınabilir EXE')
        print(prefix + f'Çalıştırılabilir EXE ({kind_label}) oluşturuldu ve bütünlüğü doğrulandı. '
              + 'Kurulum paketi ve yama seçilen üretim yöntemi gereği uygulanmadı; imza durumu: '
              + delivery['signature_status'] + '; temizlik: ' + cleanup_status['status'] + '.', flush=True)
        return 0 if complete else 2
    print(prefix + 'Paket oluşturuldu — kurulum ve açılış doğrulaması bekliyor. Paket bütünlüğü doğrulandı; imza durumu: ' + delivery['signature_status']
          + '; temizlik: ' + cleanup_status['status'] + '; kurulum doğrulanmadı.', flush=True)
    return 0 if complete else 2


from packpilot_core.adapters.python_contract_gen import (
    local_git_changes, infer_qt_window_cases, generate_python_contract_test,
)
from packpilot_core.adapters.python_builder import (
    builder_python, preflight_packpilot_build, read_launch_check,
    verify_exe_launch, python_startup_checks, python_build,
    python_project_checks, extension_build,
)
from packpilot_core.adapters.planned_builder import (
    planned_build, run_compiled_tests, allows_compiled_test_gate,
    completed_project_checks, _managed_prebuild_tests, planned_project_checks,
)


def verify_result(result, *, require_managed=False):
    return verified_result_receipt(result, require_managed=require_managed)[0]


def verified_result_receipt(result, *, require_managed=False):
    path = Path(result['artifact'])
    receipt_path = path.parent / 'paket-kaydi.json'
    if not receipt_path.exists():
        # A portable entry point may be nested at any depth. Locate the
        # delivery container, not a fixed number of parent directories.
        candidates = [parent.parent / '.pilotage-receipts' / (parent.name + '.json')
                      for parent in path.absolute().parents if parent != parent.parent]
        candidates = [candidate for candidate in candidates if candidate.is_file()]
        if len(candidates) != 1:
            raise ValueError('Tekil teslim kaydı bulunamadı veya birden fazla kayıt var.')
        receipt_path = candidates[0]
    if _path_has_link_component(path) or _path_has_link_component(receipt_path):
        raise ValueError('Teslim veya kayıt yolu bağlantı içeremez.')
    receipt = json.loads(receipt_path.read_bytes())
    if (path.name != receipt['artifact'] or receipt['sha256'] != result['sha256']
            or path.is_symlink() or sha256(path) != receipt['sha256']):
        raise ValueError('Paket SHA-256 kaydıyla eşleşmiyor.')
    portable = receipt.get('portable_delivery')
    if portable is not None or receipt.get('delivery_mode') == 'portable_exe':
        from generic_job_evidence import _portable_entry
        root, _, _ = _portable_entry(path, portable)
        if receipt_path.parent.name == '.pilotage-receipts':
            container = receipt_path.parent.parent / receipt_path.stem
            if root != container and root.parent != container:
                raise ValueError('Taşınabilir dağıtım kökü teslim kaydıyla eşleşmiyor.')
    from generic_job_evidence import verify_delivery
    verify_delivery(path, receipt, required=require_managed)
    return path, receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--source', type=Path)
    source.add_argument('--github')
    parser.add_argument('--entry')
    parser.add_argument('--recipe', help='Kaynak içindeki açıkça seçilmiş derleme tarifi')
    parser.add_argument('--expected-commit')
    parser.add_argument('--component', help='Kaynak köküne göre seçilen uygulama bileşeni')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--test-only', action='store_true')
    mode.add_argument('--inspect-only', action='store_true')
    parser.add_argument('--preflight-build', action='store_true')
    parser.add_argument('--reuse-test-evidence', action='store_true')
    parser.add_argument('--require-test-evidence', action='store_true',
                        help='Uzman Modu: başarılı ve güncel Test Merkezi kanıtı olmadan derlemeyi başlatma')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--managed-jobs', type=Path, help='Ortak aday iş ve kanıt kayıtları için Jobs klasörü')
    parser.add_argument('--use-suite-source-identity', action='store_true',
                        help='Doğrulanmış Windows tarifinde kimliği kaynaktan al')
    parser.add_argument('--source-recipe-jobs', type=Path,
                        help='Kaynakta keşfedilen özel Windows tarifleri için Jobs klasörü')
    parser.add_argument('--name')
    parser.add_argument('--icon', type=Path)
    parser.add_argument('--publisher', default='')
    parser.add_argument('--version', default='')
    parser.add_argument('--project-url', default='')
    parser.add_argument('--app-id', default='', help='Önceki sürümün AppId değeri; yükseltmelerde korunmalı')
    parser.add_argument('--signing-config', type=Path, help='Kullanıcı onayıyla kaydedilen yerel Ed25519 anahtar kayıt dosyası')
    parser.add_argument('--signing-app', help='Katalogdan bağımsız, kayıtlı imza anahtarı kimliği')
    parser.add_argument('--license-file', type=Path)
    parser.add_argument('--package-format', choices=('auto', 'setup', 'portable'), default='auto')
    parser.add_argument('--delivery-mode', choices=('auto', 'portable_exe', 'delta', 'patch_exe', 'full', 'full_patch'), default='auto',
                        help='İstenen çıktı stratejisi; doğrulanmayan yamalar yerine sessizce Setup üretilemez')
    parser.add_argument('--customization-json', default=None, help='Doğrulanan JSON kurulum özelleştirmeleri')
    parser.add_argument('--approved-setup')
    parser.add_argument('--approved-setup-sha256')
    parser.add_argument('--window', action='store_true')
    parser.add_argument('--allow-build-tool-downloads', action='store_true',
                        help='Beyan edilen masaüstü araçlarını yalnız geçici çalışma alanında indir')
    parser.add_argument('--authorized', action='store_true')
    parser.add_argument('--use-installed-dependencies', action='store_true',
                        help='Mevcut Python bağımlılıklarını doğrula; pip kurulumu veya indirme yapma')
    parser.add_argument('--cancel-file', type=Path)
    parser.add_argument('--cache-dir', type=Path, help='Doğrulanmış derleme çıktıları için akıllı önbellek dizini')
    parser.add_argument('--use-build-cache', action='store_true',
                        help='Aynı kaynak ve profil için doğrulanmış akıllı önbellek çıktısını yeniden kullan')
    parser.add_argument('--sdk-selection-file', type=Path,
                        help='Mühendislik Merkezi tarafından kaydedilen, doğrulanmış yerel SDK seçimleri')
    parser.add_argument('--config-file', type=Path)
    parser.add_argument('--input-response-file', type=Path)
    try:
        args = parser.parse_args()
        if not (args.test_only or args.inspect_only) and (not args.output or not args.name):
            parser.error('Paketleme için --output ve --name gerekli')
        if args.expected_commit and (not args.github or not re.fullmatch(r'[0-9a-fA-F]{40}', args.expected_commit)):
            parser.error('--expected-commit, GitHub kaynağı ve 40 haneli SHA gerektirir')
        if not (args.test_only or args.inspect_only or args.preflight_build):
            from contract_job_runtime import generic_setup_gate
            generic_setup_gate(args.delivery_mode)
        return build(args) or 0
    except InterruptedError as exc:
        print(exc, file=sys.stderr)
        return 130
    except (OSError, ValueError, zipfile.BadZipFile, subprocess.CalledProcessError) as exc:
        if isinstance(exc, subprocess.CalledProcessError):
            print(f'PAKET_HATASI=Derleme, bağımlılık veya test komutu başarısız oldu (kod {exc.returncode}). Ayrıntı işlem günlüğünde.', file=sys.stderr)
        else:
            print(f'PAKET_HATASI={exc}', file=sys.stderr)
        return 1
    except Exception as exc:
        import traceback
        frames = traceback.extract_tb(exc.__traceback__)
        if frames:
            last = frames[-1]
            location = f'{Path(last.filename).name}:{last.lineno} · {last.name}'
            print(f'PAKET_HATASI={type(exc).__name__}: {exc} ({location})', file=sys.stderr)
            print('PAKET_HATA_KONUMU=' + json.dumps({
                'error_type': type(exc).__name__,
                'message': str(exc),
                'file': last.filename,
                'line': last.lineno,
                'function': last.name,
            }, ensure_ascii=False), file=sys.stderr)
        else:
            print(f'PAKET_HATASI={type(exc).__name__}: {exc}', file=sys.stderr)
        print('PAKET_HATA_TRACEBACK_BASLANGIC', file=sys.stderr)
        print(traceback.format_exc(), file=sys.stderr)
        print('PAKET_HATA_TRACEBACK_BITIS', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
