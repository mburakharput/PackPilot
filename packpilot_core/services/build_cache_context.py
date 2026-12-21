"""Build-provenance context for the guarded distribution cache.

This module computes a deterministic key from the exact private build copy and
its toolchain. It does not enable cache reuse: production recipe authorization
remains a separate Windows-acceptance gate.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

from packpilot_core.services.build_distribution_cache import SAFE_ENV_ALLOWED

CACHE_ADAPTER_VERSION = '1'
LOCKFILES = frozenset({
    'Cargo.lock', 'package-lock.json', 'npm-shrinkwrap.json', 'pnpm-lock.yaml',
    'yarn.lock', 'bun.lock', 'bun.lockb', 'poetry.lock', 'uv.lock', 'Pipfile.lock',
    'requirements.lock', 'go.sum', 'packages.lock.json', 'gradle.lockfile',
    'pubspec.lock', 'conan.lock', 'composer.lock', 'mix.lock', 'Gemfile.lock',
})
SKIP_DIRS = frozenset({'.git', '.hg', '.svn', 'node_modules', 'target', 'dist',
                       'build', '.venv', 'venv', '__pycache__', '.pytest_cache',
                       '.dart_tool', '.gradle', 'bin', 'obj'})
MAX_LOCKFILES = 512
MAX_LOCK_BYTES = 64 * 1024 * 1024


def _sha256(path: Path) -> str:
    from packpilot_core.storage import open_stable_regular
    digest = hashlib.sha256()
    with open_stable_regular(path) as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def lockfile_fingerprint(root: str | Path) -> str:
    """Hash every recognized lockfile in the selected project/workspace."""
    from packpilot_core.modules.path_safety import reject_reparse_path, has_reparse_or_link
    root = reject_reparse_path(Path(root).absolute())
    rows = []
    total = 0
    for current, directories, files in os.walk(root, followlinks=False):
        base = Path(current)
        directories[:] = sorted(name for name in directories
                                if name.casefold() not in SKIP_DIRS
                                and not has_reparse_or_link(base / name))
        for name in sorted(files):
            if name not in LOCKFILES:
                continue
            path = base / name
            reject_reparse_path(path)
            size = path.stat().st_size
            total += size
            if len(rows) >= MAX_LOCKFILES or total > MAX_LOCK_BYTES:
                raise ValueError('Kilit dosyası envanteri sınırı aşıldı; önbellek anahtarı üretilemez.')
            rel = path.relative_to(root).as_posix()
            rows.append((rel, size, _sha256(path)))
    if not rows:
        return ''
    digest = hashlib.sha256()
    for rel, size, value in sorted(rows):
        digest.update(rel.encode('utf-8'))
        digest.update(b'\0')
        digest.update(str(size).encode('ascii'))
        digest.update(b'\0')
        digest.update(value.encode('ascii'))
        digest.update(b'\n')
    return digest.hexdigest()


def _script_path(source: Path, recipe: dict[str, Any] | None) -> Path | None:
    if isinstance(recipe, dict):
        script = recipe.get('script')
        if script:
            path = Path(script)
            if not path.is_absolute():
                path = source / path
            return path
    return None


def _framework_version(source: Path, technology: str, requested: Any = '') -> str:
    if requested:
        return str(requested)
    if technology in {'rust', 'cargo', 'tauri'}:
        text = (source / 'Cargo.toml').read_text(encoding='utf-8-sig', errors='replace') if (source / 'Cargo.toml').is_file() else ''
        match = __import__('re').search(r'(?m)^\s*tauri\s*=\s*(?:\{[^}]*?version\s*=\s*["\']([^"\']+)|["\']([^"\']+))', text)
        if match:
            return match.group(1) or match.group(2) or ''
    if technology in {'electron', 'node', 'nextjs', 'browser-extension', 'web'}:
        path = source / 'package.json'
        if path.is_file() and not path.is_symlink():
            try:
                data = json.loads(path.read_text(encoding='utf-8-sig'))
                for section in ('dependencies', 'devDependencies'):
                    for name in ('electron', '@tauri-apps/api', 'react', 'next'):
                        value = (data.get(section) or {}).get(name) if isinstance(data.get(section), dict) else None
                        if isinstance(value, str):
                            return name + '@' + value
            except (OSError, ValueError, TypeError):
                pass
    if technology == 'dotnet':
        for path in source.glob('*.csproj'):
            if path.is_file() and not path.is_symlink():
                text = path.read_text(encoding='utf-8-sig', errors='replace')
                match = __import__('re').search(r'<TargetFramework(?:s)?>([^<]+)</TargetFramework(?:s)?>', text)
                if match:
                    return match.group(1).strip()
    return ''


def _combined_script_hash(paths: list[Path]) -> str:
    rows = []
    for path in {item.resolve() for item in paths if item.is_file()}:
        rows.append((path.name, _sha256(path)))
    digest = hashlib.sha256()
    for name, value in sorted(rows):
        digest.update(name.encode('utf-8'))
        digest.update(b'\0')
        digest.update(bytes.fromhex(value))
    return digest.hexdigest()


def build_distribution_context(
    source: str | Path,
    *,
    original_source_sha256: str,
    source_transform_sha256: str,
    target_version: str,
    technology: str,
    args: Any,
    environment: dict[str, str],
    sdk_resolution: dict[str, Any] | None = None,
    recipe: dict[str, Any] | None = None,
    release_binding: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], str, str]:
    """Return (complete context, adapter id, adapter version) for a real build."""
    from packpilot_core.modules.build_receipt import sha256 as file_sha256
    from packpilot_core.services.build_distribution_cache import compute_distribution_key
    source = Path(source).absolute()
    technology = str(technology or 'unknown').casefold()
    rust_native = bool((recipe or {}).get('rust_native'))
    ecosystem = {
        'rust': 'cargo', 'cargo': 'cargo', 'tauri': 'cargo', 'python': 'python',
        'electron': 'electron', 'node': 'npm', 'nextjs': 'npm', 'dotnet': 'nuget',
        'cpp': 'cmake', 'java': ('gradle' if (source / 'build.gradle').is_file() or (source / 'build.gradle.kts').is_file() else 'maven'),
        'go': 'go', 'flutter': 'flutter', 'browser-extension': 'npm', 'web': 'npm',
    }.get(technology)
    if rust_native:
        ecosystem = 'cargo'
    if ecosystem is None:
        raise ValueError('Bu teknoloji için dağıtım önbelleği bağlamı tanımlı değil: ' + technology)

    script = _script_path(source, recipe)
    package_root = Path(__file__).resolve().parents[1]
    project_root = Path(__file__).resolve().parents[2]
    core_scripts = [Path(__file__).resolve(), project_root / 'src' / 'packaging' / 'generic_exe.py',
                    project_root / 'release_config_binding.py',
                    project_root / 'src' / 'signing' / 'candidate_validation.py',
                    package_root / 'modules' / 'project_windows_payload.py',
                    package_root / 'modules' / 'generic_build_plan.py',
                    package_root / 'modules' / 'portable_exe_support.py']
    if technology in {'rust', 'cargo', 'tauri'} or rust_native:
        core_scripts.append(package_root / 'modules' / 'rust_windows_adapter.py')
    if script is not None:
        from packpilot_core.modules.path_safety import reject_reparse_path
        script = reject_reparse_path(script.absolute())
        if not script.is_file() or not script.is_relative_to(source):
            raise ValueError('Önbellek tarif betiği seçili kaynak kopyasının dışında.')
        build_script_sha256 = _combined_script_hash([script, *core_scripts])
    else:
        adapter_source = package_root / 'adapters' / 'planned_builder.py'
        if not adapter_source.is_file():
            adapter_source = package_root / 'modules' / 'generic_build_plan.py'
        build_script_sha256 = _combined_script_hash([adapter_source, *core_scripts])

    selected = (sdk_resolution or {}).get('selected', {})
    tool_versions = {str(name): str(value.get('version', ''))
                     for name, value in selected.items() if isinstance(value, dict)}
    compiler_version = ';'.join(f'{key}={tool_versions[key]}' for key in sorted(tool_versions)) or 'unverified'
    import platform
    host_arch = {'amd64': 'x64', 'x86_64': 'x64', 'x64': 'x64', 'i386': 'x86',
                 'i686': 'x86', 'x86': 'x86', 'arm64': 'arm64', 'aarch64': 'arm64'}.get(platform.machine().casefold(), 'unknown')
    architecture = str(getattr(args, 'target_architecture', None)
                        or getattr(args, 'architecture', None)
                        or (getattr(args, 'delivery_identity', {}) or {}).get('architecture')
                        or host_arch)
    target_triple = str(environment.get('CARGO_BUILD_TARGET') or environment.get('RUST_TARGET')
                        or environment.get('DOTNET_RUNTIME_IDENTIFIER')
                        or (environment.get('GOOS', '') + '/' + environment.get('GOARCH', '')).strip('/')
                        or (platform.system().casefold() + '-' + architecture))
    features = getattr(args, 'features', ()) or ()
    if isinstance(features, str):
        features = [part for part in features.replace(',', ' ').split() if part]
    if not isinstance(features, (tuple, list)) or any(not isinstance(item, str) for item in features):
        raise ValueError('Derleme özellikleri güvenli liste biçiminde değil.')

    recipe_name = str((recipe or {}).get('recipe') or (recipe or {}).get('script') or '')
    if rust_native:
        adapter = 'rust-native-script'
    elif technology == 'rust':
        adapter = 'rust-cargo-adapter'
    elif recipe_name:
        adapter = 'source-windows-recipe'
    else:
        adapter = ecosystem + '-adapter'

    custom = getattr(args, 'package_customization', None)
    if not isinstance(custom, dict):
        custom = {}
    delivery_identity = getattr(args, 'delivery_identity', {}) or {}
    package_settings = {
        'package_format': str(getattr(args, 'package_format', 'auto')),
        'delivery_mode': str(getattr(args, 'delivery_mode', 'auto')),
        'name': str(getattr(args, 'name', '')),
        'publisher': str(getattr(args, 'publisher', '')),
        'app_id': str(delivery_identity.get('app_id', '')),
        'customization': custom,
        'recipe': recipe_name,
    }
    for key, value in (('icon', getattr(args, 'icon', None)),
                       ('approved_setup', getattr(args, 'approved_setup', None))):
        try:
            candidate = Path(value) if value else None
            if candidate and candidate.is_file() and not candidate.is_symlink():
                package_settings[key + '_sha256'] = file_sha256(candidate)
        except (OSError, TypeError, ValueError):
            package_settings[key + '_sha256'] = 'unverified'
    release = {}
    if isinstance(release_binding, dict):
        for key in ('repository_id', 'repository', 'target', 'branch'):
            value = release_binding.get(key)
            if isinstance(value, (str, int)):
                release[key] = value
    safe_env = {key: str(environment[key]) for key in SAFE_ENV_ALLOWED if key in environment}
    context = {
        'ecosystem': ecosystem,
        'original_source_sha256': original_source_sha256,
        'source_transform_sha256': source_transform_sha256,
        'target_version': str(target_version),
        'lockfile_sha256': lockfile_fingerprint(source),
        'compiler_version': compiler_version,
        'toolchain_versions': tool_versions,
        'architecture': architecture,
        'target_triple': target_triple,
        'profile': str(getattr(args, 'build_profile', 'release')),
        'features': list(features),
        'framework_version': _framework_version(source, technology, getattr(args, 'framework_version', '')),
        'build_script_sha256': build_script_sha256,
        'build_parameters': [str(getattr(args, 'recipe', '') or ''),
                             str(getattr(args, 'entry', '') or ''),
                             str(getattr(args, 'package_format', 'auto')),
                             str(getattr(args, 'delivery_mode', 'auto'))],
        'package_settings': package_settings,
        'safe_env': safe_env,
        'release_config': release,
        'adapter': adapter,
        'adapter_version': CACHE_ADAPTER_VERSION,
    }
    # Validate serializability and required fields here, before the builder sees a cache key.
    compute_distribution_key(context)
    return context, adapter, CACHE_ADAPTER_VERSION
