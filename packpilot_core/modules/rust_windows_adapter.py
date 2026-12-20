"""Read-only Cargo/Tauri planning and bounded Windows payload staging.

Only declared binary targets are eligible; execution stays in generic_exe's
existing authorized worker. No cargo metadata, hooks, downloads or shell commands
are run while inspecting an untrusted source.
"""
from pathlib import Path, PurePosixPath
import fnmatch
import json
import os
import re
import shutil
import tomllib

from path_safety import reject_reparse_path, validate_upload_relative_path

NAME = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_-]{0,127}\Z')
SKIP = {'.git', 'target', 'node_modules', 'build', 'dist', '.venv', 'venv', '__pycache__'}
TARGET = 'rust-windows-payload-candidate'
LIBRARY = 'rust-library-archive-candidate'
WASM = 'rust-wasm-archive-candidate'
from rust_special_adapter import KINDS as SPECIAL_KINDS
ARCHIVES = {LIBRARY, WASM, *SPECIAL_KINDS}
SUPPORTED_KINDS = {TARGET, *ARCHIVES}
LIMIT = 256 * 1024


def safe(root, value):
    if not isinstance(value, str) or not value or '\\' in value or ':' in value:
        raise ValueError('Rust kaynak yolu güvenli değil.')
    p = PurePosixPath(value)
    if p.is_absolute() or '..' in p.parts or not p.parts or any(x.casefold() in SKIP or x.endswith((' ', '.')) for x in p.parts):
        raise ValueError('Rust kaynak yolu güvenli değil: ' + value)
    validate_upload_relative_path(value)
    path = root.joinpath(*p.parts)
    reject_reparse_path(path)
    return path


def read(path, *, as_json=False):
    reject_reparse_path(path)
    if not path.is_file() or path.stat().st_size > LIMIT:
        raise ValueError('Rust tarifi eksik veya çok büyük: ' + path.name)
    result = (json.loads(path.read_text(encoding='utf-8-sig')) if as_json else
              tomllib.loads(path.read_text(encoding='utf-8-sig')))
    if not isinstance(result, dict):
        raise ValueError('Rust tarifi nesne olmalı.')
    return result


def _tauri_manifest(root):
    root = Path(root).absolute()
    candidates = []
    from rust_source_context import manifest_for_root
    manifest = manifest_for_root(root, _rust_settings(root))
    explicit = _rust_settings(root).get('manifest') is not None
    bases = ((manifest.parent,) if explicit and manifest else
             (root, root / 'src-tauri') if manifest is None or manifest.parent in (root, root / 'src-tauri') else (manifest.parent,))
    for base in bases:
        for name in ('tauri.conf.json', 'tauri.conf.json5', 'Tauri.toml'):
            cfg = base / name
            if cfg.is_file() and (base / 'Cargo.toml').is_file():
                reject_reparse_path(cfg)
                candidates.append(cfg)
    if len(candidates) > 1:
        raise ValueError('Birden fazla Tauri yapılandırması var.')
    return candidates[0] if candidates else None


def is_tauri(root):
    """Canonical desktop root, also used by technology detection."""
    root = Path(root)
    try:
        return _tauri_manifest(root) is not None
    except (OSError, ValueError):
        return False


def _manifest_paths(root, base):
    manifest = base / 'Cargo.toml'
    doc = read(manifest)
    paths = [manifest]
    workspace = doc.get('workspace')
    if workspace is None:
        return paths
    if not isinstance(workspace, dict):
        raise ValueError('Cargo workspace geçersiz.')
    patterns = workspace.get('members', [])
    excludes = workspace.get('exclude', [])
    if not isinstance(patterns, list) or not isinstance(excludes, list):
        raise ValueError('Cargo workspace üyeleri geçersiz.')
    for pattern in [*patterns, *excludes]:
        if (not isinstance(pattern, str) or not pattern or ':' in pattern or '\\' in pattern
                or PurePosixPath(pattern).is_absolute() or '..' in PurePosixPath(pattern).parts
                or '**' in pattern or any(p in SKIP for p in PurePosixPath(pattern).parts)):
            raise ValueError('Workspace yolu için açık, güvenli üye listesi gerekli.')
    for pattern in patterns:
        matches = [base]
        for part in PurePosixPath(pattern).parts:
            next_matches = []
            for parent in matches:
                reject_reparse_path(parent)
                if not parent.is_dir():
                    continue
                for folder in sorted(parent.glob(part)):
                    reject_reparse_path(folder)
                    if folder.is_dir():
                        next_matches.append(folder)
                    if len(next_matches) > 128:
                        raise ValueError('Cargo workspace üye sınırı aşıldı.')
            matches = next_matches
        if not matches:
            raise ValueError('Workspace üyesi bulunamadı: ' + pattern)
        for folder in matches:
            relative = folder.relative_to(base).as_posix()
            if any(fnmatch.fnmatchcase(relative, item) for item in excludes):
                continue
            reject_reparse_path(folder)
            candidate = folder / 'Cargo.toml'
            reject_reparse_path(candidate)
            if not candidate.is_file():
                raise ValueError('Workspace üyesinde Cargo.toml yok: ' + relative)
            if candidate not in paths:
                paths.append(candidate)
            if len(paths) > 128:
                raise ValueError('Cargo workspace üye sınırı aşıldı.')
    return paths


def _rust_settings(root):
    config = next((root / n for n in ('packpilot-package.json', 'pilotage-package.json') if (root / n).is_file()), None)
    if not config:
        return {}
    settings = read(config, as_json=True).get('rust', {})
    if not isinstance(settings, dict):
        raise ValueError('rust paket ayarı nesne olmalı.')
    return settings


def _library(root, manifest, doc, artifact):
    package = doc.get('package')
    lib = doc.get('lib')
    if not isinstance(package, dict) or not isinstance(lib, dict):
        return []
    crate_types = lib.get('crate-type', [])
    if not isinstance(crate_types, list) or 'cdylib' not in crate_types:
        return []
    name = lib.get('name', str(package.get('name', '')).replace('-', '_'))
    package_name = package.get('name')
    if not isinstance(name, str) or not NAME.fullmatch(name) or not isinstance(package_name, str) or not NAME.fullmatch(package_name):
        raise ValueError('Cargo kütüphane adı geçersiz.')
    if not safe(manifest.parent, lib.get('path', 'src/lib.rs')).is_file():
        raise ValueError('Cargo kütüphane giriş dosyası bulunamadı.')
    deps = doc.get('dependencies', {})
    if isinstance(deps, dict) and {str(v.get('package', k) if isinstance(v, dict) else k).lower().replace('_', '-') for k,v in deps.items()} & {'pyo3', 'napi', 'neon'}:
        raise ValueError('PyO3/NAPI/Neon kütüphanesi özel dil paketi gerektirir; ham DLL olarak teslim edilmez.')
    rel = manifest.relative_to(root).as_posix()
    return [{'recipe': rel + '#' + artifact + ':' + name, 'manifest': rel, 'name': name,
             'package': package_name, 'features': [], 'artifact': artifact}]


