"""Bounded read-only Cargo/Tauri evidence discovery.

No Cargo features, build scripts, Tauri hooks or commands are evaluated.
Data is descriptive evidence, not authorization to build or publish.
"""
from __future__ import annotations

import json
from pathlib import PurePosixPath
import re
import tomllib

MAX_MANIFESTS = 100
MAX_DOC = 128 * 1024
MAX_DEPS = 120
MAX_MEMBERS = 100

FRAMEWORKS = {
    'tauri': 'Tauri', 'slint': 'Slint', 'eframe': 'egui', 'egui': 'egui',
    'iced': 'Iced', 'dioxus': 'Dioxus', 'leptos': 'Leptos',
    'yew': 'Yew', 'bevy': 'Bevy', 'gtk4': 'GTK4', 'fltk': 'FLTK',
    'wry': 'Wry', 'winit': 'winit', 'actix-web': 'Actix Web',
    'axum': 'Axum', 'rocket': 'Rocket', 'tokio': 'Tokio',
    'wasm-bindgen': 'WebAssembly', 'wasm-bindgen-futures': 'WebAssembly',
    'pyo3': 'PyO3', 'maturin': 'Maturin', 'napi': 'NAPI-RS', 'napi-derive': 'NAPI-RS',
    'neon': 'Neon', 'dioxus-desktop': 'Dioxus Desktop', 'dioxus-web': 'Dioxus Web',
    'leptos-axum': 'Leptos SSR', 'tao': 'Tao',
    'windows': 'Windows Rust bindings',
}
TEST_TOOLS = {'proptest': 'proptest', 'quickcheck': 'QuickCheck', 'insta': 'insta',
              'criterion': 'Criterion', 'rstest': 'rstest', 'mockall': 'mockall',
              'cargo-nextest': 'nextest', 'tarpaulin': 'tarpaulin'}


def _doc(raw, *, json_mode=False):
    if isinstance(raw, dict):
        return raw
    if not isinstance(raw, str) or len(raw.encode('utf-8')) > MAX_DOC:
        return {}
    try:
        out = json.loads(raw) if json_mode else tomllib.loads(raw)
        return out if isinstance(out, dict) else {}
    except (ValueError, TypeError, UnicodeError):
        return {}


def _literal(value):
    if not isinstance(value, str):
        return None
    value = value.strip()
    if not value or len(value) > 256 or '\x00' in value or '${' in value or '$(' in value:
        return None
    return value


def _safe_file(base, candidate, files):
    if not isinstance(candidate, str) or not candidate or '\\' in candidate or ':' in candidate or '\x00' in candidate:
        return None
    p = PurePosixPath(candidate)
    if p.is_absolute() or '..' in p.parts:
        return None
    dest = str(PurePosixPath(base, candidate)) if base else candidate
    return dest if dest in files else None


def _record_dependencies(section, entries, path, add):
    if not isinstance(entries, dict):
        return
    for name, definition in list(sorted(entries.items()))[:MAX_DEPS]:
        if not isinstance(name, str) or len(name) > 100:
            continue
        version = definition if isinstance(definition, str) else definition.get('version') if isinstance(definition, dict) else None
        version = _literal(version)
        # A workspace=true dep does not provide an independent version.
        value = name + ('@' + version if version else '')
        add('dependencies', 'rust_' + section, value, path, 'cargo.' + section, 'declared')
        framework = FRAMEWORKS.get(name.lower().replace('_', '-'))
        if framework:
            add('architecture', 'framework', framework, path, 'cargo-dependency', 'declared')
        if name.lower() in TEST_TOOLS:
            add('quality', 'test_tool', TEST_TOOLS[name.lower()], path, 'cargo-dependency', 'declared')
        if isinstance(definition, dict):
            if definition.get('workspace') is True:
                add('dependencies', 'workspace_inherited', name, path, 'cargo.workspace-dependency', 'declared')
            # Paths are only hints; do not open or resolve dependency directories.
            if definition.get('path') is not None:
                add('structure', 'local_dependency_declared', name, path, 'cargo.path-dependency', 'candidate')


