"""Explicit Rust distribution recipes, executed only by the managed build worker.

These are candidate archives, never EXE update manifests or publication permits.
The root-only recipes deliberately reject ambiguous workspaces and custom hooks.
"""
from pathlib import Path
import json
import re
import shutil
import zipfile

WEB = 'rust-web-archive-candidate'
WHEEL = 'rust-wheel-archive-candidate'
NODE = 'rust-node-archive-candidate'
BUNDLE = 'rust-tauri-bundle-archive-candidate'
SERVER = 'rust-leptos-server-archive-candidate'
KINDS = {WEB, WHEEL, NODE, BUNDLE, SERVER}
MODES = {'trunk': WEB, 'maturin': WHEEL, 'napi': NODE, 'neon': NODE,
         'tauri-nsis': BUNDLE, 'tauri-msi': BUNDLE, 'dioxus-web': WEB, 'leptos-ssr': SERVER}


def mode_from_documents(settings, cargo, pyproject, package, paths):
    mode = settings.get('artifact')
    if mode in MODES:
        return mode
    if mode is not None:
        return None
    deps = cargo.get('dependencies', {})
    names = {str(v.get('package', k) if isinstance(v, dict) else k).lower().replace('_', '-')
             for k, v in deps.items()} if isinstance(deps, dict) else set()
    system = pyproject.get('build-system', {})
    if isinstance(system, dict) and system.get('build-backend') == 'maturin':
        return 'maturin'
    if 'Trunk.toml' in paths or ('index.html' in paths and 'yew' in names):
        return 'trunk'
    if isinstance(cargo.get('package', {}).get('metadata', {}).get('leptos'), dict):
        return 'leptos-ssr'
    dioxus = deps.get('dioxus', {}) if isinstance(deps, dict) else {}
    if 'Dioxus.toml' in paths and isinstance(dioxus, dict) and 'web' in dioxus.get('features', []) and not set(dioxus.get('features', [])) & {'desktop', 'fullstack', 'server'}:
        return 'dioxus-web'
    dev = package.get('devDependencies', {})
    if 'napi' in names and isinstance(dev, dict) and '@napi-rs/cli' in dev:
        return 'napi'
    if 'neon' in names and package:
        return 'neon'
    return None


def detect(root):
    from rust_windows_adapter import read, _rust_settings, _tauri_manifest
    root = Path(root)
    cfg = _tauri_manifest(root)
    if cfg:
        mode = _rust_settings(root).get('artifact')
        return mode if mode in ('tauri-nsis', 'tauri-msi') else None
    if not (root / 'Cargo.toml').is_file():
        return None
    def optional(name):
        return read(root / name, as_json=name.endswith('.json')) if (root / name).is_file() else {}
    return mode_from_documents(_rust_settings(root), optional('Cargo.toml'), optional('pyproject.toml'),
                               optional('package.json'), {n for n in ('Trunk.toml', 'index.html', 'Dioxus.toml') if (root / n).is_file()})


def try_detect(root):
    try:
        return detect(root)
    except (ValueError, OSError, TypeError, AttributeError):
        return None


def _cargo_dependency_features(root, manifest, doc, section, crate_name):
    """Resolve explicitly declared features for a Cargo dependency.

    Tauri's JSON5/TOML config readers must be enabled in both `tauri` and
    `tauri-build`. Workspace-inherited declarations are resolved from the
    package's declared workspace root; arbitrary ancestor searching is not
    performed.
    """
    from rust_windows_adapter import read
    from path_safety import reject_reparse_path

    table = doc.get(section, {})
    if not isinstance(table, dict):
        raise ValueError(f'Cargo {section} tablosu geçersiz.')
    matches = []
    for alias, spec in table.items():
        actual = spec.get('package', alias) if isinstance(spec, dict) else alias
        if actual == crate_name:
            matches.append(spec)
    if len(matches) != 1:
        return set()
    spec = matches[0]
    if isinstance(spec, dict) and spec.get('workspace') is True:
        package = doc.get('package', {})
        workspace_ref = package.get('workspace') if isinstance(package, dict) else None
        if not isinstance(workspace_ref, str) or not workspace_ref or '\\' in workspace_ref or ':' in workspace_ref:
            raise ValueError(f'{crate_name} workspace bağımlılığı için açık package.workspace yolu gerekli.')
        workspace_root = (Path(manifest).parent / workspace_ref).resolve()
        root = Path(root).resolve()
        if not workspace_root.is_relative_to(root):
            raise ValueError(f'{crate_name} workspace kökü seçili kaynak dışında.')
        workspace_manifest = workspace_root / 'Cargo.toml'
        reject_reparse_path(workspace_manifest)
        workspace_doc = read(workspace_manifest)
        workspace = workspace_doc.get('workspace', {})
        dependencies = workspace.get('dependencies', {}) if isinstance(workspace, dict) else {}
        if not isinstance(dependencies, dict):
            raise ValueError('Cargo workspace.dependencies tablosu geçersiz.')
        inherited = []
        for alias, value in dependencies.items():
            actual = value.get('package', alias) if isinstance(value, dict) else alias
            if actual == crate_name:
                inherited.append(value)
        if len(inherited) != 1:
            return set()
        spec = inherited[0]
    if not isinstance(spec, dict):
        return set()
    features = spec.get('features', [])
    if not isinstance(features, list) or any(not isinstance(item, str) for item in features):
        raise ValueError(f'Cargo {crate_name} özellik listesi geçersiz.')
    return set(features)