def _bins(root, manifest, doc):
    package = doc.get('package')
    if not isinstance(package, dict):
        return []
    name = package.get('name')
    if not isinstance(name, str) or not NAME.fullmatch(name):
        raise ValueError('Cargo paket adı geçersiz.')
    declarations = doc.get('bin', [])
    if not isinstance(declarations, list):
        raise ValueError('Cargo bin bildirimi geçersiz.')
    found = {}
    for item in declarations:
        if not isinstance(item, dict) or not NAME.fullmatch(str(item.get('name', ''))):
            raise ValueError('Cargo bin hedef adı geçersiz.')
        bin_name = item['name']
        if bin_name in found:
            raise ValueError('Yinelenen Cargo bin hedefi.')
        if 'path' in item:
            if not safe(manifest.parent, item['path']).is_file():
                raise ValueError('Cargo bin giriş dosyası bulunamadı.')
        required = item.get('required-features', [])
        if not isinstance(required, list) or any(not isinstance(x, str) or not NAME.fullmatch(x) for x in required):
            raise ValueError('Cargo required-features geçersiz.')
        found[bin_name] = required
    if package.get('autobins', True) is not False:
        if (manifest.parent / 'src/main.rs').is_file():
            reject_reparse_path(manifest.parent / 'src/main.rs')
            found.setdefault(name, [])
        bin_dir = manifest.parent / 'src/bin'
        if bin_dir.is_dir():
            reject_reparse_path(bin_dir)
            for file in sorted(bin_dir.iterdir()):
                reject_reparse_path(file)
                entry = file / 'main.rs' if file.is_dir() else file
                if entry.is_file() and entry.suffix == '.rs':
                    reject_reparse_path(entry)
                    candidate = file.name if file.is_dir() else file.stem
                    if NAME.fullmatch(candidate):
                        found.setdefault(candidate, [])
    rel = manifest.relative_to(root).as_posix()
    return [{'recipe': rel + '#' + target, 'manifest': rel, 'name': target,
             'package': name, 'features': features, 'artifact': 'exe'} for target, features in sorted(found.items())]


def inspect(root):
    root = Path(root).absolute()
    reject_reparse_path(root)
    cfg = _tauri_manifest(root)
    from rust_source_context import manifest_for_root
    manifest = manifest_for_root(root, _rust_settings(root))
    base = cfg.parent if cfg else manifest.parent if manifest else root
    if cfg and base != root and (root / 'Cargo.toml').is_file():
        # Normal workspace enclosing src-tauri is supported by the root lock;
        # unrelated mixed roots require a selected component instead.
        paths = _manifest_paths(root, root)
        if base / 'Cargo.toml' not in paths:
            raise ValueError('Tauri bileşeni Cargo workspace üyesi değil.')
        lock = root / 'Cargo.lock'
        paths = [base / 'Cargo.toml']
    else:
        paths = _manifest_paths(root, base)
        lock = base / 'Cargo.lock'
    artifact = _rust_settings(root).get('artifact', 'exe')
    if artifact not in ('exe', 'dll', 'wasm') or (cfg and artifact != 'exe'):
        raise ValueError('Rust artifact seçimi geçersiz; Tauri yalnız masaüstü EXE olarak desteklenir.')
    candidates = [row for path in paths for row in (_bins(root, path, read(path)) if artifact == 'exe' else _library(root, path, read(path), artifact))]
    if len(candidates) > 256:
        raise ValueError('Cargo hedef sayısı sınırı aşıldı.')
    return candidates, lock, cfg


def recipes(root):
    try:
        from rust_special_adapter import detect
        if detect(root):
            return plan(root, Path(root).parent / '.packpilot-rust-preview')['recipe_candidates']
        return [row['recipe'] for row in inspect(root)[0]]
    except (OSError, ValueError):
        return []


def tauri_frontend_root(root, cfg):
    root = Path(root).absolute()
    cfg = Path(cfg).absolute()
    frontend = cfg.parent.parent if cfg.parent.name == 'src-tauri' else cfg.parent
    if not frontend.is_relative_to(root):
        raise ValueError('Tauri frontend proje kökü dışında.')
    reject_reparse_path(frontend)
    return frontend


def _tauri_resources(root, cfg, bundle):
    """Collect declared Tauri 1/2 bundle.resources as validated (src_rel, dst_rel) pairs."""
    raw = bundle.get('resources')
    if not raw:
        return []
    entries = []
    if isinstance(raw, list):
        for item in raw:
            if not isinstance(item, str) or not item.strip():
                raise ValueError('Tauri kaynak bildirimi geçersiz.')
            entries.append((item.strip(), None))
    elif isinstance(raw, dict):
        for src_pat, dst_rel in raw.items():
            if not isinstance(src_pat, str) or not src_pat.strip() or not isinstance(dst_rel, str):
                raise ValueError('Tauri kaynak eşlemesi geçersiz.')
            entries.append((src_pat.strip(), dst_rel.strip()))
    else:
        raise ValueError('Tauri bundle.resources liste veya sözlük olmalı.')
    if len(entries) > 128:
        raise ValueError('Tauri kaynak sayısı sınırı aşıldı.')
    resolved = []
    base = cfg.parent
    for src_spec, dst_rel in entries:
        if '\\' in src_spec or ':' in src_spec or src_spec.startswith('/'):
            raise ValueError('Tauri kaynak yolu güvenli değil: ' + src_spec)
        if any(ch in src_spec for ch in ('*', '?', '[')):
            # Bounded glob under cfg.parent without escaping root.
            matches = sorted(base.glob(src_spec))
            if not matches:
                raise ValueError('Tauri kaynak deseni eşleşmedi: ' + src_spec)
            for match in matches:
                resolved_match = Path(os.path.abspath(match))
                if not resolved_match.is_relative_to(root):
                    raise ValueError('Tauri kaynağı proje kökü dışında: ' + src_spec)
                reject_reparse_path(resolved_match)
                resolved.append((resolved_match.relative_to(root).as_posix(), dst_rel))
        else:
            candidate = Path(os.path.abspath(base / src_spec))
            if not candidate.is_relative_to(root):
                raise ValueError('Tauri kaynağı proje kökü dışında: ' + src_spec)
            reject_reparse_path(candidate)
            if not candidate.exists():
                raise ValueError('Tauri kaynağı bulunamadı: ' + src_spec)
            resolved.append((candidate.relative_to(root).as_posix(), dst_rel))
    return resolved


def _merge_tauri_json(base: dict, override: dict) -> dict:
    merged = dict(base)
    for key, value in override.items():
        if value is None:
            merged.pop(key, None)
        elif isinstance(value, dict):
            merged[key] = _merge_tauri_json(merged.get(key) if isinstance(merged.get(key), dict) else {}, value)
        else:
            merged[key] = value
    return merged