def inspect_rust(files, get, add):
    cargo_paths = sorted(p for p in files if PurePosixPath(p).name == 'Cargo.toml')[:MAX_MANIFESTS]
    for path in cargo_paths:
        doc = _doc(get(path))
        if not doc:
            continue
        base = str(PurePosixPath(path).parent)
        if base == '.':
            base = ''
        add('architecture', 'technology', 'Rust', path, 'cargo.manifest', 'declared')
        add('structure', 'cargo_manifest', path, path, 'cargo.manifest', 'declared')
        pkg = doc.get('package')
        if isinstance(pkg, dict):
            for prop in ('name', 'version', 'description', 'license', 'repository', 'homepage', 'edition', 'rust-version', 'default-run'):
                value = _literal(pkg.get(prop))
                if value:
                    key = 'declared_' + prop.replace('-', '_')
                    add('architecture', key, value, path, 'cargo.package.' + prop, 'declared')
            if pkg.get('build') not in (None, False):
                add('build', 'build_script_declared', str(pkg.get('build'))[:120], path, 'cargo.package.build', 'candidate')
        workspace = doc.get('workspace')
        if isinstance(workspace, dict):
            add('structure', 'workspace', path, path, 'cargo.workspace', 'declared')
            for field in ('members', 'exclude', 'default-members'):
                val = workspace.get(field)
                if isinstance(val, list):
                    for member in val[:MAX_MEMBERS]:
                        if isinstance(member, str) and len(member) <= 200:
                            # Globs and parent references are labels, not paths to traverse.
                            add('structure', 'workspace_' + field.replace('-', '_'), member,
                                path, 'cargo.workspace.' + field, 'declared')
            inherited = workspace.get('dependencies')
            _record_dependencies('workspace', inherited, path, add)
            wp = workspace.get('package')
            if isinstance(wp, dict):
                for prop in ('version', 'edition', 'license', 'repository'):
                    val = _literal(wp.get(prop))
                    if val:
                        add('architecture', 'workspace_' + prop, val, path, 'cargo.workspace.package', 'declared')
        for section in ('dependencies', 'dev-dependencies', 'build-dependencies'):
            _record_dependencies(section, doc.get(section), path, add)
        targets = doc.get('target')
        if isinstance(targets, dict):
            for selector, data in list(sorted(targets.items()))[:40]:
                if isinstance(data, dict):
                    for section in ('dependencies', 'dev-dependencies', 'build-dependencies'):
                        # Target scope is retained: these are conditional candidates.
                        for name in sorted(data.get(section, {}))[:MAX_DEPS] if isinstance(data.get(section), dict) else ():
                            add('dependencies', 'rust_target_scoped', str(selector) + ':' + name,
                                path, 'cargo.target.' + section, 'candidate')
        for key in ('lib', 'bin', 'example', 'test', 'bench'):
            val = doc.get(key)
            if isinstance(val, dict):
                val = [val]
            if isinstance(val, list):
                for item in val[:30]:
                    if isinstance(item, dict):
                        n = _literal(item.get('name'))
                        if n:
                            add('build' if key in ('lib', 'bin') else 'quality', 'cargo_' + key, n,
                                path, 'cargo.target-declaration', 'declared')
                        target_path = item.get('path')
                        if (isinstance(target_path, str) and len(target_path) <= 240
                                and re.fullmatch(r'[A-Za-z0-9_./-]+', target_path)
                                and not PurePosixPath(target_path).is_absolute()
                                and '..' not in PurePosixPath(target_path).parts):
                            target = (PurePosixPath(path).parent / target_path).as_posix()
                            if target in files:
                                add('build' if key in ('lib', 'bin') else 'quality', 'entry_file',
                                    target, path, 'cargo.target.path', 'declared')
        for section in ('clippy', 'rustfmt'):
            if section in (doc.get('lints') or {}) and isinstance(doc.get('lints'), dict):
                add('quality', 'lint_configuration', section, path, 'cargo.lints', 'declared')
        # Cargo.toml declares profile options, not guaranteed output locations.
        if isinstance(doc.get('profile'), dict):
            for profile in list(doc['profile'])[:20]:
                add('build', 'cargo_profile', profile, path, 'cargo.profile', 'declared')

    for path in sorted(files):
        name = PurePosixPath(path).name
        low = name.lower()
        if low in ('rust-toolchain.toml', 'rust-toolchain'):
            doc = _doc(get(path)) if low.endswith('.toml') else {}
            toolchain = doc.get('toolchain') if isinstance(doc.get('toolchain'), dict) else {}
            for key in ('channel', 'profile'):
                val = _literal(toolchain.get(key))
                if val:
                    add('dependencies', 'rust_toolchain_' + key, val, path, 'rust-toolchain.' + key, 'declared')
            add('dependencies', 'toolchain_manifest', path, path, 'rust-toolchain', 'detected')
        if low in ('clippy.toml', '.clippy.toml', 'rustfmt.toml', '.rustfmt.toml', 'deny.toml', 'audit.toml', 'nextest.toml'):
            add('quality' if low != 'audit.toml' else 'security', 'rust_configuration', name,
                path, 'rust-tool-configuration', 'detected')
        if low in ('trunk.toml', 'dioxus.toml', 'leptos.toml', 'dist-workspace.toml'):
            add('build', 'framework_configuration', name, path, 'rust.framework-config', 'detected')
        if low in ('cargo.lock',):
            add('dependencies', 'lockfile', path, path, 'cargo.lockfile', 'detected')
        if low in ('build.rs',):
            add('build', 'build_script_candidate', path, path, 'cargo.build-script', 'candidate')
        if name == 'config.toml' and ('/.cargo/' in '/' + path or path.startswith('.cargo/')):
            add('build', 'cargo_configuration', path, path, 'cargo.config', 'candidate')
        if low.endswith('.slint'):
            add('architecture', 'framework_candidate', 'Slint', path, 'slint-file-extension', 'candidate')
        if low in ('tauri.conf.json', 'tauri.conf.json5'):
            base = str(PurePosixPath(path).parent)
            if base == '.':
                base = ''
            add('architecture', 'framework', 'Tauri', path, 'tauri.config-file', 'detected')
            add('build', 'system', 'Tauri', path, 'tauri.config-file', 'detected')
            if low.endswith('.json5'):
                add('structure', 'tauri_json5_config', path, path, 'tauri.json5-declaration', 'candidate')
                continue  # JSON5 must not be interpreted as strict JSON.
            config = _doc(get(path), json_mode=True)
            if not config:
                continue
            for key in ('productName', 'version', 'identifier'):
                val = _literal(config.get(key))
                if val:
                    add('architecture', 'tauri_' + key.lower(), val, path, 'tauri.' + key, 'declared')
            bundle = config.get('bundle')
            if not isinstance(bundle, dict):
                bundle = config.get('tauri', {}).get('bundle') if isinstance(config.get('tauri'), dict) else {}
            if isinstance(bundle, dict):
                if bundle.get('active') is True:
                    add('installer', 'bundle_enabled', 'true', path, 'tauri.bundle.active', 'declared')
                for target in bundle.get('targets', []) if isinstance(bundle.get('targets'), list) else []:
                    if isinstance(target, str):
                        add('installer', 'bundle_target', target, path, 'tauri.bundle.targets', 'declared')
                for candidate in bundle.get('icon', []) if isinstance(bundle.get('icon'), list) else []:
                    target = _safe_file(base, candidate, files)
                    if target and target.lower().endswith(('.ico', '.png', '.icns', '.svg')):
                        add('visuals', 'desktop_icon', target, path, 'tauri.bundle.icon', 'declared')
                windows = bundle.get('windows')
                if isinstance(windows, dict):
                    for inst in ('nsis', 'wix'):
                        if isinstance(windows.get(inst), dict):
                            add('installer', 'system', 'Tauri ' + inst.upper(), path,
                                'tauri.bundle.windows.' + inst, 'declared')
            build = config.get('build')
            if isinstance(build, dict):
                for key in ('frontendDist', 'distDir'):
                    val = _literal(build.get(key))
                    if val:
                        add('build', 'frontend_location_declared', val, path, 'tauri.build.' + key, 'candidate')