def _validate_tauri_config_format(root, manifest, doc, cfg):
    """Fail before invoking Cargo if the selected config parser is not enabled."""
    if cfg.name == 'tauri.conf.json5':
        feature = 'config-json5'
    elif cfg.name == 'Tauri.toml':
        feature = 'config-toml'
    else:
        return
    missing = []
    for section, crate in (('dependencies', 'tauri'), ('build-dependencies', 'tauri-build')):
        if feature not in _cargo_dependency_features(root, manifest, doc, section, crate):
            missing.append(f'{section}.{crate}')
    if missing:
        raise ValueError(
            f'{cfg.name} için Cargo {feature} özelliği hem tauri hem tauri-build üzerinde gerekli; '
            'eksik: ' + ', '.join(missing)
        )


def identity(root, mode):
    from rust_windows_adapter import read, _tauri_manifest, NAME, _load_tauri_config, _read_tauri_file, tauri_version_reference
    cfg = _tauri_manifest(root) if mode.startswith('tauri-') else None
    if cfg and cfg.parent not in (root, root / 'src-tauri'):
        raise ValueError('İç içe Tauri projesi için native NSIS/MSI çalışma dizini henüz doğrulanmadı; ortak Cargo/Inno tarifini kullanın.')
    manifest = (cfg.parent if cfg else root) / 'Cargo.toml'
    doc = read(manifest)
    pkg = doc.get('package', {})
    if 'workspace' in doc or not isinstance(pkg, dict) or not isinstance(pkg.get('name'), str) or not NAME.fullmatch(pkg['name']):
        raise ValueError('Özel Rust tarifi tek kök Cargo paketi gerektirir.')
    if cfg and cfg.parent != root and (root / 'Cargo.toml').exists():
        raise ValueError('Yerel Tauri bundler workspace için henüz doğrulanmadı.')
    version = pkg.get('version')
    if cfg:
        config = _load_tauri_config(cfg)
        configured = config.get('version') or config.get('package', {}).get('version')
        if configured is not None:
            reference = tauri_version_reference(root, cfg, configured)
            version = _read_tauri_file(reference)['version'] if reference else configured
    if not isinstance(version, str) or not re.fullmatch(r'\d+(?:\.\d+){1,3}', version):
        raise ValueError('Özel Rust paketinde açık sayısal kaynak sürümü gerekli.')
    return manifest, doc, pkg['name'], version, cfg