def _strict_json_object(text, *, json5_format=False):
    """Use a real parser; reject duplicate keys, non-finite values and non-objects."""
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError('Tauri yapılandırmasında yinelenen alan: ' + key)
            result[key] = value
        return result
    def invalid_constant(value):
        raise ValueError('Tauri yapılandırmasında sonlu olmayan sayı: ' + value)
    if json5_format:
        try:
            import json5
        except ImportError as exc:
            raise ValueError('JSON5 yapılandırması için json5 içeren tam PackPilot kurulumu gerekli.') from exc
        data = json5.loads(text, allow_duplicate_keys=False, object_pairs_hook=pairs,
                           parse_constant=invalid_constant)
    else:
        data = json.loads(text, object_pairs_hook=pairs, parse_constant=invalid_constant)
    if not isinstance(data, dict):
        raise ValueError('Tauri yapılandırması nesne olmalı.')
    # Reject overflows like 1e999 as well as explicit Infinity and NaN.
    json.dumps(data, allow_nan=False)
    return data


def _parse_json5_safe(text: str) -> dict:
    return _strict_json_object(text, json5_format=True)


def _read_tauri_file(path: Path) -> dict:
    reject_reparse_path(path)
    if not path.is_file() or path.stat().st_nlink != 1 or path.stat().st_size > LIMIT:
        raise ValueError('Tauri yapılandırması eksik, bağlantılı veya çok büyük: ' + path.name)
    text = path.read_text(encoding='utf-8-sig')
    if path.suffix.lower() == '.toml':
        data = tomllib.loads(text)
        # Tauri config uses JSON-like values; dates and non-finite floats are not supported.
        try:
            json.dumps(data, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError('Tauri TOML yapılandırması JSON uyumlu değerler içermeli.') from exc
        return data
    return _strict_json_object(text, json5_format=path.suffix.lower() == '.json5')


def _tauri_config_names(base_name, other_names):
    overlays = sorted(n for n in other_names if n != base_name and n.casefold().startswith('tauri.')
                      and PurePosixPath(n).suffix.lower() in {'.json', '.json5', '.toml'})
    names = {'tauri.conf.json': {'tauri.windows.conf.json', 'tauri.windows.conf.json5'},
             'tauri.conf.json5': {'tauri.windows.conf.json', 'tauri.windows.conf.json5'},
             'Tauri.toml': {'Tauri.windows.toml'}}
    if len(overlays) > 1 or any(n not in names.get(base_name, set()) for n in overlays):
        raise ValueError('Tauri platform yapılandırma birleştirmesi henüz desteklenmiyor.')
    return [base_name, *overlays]


def tauri_config_files(cfg):
    """One canonical config plus at most one matching Windows override.

    Unrecognized platform combinations are still rejected rather than guessed.
    """
    cfg = Path(cfg)
    return [cfg.with_name(n) for n in _tauri_config_names(cfg.name, (p.name for p in cfg.parent.iterdir()))]


def _normalize_tauri_toml(data):
    """Normalize Tauri's documented kebab-case TOML keys to config field names.

    Only known Tauri schema keys are rewritten. Plugin payloads and arbitrary
    resource-map keys are left untouched.
    """
    def rename(mapping, aliases):
        if not isinstance(mapping, dict):
            return mapping
        result = dict(mapping)
        for old, new in aliases.items():
            if old in result:
                if new in result:
                    raise ValueError(f'Tauri TOML alanı yinelenmiş: {old}/{new}')
                result[new] = result.pop(old)
        return result

    top = rename(data, {'product-name': 'productName', 'main-binary-name': 'mainBinaryName'})
    if isinstance(top.get('package'), dict):
        top['package'] = rename(top['package'], {'product-name': 'productName'})
    build_aliases = {
        'before-build-command': 'beforeBuildCommand',
        'before-dev-command': 'beforeDevCommand',
        'before-bundle-command': 'beforeBundleCommand',
        'dev-url': 'devUrl', 'frontend-dist': 'frontendDist',
        'additional-watch-folders': 'additionalWatchFolders',
        'remove-unused-commands': 'removeUnusedCommands',
    }
    if isinstance(top.get('build'), dict):
        top['build'] = rename(top['build'], build_aliases)

    bundle_aliases = {
        'short-description': 'shortDescription', 'long-description': 'longDescription',
        'license-file': 'licenseFile', 'external-bin': 'externalBin',
        'create-updater-artifacts': 'createUpdaterArtifacts',
    }
    windows_aliases = {
        'webview-install-mode': 'webviewInstallMode',
        'minimum-webview2-version': 'minimumWebview2Version',
        'bundle-vc-runtime': 'bundleVCRuntime', 'allow-downgrades': 'allowDowngrades',
        'certificate-thumbprint': 'certificateThumbprint',
        'digest-algorithm': 'digestAlgorithm', 'sign-command': 'signCommand',
        'timestamp-url': 'timestampUrl',
    }

    def normalize_bundle(value):
        if not isinstance(value, dict):
            return value
        bundle = rename(value, bundle_aliases)
        if isinstance(bundle.get('windows'), dict):
            bundle['windows'] = rename(bundle['windows'], windows_aliases)
        return bundle

    if 'bundle' in top:
        top['bundle'] = normalize_bundle(top['bundle'])
    if isinstance(top.get('tauri'), dict):
        legacy = dict(top['tauri'])
        if 'bundle' in legacy:
            legacy['bundle'] = normalize_bundle(legacy['bundle'])
        top['tauri'] = legacy
    return top


def _load_tauri_config(cfg, *, portable_only=False):
    configs = tauri_config_files(cfg)
    config = _read_tauri_file(configs[0])
    if configs[0].suffix.lower() == '.toml':
        config = _normalize_tauri_toml(config)
    for overlay in configs[1:]:
        extra = _read_tauri_file(overlay)
        if overlay.suffix.lower() == '.toml':
            extra = _normalize_tauri_toml(extra)
        config = _merge_tauri_json(config, extra)
    return config


def tauri_version_reference(root, config, value):
    """Resolve only the selected frontend package or a dedicated version JSON.

    Never resolve arbitrary package manifests, URLs or paths outside the source.
    """
    from rust_release_version import SEMVER
    if isinstance(value, str) and SEMVER.fullmatch(value):
        return None
    if not isinstance(value, str) or not value or '\\' in value or ':' in value:
        raise ValueError('Tauri sürüm alanı açık SemVer veya güvenli JSON dosyası olmalı.')
    root, config = Path(root).absolute(), Path(config).absolute()
    frontend = tauri_frontend_root(root, config) / 'package.json'
    if value == '../package.json' and config.parent.name == 'src-tauri':
        path = frontend
    else:
        rel = PurePosixPath(value)
        if rel.is_absolute() or '..' in rel.parts or rel.suffix != '.json':
            raise ValueError('Tauri sürüm referansı güvenli değil.')
        path = safe(root, (config.parent / rel).relative_to(root).as_posix())
    reject_reparse_path(path)
    doc = _read_tauri_file(path)
    if path != frontend and set(doc) != {'version'}:
        raise ValueError('Tauri sürüm referansı yalnız seçili frontend package.json veya tek sürüm alanlı JSON olabilir.')
    if not isinstance(doc.get('version'), str) or not SEMVER.fullmatch(doc['version']):
        raise ValueError('Tauri sürüm referansında geçerli SemVer gerekli.')
    return path


def _tauri_sidecars(root, cfg, bundle):
    raw = bundle.get('externalBin')
    if not raw:
        return []
    if not isinstance(raw, list) or len(raw) > 32:
        raise ValueError('Tauri externalBin listesi geçersiz.')
    resolved = []
    base = cfg.parent
    for entry in raw:
        if not isinstance(entry, str) or not entry.strip() or '\\' in entry or ':' in entry or entry.startswith('/'):
            raise ValueError('Tauri sidecar yolu güvenli değil: ' + str(entry))
        stem = entry.strip()
        candidates = (
            base / (stem + '-x86_64-pc-windows-msvc.exe'),
            base / (stem + '-i686-pc-windows-msvc.exe'),
            base / (stem + '-aarch64-pc-windows-msvc.exe'),
            base / (stem + '.exe'),
        )
        found = [Path(os.path.abspath(p)) for p in candidates if p.is_file()]
        if len(found) != 1:
            raise ValueError('Tauri sidecar için tek Windows EXE bulunamadı: ' + stem)
        sidecar = found[0]
        if not sidecar.is_relative_to(root):
            raise ValueError('Tauri sidecar proje kökü dışında: ' + stem)
        reject_reparse_path(sidecar)
        from windows_pe_structure import validate_pe_structure
        observed = validate_pe_structure(sidecar)
        suffix_arch = next((arch for triple, arch in (
            ('x86_64-pc-windows-msvc', 'x64'),
            ('i686-pc-windows-msvc', 'x86'),
            ('aarch64-pc-windows-msvc', 'arm64'),
        ) if sidecar.name.casefold().endswith('-' + triple + '.exe')), None)
        if suffix_arch is not None and observed != suffix_arch:
            raise ValueError('Tauri sidecar PE mimarisi hedef üçlü adıyla uyuşmuyor: ' + stem)
        resolved.append(sidecar.relative_to(root).as_posix())
    return resolved


def _tauri_steps(root, cfg, doc, selected, *, portable_only=False, allow_bundle_inputs=False):
    if cfg.name not in ('tauri.conf.json', 'tauri.conf.json5', 'Tauri.toml'):
        raise ValueError('Tauri JSON5/TOML yapılandırması için ayrı doğrulanmış tarif gerekli.')
    config = _load_tauri_config(cfg, portable_only=portable_only)
    build = config.get('build', {})
    bundle = config.get('bundle', config.get('tauri', {}).get('bundle', {}))
    if not isinstance(build, dict) or not isinstance(bundle, dict):
        raise ValueError('Tauri build/bundle yapılandırması geçersiz.')
    if not portable_only and not allow_bundle_inputs and (bundle.get('resources') or bundle.get('externalBin')):
        raise ValueError('Tauri özel kaynak, sidecar, runner veya özellik tarifi için ayrı adaptör gerekli.')
    if any(build.get(key) for key in ('beforeBundleCommand', 'features', 'runner')):
        raise ValueError('Tauri özel kaynak, sidecar, runner veya özellik tarifi için ayrı adaptör gerekli.')
    if config.get('mainBinaryName') not in (None, selected['name']):
        raise ValueError('Tauri özel binary adı henüz desteklenmiyor.')
    # For a standard frontend, translate only the known hook into explicit argv.
    # npm lifecycle scripts run only in the existing user-authorized worker.
    hook = build.get('beforeBuildCommand')
    steps = []
    if hook:
        # Standard Tauri projects keep package.json beside src-tauri, not at
        # the top of an enclosing repository. Never search arbitrary ancestors.
        frontend_root = tauri_frontend_root(root, cfg)
        if hook != 'npm run build' or not (frontend_root / 'package.json').is_file():
            raise ValueError('Tauri frontend hook yalnız açık npm run build tarifiyle destekleniyor.')
        package = read(frontend_root / 'package.json', as_json=True)
        scripts = package.get('scripts', {})
        if not isinstance(scripts, dict) or not scripts.get('build'):
            raise ValueError('Tauri frontend build betiği bulunamadı.')
        if (not (frontend_root / 'package-lock.json').is_file() or any((frontend_root / f).exists() for f in ('yarn.lock', 'pnpm-lock.yaml', 'bun.lock', 'bun.lockb'))
                or str(package.get('packageManager', 'npm')).split('@')[0] != 'npm'):
            raise ValueError('Tauri frontend için tek npm lockfile gerekli.')
        reject_reparse_path(frontend_root / 'package-lock.json')
        if frontend_root != root:
            relative = frontend_root.relative_to(root).as_posix()
            validate_upload_relative_path(relative)
            # --prefix selects the package root without changing the approved
            # worker's source boundary or invoking a shell hook.
            prefix = ['--prefix', './' + relative]
        else:
            prefix = []
        steps = [['npm.cmd', *prefix, 'ci']]
        if portable_only:
            if isinstance(scripts.get('typecheck'), str) and scripts['typecheck'].strip():
                steps.append(['npm.cmd', *prefix, 'run', 'typecheck'])
            if isinstance(scripts.get('test'), str) and scripts['test'].strip() and 'no test specified' not in scripts['test'].casefold():
                steps.append(['npm.cmd', *prefix, 'test'])
        steps.append(['npm.cmd', *prefix, 'run', 'build'])
    frontend = build.get('frontendDist', build.get('distDir'))
    if not isinstance(frontend, str) or not frontend or '\\' in frontend or ':' in frontend:
        raise ValueError('Tauri yerel frontend çıktı yolu gerekli.')
    from pathlib import Path
    path = Path(os.path.abspath(cfg.parent / frontend))
    if not path.is_relative_to(root) or path == root:
        raise ValueError('Tauri frontend yolu proje dışında.')
    reject_reparse_path(path, allow_missing=bool(hook))
    if not hook:
        from local_source_prepare import _is_excluded
        if not path.is_dir() or any(_is_excluded(part) for part in path.relative_to(root).parts):
            raise ValueError('Tauri statik frontend klasörü kaynak kopyasına alınabilir olmalı; dist/build için açık frontend build tarifi gerekli.')
    features = doc.get('features', {})
    deps = doc.get('dependencies', {})
    if not isinstance(features, dict) or not isinstance(deps, dict) or 'tauri' not in deps:
        raise ValueError('Tauri Cargo bağımlılığı doğrulanamadı.')
    feature = 'custom-protocol' if 'custom-protocol' in features else 'tauri/custom-protocol'
    return steps, feature, path.relative_to(root).as_posix()


def plan(root, output, selected_recipe=None, *, portable_only=False):
    result = {'technology': 'rust', 'engine': None, 'steps': [], 'output_kind': None,
              'candidate_only': True, 'release_eligible': False, 'issues': [],
              'recipe_candidates': [], 'selection_required': False, 'selected_recipe': None}
    try:
        root, output = Path(root).absolute(), Path(output).absolute()
        from rust_special_adapter import detect, plan as special_plan
        mode = detect(root)
        if mode:
            return special_plan(root, output, mode, selected_recipe, result)
        candidates, lock, config = inspect(root)
        result['recipe_candidates'] = [row['recipe'] for row in candidates]
        if not candidates:
            raise ValueError('Windows çalıştırılabilir Cargo bin hedefi yok. WASM/DLL/Wheel/Node modülü ayrı paketleme adaptörü gerektirir.')
        if selected_recipe is None and len(candidates) != 1:
            result['selection_required'] = True
            raise ValueError('Birden fazla Cargo bin hedefi var; derlenecek hedefi seçin.')
        selected = next((row for row in candidates if row['recipe'] == (selected_recipe or candidates[0]['recipe'])), None)
        if selected is None:
            raise ValueError('Seçilen Cargo tarifi kaynakta yok.')
        reject_reparse_path(lock, allow_missing=True)
        if not lock.is_file():
            raise ValueError('Tekrarlanabilir Rust derlemesi için Cargo.lock gerekli.')
        manifest = safe(root, selected['manifest'])
        doc = read(manifest)
        cargo_source_inputs(root, [manifest, lock.with_name('Cargo.toml')])
        deps = doc.get('dependencies', {})
        dep_names = {str(value.get('package', key) if isinstance(value, dict) else key).lower().replace('_', '-') for key, value in deps.items()} if isinstance(deps, dict) else set()
        if not config and 'tauri' in dep_names:
            raise ValueError('Tauri yapılandırması yok; ham Cargo EXE olarak paketlenemez.')
        web_only = 'yew' in dep_names or (root / 'Trunk.toml').is_file()
        if isinstance(deps, dict):
            for key, value in deps.items():
                if isinstance(value, dict) and isinstance(value.get('features'), list):
                    name = str(value.get('package', key)).lower().replace('_', '-')
                    selected_features = set(x for x in value['features'] if isinstance(x, str))
                    if name == 'dioxus' and 'web' in selected_features and 'desktop' not in selected_features:
                        web_only = True
                    if name == 'leptos' and 'csr' in selected_features and 'ssr' not in selected_features:
                        web_only = True
        if selected['artifact'] == 'exe' and not config and web_only:
            raise ValueError('Rust web uygulaması için Trunk/WASM dağıtım tarifi gerekli; Windows EXE tahmin edilmedi.')
        prefix = []
        features = list(selected['features'])
        engine = 'Cargo'
        frontend = None
        tauri_resources = []
        tauri_sidecars = []
        if config:
            prefix, feature, frontend = _tauri_steps(
                root, config, doc, selected, portable_only=portable_only)
            if portable_only:
                cfg_doc = _load_tauri_config(config, portable_only=True)
                bundle = cfg_doc.get('bundle', cfg_doc.get('tauri', {}).get('bundle', {}))
                if isinstance(bundle, dict):
                    if bundle.get('resources'):
                        tauri_resources = _tauri_resources(root, config, bundle)
                    if bundle.get('externalBin'):
                        tauri_sidecars = _tauri_sidecars(root, config, bundle)
            features.append(feature)
            engine = 'Tauri / Cargo'
        artifact = selected['artifact']
        command = ['cargo', 'build', '--locked', '--release', '--manifest-path', str(manifest),
                   '--package', selected['package']]
        command += ['--bin', selected['name']] if artifact == 'exe' else ['--lib']
        if artifact == 'wasm':
            command += ['--target', 'wasm32-unknown-unknown']
        command += ['--target-dir', str(output / 'cargo-target')]
        if features:
            command += ['--features', ','.join(sorted(set(features)))]
        result.update(engine=engine, steps=[*prefix, command], output_kind={'exe': TARGET, 'dll': LIBRARY, 'wasm': WASM}[artifact],
                      selected_recipe=selected['recipe'], rust_target=selected,
                      rust_tauri=bool(config), rust_frontend=frontend,
                      rust_tauri_resources=tauri_resources,
                      rust_tauri_sidecars=tauri_sidecars,
                      portable_only=bool(portable_only),
                      extra_tools=['rustc', *(['node'] if prefix else [])])
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        result['issues'].append(str(exc))
    return result


def declared_version(root, selected_recipe=None):
    root = Path(root).absolute()
    from rust_special_adapter import detect, identity
    mode = detect(root)
    if mode:
        return identity(root, mode)[3]
    from rust_electron_adapter import try_selected as _electron_pair
    if _electron_pair(root):
        value = read(root / 'Cargo.toml').get('package', {}).get('version')
        return value if isinstance(value, str) else None
    rows, _, config = inspect(root)
    if selected_recipe is not None:
        rows = [row for row in rows if row['recipe'] == selected_recipe]
    manifests = {row['manifest'] for row in rows}
    if len(manifests) != 1:
        return None
    if config:
        metadata = _load_tauri_config(config)
        package = metadata.get('package', {})
        version = metadata.get('version') or (package.get('version') if isinstance(package, dict) else None)
        if version is not None:
            reference = tauri_version_reference(root, config, version)
            return _read_tauri_file(reference)['version'] if reference else version
    value = read(root / next(iter(manifests))).get('package', {}).get('version')
    if isinstance(value, dict) and value.get('workspace') is True:
        manifest = inspect(root)[1].with_name('Cargo.toml')
        value = read(manifest).get('workspace', {}).get('package', {}).get('version')
    return value if isinstance(value, str) else None


def _rust_sources(root, manifests):
    files = set()
    for manifest in manifests:
        for parent, dirs, names in os.walk(manifest.parent, followlinks=False):
            current = Path(parent)
            dirs[:] = [d for d in dirs if d.casefold() not in SKIP and not (current / d).is_symlink() and not (current / d).is_junction()]
            for name in names:
                p = current / name
                if name.endswith('.rs') or name in ('Cargo.toml', 'Cargo.lock', 'rust-toolchain', 'rust-toolchain.toml', 'config.toml', 'config', 'tauri.conf.json'):
                    reject_reparse_path(p)
                    if p.is_file():
                        files.add(p)
    return files


def cargo_source_inputs(root, manifests):
    """Collect local Cargo path dependencies without probing outside the root.

    This is static input evidence, not a sandbox for Cargo/build.rs. Inspect all
    dependency tables (including target-specific, workspace, patch, replace).
    """
    from local_source_prepare import _is_excluded
    from rust_source_context import check_includes
    from pathlib import PureWindowsPath
    root = Path(root).absolute()
    pending = list(manifests)
    seen = set()
    def local_manifest(parent, raw):
        if not isinstance(raw, str) or not raw or '\x00' in raw:
            raise ValueError('Cargo path bağımlılığı geçersiz.')
        win = PureWindowsPath(raw)
        rel = PurePosixPath(raw.replace('\\', '/'))
        if win.drive or win.root or rel.is_absolute():
            raise ValueError('Cargo path bağımlılığı kaynak kökü dışında: ' + raw)
        stack = list(parent.relative_to(root).parts)
        for part in rel.parts:
            if part == '..':
                if not stack:
                    raise ValueError('Cargo path bağımlılığı kaynak kökü dışında: ' + raw)
                stack.pop()
            else:
                stack.append(part)
        relative = '/'.join([*stack, 'Cargo.toml'])
        validate_upload_relative_path(relative)
        if any(_is_excluded(part) or part.casefold() in SKIP for part in stack):
            raise ValueError('Cargo path bağımlılığı kaynak kopyası dışında: ' + raw)
        return reject_reparse_path(root / relative)
    def dependency_tables(doc):
        scopes = [doc]
        if isinstance(doc.get('workspace'), dict):
            scopes.append(doc['workspace'])
        targets = doc.get('target', {})
        if isinstance(targets, dict):
            scopes.extend(value for value in targets.values() if isinstance(value, dict))
        for scope in scopes:
            for key in ('dependencies', 'dev-dependencies', 'build-dependencies', 'dev_dependencies', 'build_dependencies'):
                table = scope.get(key, {})
                if isinstance(table, dict):
                    yield table
        patches = doc.get('patch', {})
        if isinstance(patches, dict):
            yield from (table for table in patches.values() if isinstance(table, dict))
        if isinstance(doc.get('replace'), dict):
            yield doc['replace']
    while pending:
        manifest = Path(pending.pop()).absolute()
        if not manifest.is_relative_to(root):
            raise ValueError('Cargo manifesti kaynak kökü dışında.')
        reject_reparse_path(manifest)
        if manifest in seen:
            continue
        seen.add(manifest)
        if len(seen) > 256:
            raise ValueError('Cargo yerel bağımlılık sınırı aşıldı.')
        doc = read(manifest)
        for table in dependency_tables(doc):
            for value in table.values():
                if isinstance(value, dict) and 'path' in value:
                    pending.append(local_manifest(manifest.parent, value['path']))
        # Explicit package.workspace may reference a common workspace manifest.
        workspace = doc.get('package', {}).get('workspace') if isinstance(doc.get('package'), dict) else None
        if workspace is not None:
            pending.append(local_manifest(manifest.parent, workspace))
    files = seen | _rust_sources(root, seen)
    scanned = set()
    while pending_sources := {p for p in files if p.suffix == '.rs'} - scanned:
        scanned.update(pending_sources)
        if len(scanned) > 20000:
            raise ValueError('Rust kaynak tarama sınırı aşıldı.')
        files.update(check_includes(root, pending_sources))
    return files


def test_inputs(root):
    """Deterministic Cargo test recipe, with source-contained shared inputs."""
    from rust_source_context import manifest_for_root
    root = Path(root).absolute()
    settings = _rust_settings(root)
    config = _tauri_manifest(root)
    chosen = manifest_for_root(root, settings)
    base = root if (root / 'Cargo.toml').is_file() else config.parent if config else chosen.parent if chosen else root
    manifest = base / 'Cargo.toml'
    paths = _manifest_paths(root, base)
    lock = base / 'Cargo.lock'
    reject_reparse_path(lock, allow_missing=True)
    command = ['cargo', 'test']
    profile = settings.get('test_profile', 'debug')
    if profile not in ('debug', 'release'):
        raise ValueError('rust.test_profile yalnız debug veya release olabilir.')
    if profile == 'release':
        command.append('--release')
    if lock.is_file():
        command.append('--locked')
    if base != root:
        command += ['--manifest-path', manifest.relative_to(root).as_posix()]
    if 'workspace' in read(manifest):
        command.append('--workspace')
    files = {*paths, *([lock] if lock.is_file() else []), *cargo_source_inputs(root, paths)}
    if config:
        for cfg in tauri_config_files(config):
            files.add(cfg)
            data = _read_tauri_file(cfg)
            package = data.get('package', {})
            for value in (data.get('version'), package.get('version') if isinstance(package, dict) else None):
                if value is not None:
                    reference = tauri_version_reference(root, cfg, value)
                    if reference is not None:
                        files.add(reference)
    for name in ('packpilot-package.json', 'pilotage-package.json', 'rust-toolchain', 'rust-toolchain.toml', '.cargo/config', '.cargo/config.toml'):
        p = root / name
        if p.is_file():
            reject_reparse_path(p)
            files.add(p)
    return command, sorted(files)


def stage_payload(root, work, plan):
    """Copy only the selected fresh PE and explicitly named runtime resources."""
    from build_receipt import verify_windows_pe
    from candidate_validation import _files_in
    root, work = Path(root).absolute(), Path(work).absolute()
    if plan.get('rust_special'):
        from rust_special_adapter import stage
        return stage(root, work, plan)
    target = work / 'cargo-target'
    reject_reparse_path(target)
    artifact = plan['rust_target'].get('artifact', 'exe')
    name = plan['rust_target']['name'] + '.' + artifact
    # Respect Cargo target triple config without guessing among stale/ambiguous outputs.
    matches = [target / 'release' / name]
    if target.is_dir():
        matches += [p / 'release' / name for p in target.iterdir() if p.is_dir()]
    matches = [p for p in matches if p.is_file()]
    if artifact == 'wasm':
        matches = [p for p in matches if p == target / 'wasm32-unknown-unknown' / 'release' / name]
    if len(matches) != 1:
        raise ValueError('Tek bir seçili Cargo çıktısı doğrulanamadı: ' + name)
    executable = matches[0]
    reject_reparse_path(executable)
    if artifact == 'wasm':
        with executable.open('rb') as stream:
            if stream.read(8) != b'\x00asm\x01\x00\x00\x00':
                raise ValueError('Geçersiz WebAssembly modül başlığı.')
    else:
        verify_native_binary(executable, dll=(artifact == 'dll'))
    payload = work / 'rust-payload'
    payload.mkdir()
    shutil.copy2(executable, payload / name)
    resources = _rust_settings(root).get('resources', [])
    if not isinstance(resources, list) or len(resources) > 128:
        raise ValueError('Rust kaynak listesi geçersiz.')
    # No automatic recursive copying of target, private data or source folders.
    from local_source_prepare import _is_excluded
    for item in resources:
        src = safe(root, item)
        if not src.exists() or not (src.is_dir() or src.is_file()):
            raise ValueError('Rust çalışma zamanı kaynağı bulunamadı: ' + item)
        paths = _files_in(src) if src.is_dir() else [src]
        for path in paths:
            rel = path.relative_to(root)
            validate_upload_relative_path(rel.as_posix())
            if any(_is_excluded(part) for part in rel.parts) or path.suffix.lower() == '.exe':
                raise ValueError('Rust çalışma zamanı kaynağına izin verilmiyor: ' + rel.as_posix())
            if path.suffix.lower() == '.dll':
                if artifact == 'wasm':
                    raise ValueError('WASM paketi Windows DLL taşıyamaz.')
                verify_dll(path)
                from packaging_contract import pe_architecture
                if pe_architecture(path) != pe_architecture(executable):
                    raise ValueError('Rust DLL ve EXE mimarileri uyuşmuyor: ' + rel.as_posix())
            dst = payload / rel
            if dst.exists():
                raise ValueError('Rust çalışma zamanı dosyası çakışıyor: ' + rel.as_posix())
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, dst)
    for src_rel, dst_rel in plan.get('rust_tauri_resources', []):
        src = safe(root, src_rel)
        paths = _files_in(src) if src.is_dir() else [src]
        for path in paths:
            rel = path.relative_to(root)
            validate_upload_relative_path(rel.as_posix())
            if any(_is_excluded(part) for part in rel.parts) or path.suffix.lower() == '.exe':
                raise ValueError('Tauri çalışma zamanı kaynağına izin verilmiyor: ' + rel.as_posix())
            if path.suffix.lower() == '.dll':
                verify_dll(path)
                from packaging_contract import pe_architecture
                if pe_architecture(path) != pe_architecture(executable):
                    raise ValueError('Tauri DLL ve EXE mimarileri uyuşmuyor: ' + rel.as_posix())
            if dst_rel:
                validate_upload_relative_path(dst_rel)
                target_rel = Path(dst_rel) / path.relative_to(src) if src.is_dir() else Path(dst_rel)
            else:
                target_rel = rel
            dst = payload / target_rel
            if dst.exists():
                raise ValueError('Tauri çalışma zamanı dosyası çakışıyor: ' + target_rel.as_posix())
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, dst)
    for sc_rel in plan.get('rust_tauri_sidecars', []):
        sc_src = safe(root, sc_rel)
        verify_native_binary(sc_src, dll=False)
        from packaging_contract import pe_architecture
        if pe_architecture(sc_src) != pe_architecture(executable):
            raise ValueError('Tauri sidecar ve ana EXE mimarileri uyuşmuyor: ' + sc_rel)
        # Place sidecar EXE beside main binary using its bare filename (without target triple suffix)
        base_name = re.sub(r'-(?:x86_64|i686|aarch64)-pc-windows-msvc(?=\.exe$)', '', sc_src.name, flags=re.I)
        dst = payload / base_name
        if dst.exists():
            raise ValueError('Tauri sidecar dosya adı çakışıyor: ' + base_name)
        shutil.copy2(sc_src, dst)
    settings = _rust_settings(root)
    if 'runtime_dirs' in settings:
        if artifact == 'wasm':
            raise ValueError('WASM için Windows runtime_dirs kullanılamaz.')
        from rust_runtime_dependencies import collect
        collected = collect(root, payload, payload / name, settings['runtime_dirs'])
        print('RUST_STATIC_RUNTIME_DLLS=' + json.dumps(collected, ensure_ascii=False), flush=True)
    return payload