def plan(root, output, mode, selected_recipe, result):
    from rust_windows_adapter import read, safe, _bins, _tauri_steps, NAME, _load_tauri_config
    from path_safety import reject_reparse_path
    manifest, doc, name, version, cfg = identity(root, mode)
    lock = manifest.parent / 'Cargo.lock'
    reject_reparse_path(lock, allow_missing=True)
    if not lock.is_file():
        raise ValueError('Tekrarlanabilir Rust derlemesi için Cargo.lock gerekli.')
    from rust_windows_adapter import cargo_source_inputs
    cargo_source_inputs(root, [manifest])
    recipe = manifest.relative_to(root).as_posix() + '#' + mode + ':' + name
    result['recipe_candidates'] = [recipe]
    if selected_recipe not in (None, '', recipe):
        raise ValueError('Seçilen özel Rust tarifi kaynakta yok.')
    generated = output / 'rust-special-output'
    steps = []
    deps = doc.get('dependencies', {})
    names = {str(v.get('package', k) if isinstance(v, dict) else k).lower().replace('_', '-') for k, v in deps.items()} if isinstance(deps, dict) else set()
    if mode in ('napi','neon') and mode not in names:
        raise ValueError('Node modülü Cargo bağımlılığı ile doğrulanamadı.')
    details = {'mode': mode, 'name': name, 'version': version, 'output': str(generated)}
    if mode == 'leptos-ssr':
        metadata = doc.get('package', {}).get('metadata', {}).get('leptos')
        if not isinstance(metadata, dict) or metadata.get('site-root', 'target/site') != 'target/site':
            raise ValueError('Leptos SSR için package.metadata.leptos ve target/site gerekli.')
        if metadata.get('bin-cargo-args') != ['--locked'] or metadata.get('lib-cargo-args') != ['--locked']:
            raise ValueError('Leptos SSR bin-cargo-args ve lib-cargo-args yalnız ["--locked"] olmalı.')
        if any(metadata.get(k) for k in ('bin-cargo-command', 'bin-target-triple', 'front-target-dir')) or metadata.get('bin-profile-release', 'release') != 'release':
            raise ValueError('Leptos SSR özel derleyici, hedef veya profil desteklenmiyor.')
        rows = _bins(root, manifest, doc)
        rows = [r for r in rows if r['name'] == metadata.get('bin-target', name)]
        if len(rows) != 1:
            raise ValueError('Leptos SSR tek seçili sunucu bin hedefi gerekli.')
        details['exe_name'] = rows[0]['name'] + '.exe'
        steps = [['cargo', 'leptos', 'build', '--release']]
        result['extra_tools'] = ['cargo-leptos']
    elif mode == 'dioxus-web':
        deps = doc.get('dependencies', {})
        if 'dioxus' not in deps or not (root / 'Dioxus.toml').is_file():
            raise ValueError('Dioxus web için kök Dioxus.toml ve dioxus bağımlılığı gerekli.')
        cfg_doc = read(root / 'Dioxus.toml')
        if cfg_doc.get('application', {}).get('out_dir') or cfg_doc.get('application', {}).get('out-dir'):
            raise ValueError('Dioxus özel çıktı dizini desteklenmiyor.')
        features = doc.get('features', {})
        dep_features = deps['dioxus'].get('features', []) if isinstance(deps['dioxus'], dict) else []
        if 'fullstack' in dep_features or 'server' in features or 'fullstack' in features:
            raise ValueError('Dioxus fullstack ayrı sunucu dağıtım tarifi gerektirir; Windows masaüstü paketi için dioxus "desktop" özelliğini kullanın.')
        steps = [['dx', 'build', '--platform', 'web', '--release', '--locked']]
    elif mode == 'trunk':
        if not safe(root, 'index.html').is_file():
            raise ValueError('Trunk için kök index.html gerekli.')
        if (root / 'Trunk.toml').exists():
            config = read(root / 'Trunk.toml')
            if config.get('hooks') or config.get('build', {}).get('target', 'index.html') != 'index.html':
                raise ValueError('Trunk özel hook veya HTML hedefi desteklenmiyor.')
        steps = [['trunk', 'build', '--release', '--locked', '--dist', str(generated)]]
    elif mode == 'maturin':
        pyproject = read(root / 'pyproject.toml')
        if pyproject.get('build-system', {}).get('build-backend') != 'maturin':
            raise ValueError('Maturin build-backend bildirimi gerekli.')
        if pyproject.get('project', {}).get('version', version) != version:
            raise ValueError('Python ve Cargo kaynak sürümleri uyuşmuyor.')
        if pyproject.get('tool', {}).get('maturin', {}).get('manifest-path', 'Cargo.toml') != 'Cargo.toml':
            raise ValueError('Maturin özel manifest yolu desteklenmiyor.')
        steps = [['maturin', 'build', '--release', '--locked', '--manifest-path', str(manifest), '--out', str(generated)]]
    elif mode in ('napi', 'neon'):
        lib = doc.get('lib', {})
        lib_name = lib.get('name', name.replace('-', '_'))
        if not isinstance(lib_name, str) or not NAME.fullmatch(lib_name) or 'cdylib' not in lib.get('crate-type', []):
            raise ValueError('Node modülü için geçerli cdylib gerekli.')
        if not safe(root, lib.get('path', 'src/lib.rs')).is_file():
            raise ValueError('Node kütüphane kaynak dosyası eksik.')
        package = read(root / 'package.json', as_json=True)
        if package.get('version') != version:
            raise ValueError('Node ve Cargo kaynak sürümleri uyuşmuyor.')
        if mode == 'napi':
            if not (root / 'package-lock.json').is_file() or '@napi-rs/cli' not in package.get('devDependencies', {}):
                raise ValueError('NAPI için yerel CLI ve npm lockfile gerekli.')
            reject_reparse_path(root / 'package-lock.json')
            if any((root / f).exists() for f in ('yarn.lock', 'pnpm-lock.yaml', 'bun.lock', 'bun.lockb')):
                raise ValueError('NAPI için tek npm lockfile gerekli.')
            steps = [['npm.cmd', 'ci'], ['npx.cmd', '--no-install', 'napi', 'build', '--release', '--platform',
                      '--output-dir', str(generated), '--', '--locked']]
        else:
            steps = [['cargo', 'build', '--locked', '--release', '--lib', '--manifest-path', str(manifest),
                      '--target-dir', str(output / 'cargo-target')]]
            details['lib_name'] = lib_name
    else:
        if not cfg or cfg.name not in ('tauri.conf.json', 'tauri.conf.json5', 'Tauri.toml'):
            raise ValueError('Yerel Tauri bundler için desteklenen JSON, JSON5 veya TOML yapılandırması gerekli.')
        _validate_tauri_config_format(root, manifest, doc, cfg)
        bins = _bins(root, manifest, doc)
        if len(bins) != 1:
            raise ValueError('Yerel Tauri bundler tek Cargo bin hedefi gerektirir.')
        prefix, _, frontend = _tauri_steps(root, cfg, doc, bins[0], allow_bundle_inputs=True)
        config = _load_tauri_config(cfg)
        bundle_cfg = config.get('bundle', config.get('tauri', {}).get('bundle', {}))
        if not isinstance(bundle_cfg, dict):
            raise ValueError('Tauri bundle yapılandırması geçersiz.')
        if bundle_cfg.get('active') is False:
            raise ValueError('Tauri native NSIS/MSI için bundle.active etkin olmalı.')
        mode_cfg = bundle_cfg.get('windows', {}).get('webviewInstallMode', {'type': 'downloadBootstrapper'})
        if not isinstance(mode_cfg, dict) or mode_cfg.get('type') not in {'downloadBootstrapper', 'embedBootstrapper', 'offlineInstaller', 'fixedRuntime', 'skip'}:
            raise ValueError('Tauri WebView2 kurulum modu geçersiz.')
        details['webview_install_mode'] = mode_cfg['type']
        if mode_cfg['type'] == 'fixedRuntime':
            runtime = safe(cfg.parent, mode_cfg.get('path', ''))
            if not runtime.is_dir():
                raise ValueError('WebView2 fixedRuntime dizini bulunamadı.')
            from candidate_validation import _files_in
            from path_safety import reject_reparse_path
            runtime_files = _files_in(runtime)
            if not runtime_files or len(runtime_files) > 20000:
                raise ValueError('WebView2 fixedRuntime dosya sayısı geçersiz.')
            runtime_bytes = 0
            for item in runtime_files:
                reject_reparse_path(item)
                info = item.stat()
                if info.st_nlink != 1 or not item.is_file():
                    raise ValueError('WebView2 fixedRuntime içinde bağlantılı veya normal olmayan dosya reddedildi: ' + item.name)
                runtime_bytes += info.st_size
                if runtime_bytes > 2 * 1024**3:
                    raise ValueError('WebView2 fixedRuntime boyut sınırını aşıyor.')
            by_name = {item.name.casefold(): item for item in runtime_files}
            required = {'msedgewebview2.exe', 'msedge.dll', 'icudtl.dat', 'resources.pak'}
            missing = sorted(required - set(by_name))
            if missing:
                raise ValueError('WebView2 fixedRuntime klasörü eksik: ' + ', '.join(missing))
            from windows_pe_structure import validate_pe_structure
            runtime_arch = validate_pe_structure(by_name['msedgewebview2.exe'])
            if validate_pe_structure(by_name['msedge.dll'], dll=True) != runtime_arch:
                raise ValueError('WebView2 fixedRuntime EXE ve DLL mimarileri uyuşmuyor.')
            details['webview_fixed_runtime'] = {
                'path': runtime.relative_to(root).as_posix(),
                'file_count': len(runtime_files),
                'total_bytes': runtime_bytes,
            }
        # Native Tauri bundling understands declared resources and externalBin.
        # Validate every source path before the managed worker invokes Tauri CLI.
        from rust_windows_adapter import _tauri_resources, _tauri_sidecars
        resources = _tauri_resources(root, cfg, bundle_cfg)
        sidecars = _tauri_sidecars(root, cfg, bundle_cfg)
        details['resource_count'] = len(resources)
        details['sidecar_count'] = len(sidecars)
        details['sidecars'] = sidecars
        if bins[0]['features']:
            raise ValueError('Yerel Tauri bundler özel bin özellikleri henüz desteklenmiyor.')
        # Tauri itself runs the approved frontend hook. No duplicate npm build.
        steps = prefix
        # Prebuild Cargo tests need the frontend. Clear only the already-run hook
        # in the CLI config override; source file stays immutable.
        override = json.dumps({'build': {'beforeBuildCommand': None}}) if prefix else None
        bundle = mode.split('-')[1]
        command = ['cargo', 'tauri', 'build', '--bundles', bundle]
        if override:
            command += ['--config', override]
        steps.append([*command, '--', '--locked'])
        details['bundle'] = bundle
        details['exe_name'] = bins[0]['name']
        details['manifest_parent'] = manifest.parent.relative_to(root).as_posix()
        result['extra_tools'] = ['cargo-tauri']
        result['rust_tauri'] = True
        result['rust_frontend'] = frontend
        if prefix:
            result['extra_tools'].append('node')
    result.setdefault('extra_tools', []).extend(['cargo', 'rustc'])
    result.update(engine={'trunk':'Trunk / Cargo','maturin':'Maturin / Cargo','napi':'NAPI-RS / Cargo',
                         'neon':'Neon / Cargo','dioxus-web':'Dioxus CLI / Cargo','leptos-ssr':'Leptos SSR / Cargo','tauri-nsis':'Tauri / NSIS','tauri-msi':'Tauri / MSI'}[mode],
                  steps=steps, output_kind=MODES[mode], selected_recipe=recipe, rust_special=details)
    return result