def verify_native_binary(path, *, dll=False):
    from windows_pe_structure import validate_pe_structure
    validate_pe_structure(path, dll=dll)


def verify_dll(path):
    verify_native_binary(path, dll=True)


def inventory_hints(paths, reader):
    """Folder/ZIP/GitHub target hints using only already authorized metadata.

    This does not approve a build; the local plan rechecks every path and lock.
    """
    paths = {str(p) for p in paths if not any(part in SKIP for part in PurePosixPath(str(p)).parts)}
    config = next((n for n in ('src-tauri/tauri.conf.json', 'src-tauri/tauri.conf.json5', 'src-tauri/Tauri.toml', 'tauri.conf.json', 'tauri.conf.json5', 'Tauri.toml')
                   if n in paths and str(PurePosixPath(n).with_name('Cargo.toml')) in paths), None)
    root_manifest = 'Cargo.toml' if 'Cargo.toml' in paths else None
    base_manifest = str(PurePosixPath(config).with_name('Cargo.toml')) if config else root_manifest
    def doc(name):
        value = reader(name)
        if isinstance(value, bytes):
            if len(value) > LIMIT:
                raise ValueError('Rust manifest boyutu aşıldı.')
            value = value.decode('utf-8-sig')
        if isinstance(value, str):
            if len(value.encode('utf-8')) > LIMIT:
                raise ValueError('Rust manifest boyutu aşıldı.')
            value = (_strict_json_object(value, json5_format=name.endswith('.json5'))
                     if name.endswith(('.json', '.json5')) else tomllib.loads(value))
        if not isinstance(value, dict):
            raise ValueError('Rust manifest nesne değil.')
        return value

    def joined(parent, relative):
        if not isinstance(relative, str) or '\\' in relative or ':' in relative:
            return None
        item = PurePosixPath(relative)
        if item.is_absolute() or '..' in item.parts or any(x in SKIP for x in item.parts):
            return None
        return (parent / item).as_posix()

    def tauri_doc(name):
        config_path = PurePosixPath(name)
        siblings = [PurePosixPath(n).name for n in paths if PurePosixPath(n).parent == config_path.parent]
        configs = _tauri_config_names(config_path.name, siblings)
        result = doc(name)
        for overlay in configs[1:]:
            result = _merge_tauri_json(result, doc(config_path.with_name(overlay).as_posix()))
        return result

    def tauri_inventory_version(name, metadata):
        from rust_release_version import SEMVER
        value = metadata.get('version') or metadata.get('package', {}).get('version')
        if value is None:
            return None
        if isinstance(value, str) and SEMVER.fullmatch(value):
            return value
        parent = PurePosixPath(name).parent
        frontend = (parent.parent if parent.name == 'src-tauri' else parent) / 'package.json'
        if value == '../package.json' and parent.name == 'src-tauri':
            ref = frontend.as_posix()
        else:
            ref = joined(parent, value)
        if not ref or ref not in paths or PurePosixPath(ref).suffix != '.json':
            raise ValueError('Tauri sürüm referansı güvenli değil.')
        validate_upload_relative_path(ref)
        data = doc(ref)
        if ref != frontend.as_posix() and set(data) != {'version'}:
            raise ValueError('Tauri sürüm referansı seçili uygulamaya ait değil.')
        value = data.get('version')
        if not isinstance(value, str) or not SEMVER.fullmatch(value):
            raise ValueError('Tauri sürüm referansında geçerli SemVer gerekli.')
        return value

    try:
        settings = {}
        for candidate in ('packpilot-package.json', 'pilotage-package.json'):
            if candidate in paths:
                settings = doc(candidate).get('rust', {})
                break
        if not isinstance(settings, dict):
            return {}
        from rust_source_context import choose_manifest
        chosen = choose_manifest(paths, settings)
        if chosen and (not config or settings.get('manifest')):
            base_manifest = chosen
            candidates = [str(PurePosixPath(chosen).with_name(n)) for n in ('tauri.conf.json', 'tauri.conf.json5', 'Tauri.toml')]
            found = [n for n in candidates if n in paths]
            if len(found) > 1:
                return {}
            config = found[0] if found else None
        if not base_manifest:
            return {}
        from rust_special_adapter import mode_from_documents, MODES
        mode = settings.get('artifact') if config else mode_from_documents(
            settings, doc(base_manifest), doc('pyproject.toml') if 'pyproject.toml' in paths else {},
            doc('package.json') if 'package.json' in paths else {}, paths)
        if mode in MODES and (not config or mode.startswith('tauri-')):
            package = doc(base_manifest).get('package', {})
            name, version = package.get('name'), package.get('version')
            if not isinstance(name, str) or not NAME.fullmatch(name):
                return {}
            recipe = base_manifest + '#' + mode + ':' + name
            if config:
                conf = tauri_doc(config)
                version = tauri_inventory_version(config, conf) or version
            result = {'rust_recipes': [recipe], 'recipe': recipe, 'technology': 'Rust + Tauri' if config else 'Rust',
                      'engine': 'Rust', '_discovered_build_plan': mode + ' / Cargo',
                      '_discovered_test_plan': 'cargo-tests', 'test_recipe': 'cargo-tests'}
            if isinstance(version, str):
                result.update(version=version, _version_editable=True)
            return result
        artifact = settings.get('artifact', 'exe')
        if artifact not in ('exe', 'dll', 'wasm') or (config and artifact != 'exe'):
            return {}
        root_doc = doc(root_manifest) if root_manifest else {}
        manifests = [base_manifest]
        if not config:
            workspace = root_doc.get('workspace', {})
            if not isinstance(workspace, dict):
                return {}
            members, excludes = workspace.get('members', []), workspace.get('exclude', [])
            if not isinstance(members, list) or not isinstance(excludes, list):
                return {}
            def matches(value, patterns):
                parts = PurePosixPath(value).parts
                return any(isinstance(p, str) and not PurePosixPath(p).is_absolute()
                           and '..' not in PurePosixPath(p).parts and '**' not in p
                           and len(parts) == len(PurePosixPath(p).parts)
                           and all(fnmatch.fnmatchcase(a, b) for a,b in zip(parts, PurePosixPath(p).parts))
                           for p in patterns)
            manifests += [n for n in sorted(paths) if n.endswith('/Cargo.toml') and
                          matches(PurePosixPath(n).parent.as_posix(), members) and
                          not matches(PurePosixPath(n).parent.as_posix(), excludes)]
        if len(manifests) > 128:
            return {}
        choices = []
        versions = {}
        for manifest in manifests:
            data = doc(manifest)
            package = data.get('package')
            if not isinstance(package, dict):
                continue
            name = package.get('name')
            if not isinstance(name, str) or not NAME.fullmatch(name):
                continue
            parent = PurePosixPath(manifest).parent
            names = set()
            if artifact == 'exe':
                bins = data.get('bin', [])
                if not isinstance(bins, list):
                    continue
                for item in bins:
                    if isinstance(item, dict) and isinstance(item.get('name'), str) and NAME.fullmatch(item['name']):
                        if 'path' not in item or joined(parent, item['path']) in paths:
                            names.add(item['name'])
                if package.get('autobins', True) is not False:
                    if joined(parent, 'src/main.rs') in paths:
                        names.add(name)
                    bin_base = parent / 'src/bin'
                    for candidate in paths:
                        p = PurePosixPath(candidate)
                        if p.parent == bin_base and p.suffix == '.rs' and NAME.fullmatch(p.stem):
                            names.add(p.stem)
                        elif p.parent.parent == bin_base and p.name == 'main.rs' and NAME.fullmatch(p.parent.name):
                            names.add(p.parent.name)
            else:
                lib = data.get('lib', {})
                if isinstance(lib, dict) and isinstance(lib.get('crate-type'), list) and 'cdylib' in lib['crate-type'] and joined(parent, lib.get('path', 'src/lib.rs')) in paths:
                    lib_name = lib.get('name', name.replace('-', '_'))
                    if isinstance(lib_name, str) and NAME.fullmatch(lib_name):
                        names.add(artifact + ':' + lib_name)
            for target in sorted(names):
                recipe = manifest + '#' + target
                choices.append(recipe)
                version = package.get('version')
                if isinstance(version, dict) and version.get('workspace') is True:
                    version = root_doc.get('workspace', {}).get('package', {}).get('version')
                if isinstance(version, str):
                    versions[recipe] = version
        result = {'rust_workspace_members': sorted({PurePosixPath(n).parent.as_posix() for n in manifests}) if not config and root_doc.get('workspace') is not None else [],
                  'rust_recipes': choices, 'technology': 'Rust + Tauri' if config else 'Rust',
                  'engine': 'Rust + Tauri' if config else 'Rust',
                  '_discovered_build_plan': 'Tauri / Cargo' if config else 'Cargo',
                  '_discovered_test_plan': 'cargo-tests', 'test_recipe': 'cargo-tests'}
        if len(choices) == 1:
            result['recipe'] = choices[0]
            if choices[0] in versions:
                result['version'] = versions[choices[0]]
                result['_version_editable'] = True
        elif len(choices) > 1:
            result['_discovered_build_plan'] += ' · hedef seçimi gerekli'
        if config:
            tauri = tauri_doc(config)
            package = tauri.get('package', {})
            if not isinstance(package, dict):
                package = {}
            for key, value in (('name', tauri.get('productName') or package.get('productName')),
                               ('version', tauri_inventory_version(config, tauri)),
                               ('app_id', tauri.get('identifier') or tauri.get('tauri', {}).get('bundle', {}).get('identifier'))):
                if isinstance(value, str) and value.strip() and (key != 'version' or re.fullmatch(r'\d+(?:\.\d+){1,3}', value)):
                    result[key] = value
                    if key == 'version':
                        result['_version_editable'] = True
        return result
    except (KeyError, ValueError, TypeError, OSError, AttributeError):
        return {}