def _wasm(path):
    with path.open('rb') as stream:
        if stream.read(8) != b'\x00asm\x01\x00\x00\x00':
            raise ValueError('Geçersiz WASM başlığı.')


def _wheel(path):
    from path_safety import validate_upload_relative_path
    with zipfile.ZipFile(path) as archive:
        infos = archive.infolist()
        if len(infos) > 10000 or sum(i.file_size for i in infos) > 1024**3:
            raise ValueError('Wheel boyut sınırı aşıldı.')
        names = set()
        for info in infos:
            validate_upload_relative_path(info.filename.rstrip('/'))
            if info.filename.casefold() in names or (info.external_attr >> 16) & 0o170000 == 0o120000 or info.flag_bits & 1:
                raise ValueError('Wheel içinde bağlantı, şifre veya çakışan yol.')
            names.add(info.filename.casefold())
        metadata = [n for n in names if n.endswith('.dist-info/wheel')]
        if len(metadata) != 1 or not all(metadata[0].rsplit('/',1)[0] + '/' + n in names for n in ('metadata','record')) or archive.testzip() is not None:
            raise ValueError('Wheel metaverisi veya bütünlüğü doğrulanamadı.')


def verify(root, files, kind):
    from rust_windows_adapter import verify_dll, verify_native_binary
    from path_safety import validate_upload_relative_path
    from local_source_prepare import _is_excluded
    for p in files:
        rel = p.relative_to(root)
        validate_upload_relative_path(rel.as_posix())
        if any(_is_excluded(part) for part in rel.parts):
            raise ValueError('Rust özel çıktısında yasak dosya: ' + rel.as_posix())
    if kind == WEB:
        wasm = [p for p in files if p.suffix.lower() == '.wasm']
        if root / 'index.html' not in files or not (root / 'index.html').stat().st_size or not wasm or not any(p.suffix.lower() in ('.js','.mjs') for p in files):
            raise ValueError('Web çıktısı HTML, JavaScript ve WASM içermeli.')
        for p in wasm:
            _wasm(p)
        if any(p.suffix.lower() in ('.exe','.dll','.node','.msi') for p in files):
            raise ValueError('Web çıktısında yerel Windows ikilisi olamaz.')
    elif kind == WHEEL:
        if len(files) != 1 or files[0].suffix.lower() != '.whl' or files[0].parent != root:
            raise ValueError('Tek bir wheel gerekli.')
        _wheel(files[0])
    elif kind == NODE:
        mods = [p for p in files if p.suffix.lower() == '.node']
        if len(mods) != 1 or any(p.suffix.lower() in ('.exe','.dll','.msi') for p in files):
            raise ValueError('Tek bir Windows Node modülü gerekli.')
        verify_dll(mods[0])
    elif kind == SERVER:
        exes = [p for p in files if p.parent == root and p.suffix.lower() == '.exe']
        site = root / 'site'
        wasm = [p for p in files if p.is_relative_to(site) and p.suffix.lower() == '.wasm']
        if len(exes) != 1 or not wasm or not any(p.is_relative_to(site) and p.suffix.lower() in ('.js','.mjs') for p in files):
            raise ValueError('Leptos SSR sunucu EXE, JS ve WASM site çıktısı gerekli.')
        verify_native_binary(exes[0])
        for p in wasm:
            _wasm(p)
        if any(p.suffix.lower() in ('.exe','.dll','.node','.msi') and p not in exes for p in files):
            raise ValueError('Leptos SSR site içinde yerel Windows ikilisi olamaz.')
    elif kind == BUNDLE:
        if len(files) != 1 or files[0].suffix.lower() not in ('.exe','.msi'):
            raise ValueError('Tek bir Tauri kurulum adayı gerekli.')
        if files[0].suffix.lower() == '.exe':
            verify_native_binary(files[0])
        else:
            with files[0].open('rb') as stream:
                if stream.read(8) != bytes.fromhex('d0cf11e0a1b11ae1'):
                    raise ValueError('MSI bileşik dosya başlığı geçersiz.')


def stage(root, work, planned):
    from candidate_validation import _files_in
    from path_safety import reject_reparse_path
    details = planned['rust_special']
    mode = details['mode']
    source = Path(details['output'])
    payload = work / 'rust-payload'
    payload.mkdir()
    if mode == 'neon':
        target = work / 'cargo-target'
        reject_reparse_path(target)
        name = details['lib_name'] + '.dll'
        matches = [p for p in [target/'release'/name, *(d/'release'/name for d in target.iterdir() if d.is_dir())] if p.is_file()]
        if len(matches) != 1:
            raise ValueError('Tek Neon DLL çıktısı gerekli.')
        reject_reparse_path(matches[0])
        shutil.copy2(matches[0], payload / (details['lib_name'] + '.node'))
    elif mode == 'leptos-ssr':
        bases = (work / 'cargo-target', root / 'target')
        candidates = [p for base in bases for p in (base / 'release' / details['exe_name'], base / 'server' / 'release' / details['exe_name']) if p.is_file()]
        sites = [base / 'site' for base in bases if (base / 'site').is_dir()]
        if len(candidates) != 1 or len(sites) != 1:
            raise ValueError('Tek taze Leptos sunucu ve site çıktısı gerekli.')
        reject_reparse_path(candidates[0])
        reject_reparse_path(sites[0])
        shutil.copy2(candidates[0], payload / candidates[0].name)
        for p in _files_in(sites[0]):
            dst = payload / 'site' / p.relative_to(sites[0])
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dst)
    elif mode == 'dioxus-web':
        # DX 0.7 public tree only; never bundle its intermediate compiler files.
        candidates = [base for parent in (work / 'cargo-target', root / 'target')
                      for base in (parent / 'dx').glob('*/release/web/public') if base.is_dir()]
        if len(candidates) != 1:
            raise ValueError('Tek Dioxus public web çıktısı gerekli.')
        reject_reparse_path(candidates[0])
        for p in _files_in(candidates[0]):
            dst = payload / p.relative_to(candidates[0])
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dst)
    elif mode.startswith('tauri-'):
        target = work / 'cargo-target'
        reject_reparse_path(target)
        bundle = details['bundle']
        suffix = '.exe' if bundle == 'nsis' else '.msi'
        matches = []
        for base in (target, *(p for p in target.iterdir() if p.is_dir())):
            folder = base / 'release' / 'bundle' / bundle
            reject_reparse_path(folder, allow_missing=True)
            if folder.is_dir():
                matches += [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == suffix]
        if len(matches) != 1:
            raise ValueError('Tek taze Tauri kurulum çıktısı gerekli.')
        reject_reparse_path(matches[0])
        shutil.copy2(matches[0], payload / matches[0].name)
    else:
        reject_reparse_path(source)
        for p in _files_in(source):
            dst = payload / p.relative_to(source)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dst)
    verify(payload, _files_in(payload), planned['output_kind'])
    return payload
