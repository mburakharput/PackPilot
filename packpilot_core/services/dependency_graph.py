"""Typed static, transitive, and runtime project dependency graph analyzer.

Strictly read-only: never executes project scripts. Distinguishes all 15
architectural roles, unifies Rust+Tauri frontend and backend into a single
delivery unit, and preserves composite multi-component relationships (e.g.
desktop app + helper engine + native messaging host + browser extension).
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import tomllib

from packpilot_core.errors import ValidationError
from packpilot_core.models import DependencyEdge, ProjectGraph, ProjectNode
from packpilot_core.modules.path_safety import reject_reparse_path, has_reparse_or_link
from packpilot_core.modules.technology_detection import _project_files
from packpilot_core.modules.rust_source_context import inspect_includes
import os

ROLES = frozenset({
    'source-root', 'app-root', 'build-root', 'test-root', 'workspace',
    'frontend', 'backend', 'shared-resource', 'helper-engine', 'native-module',
    'sidecar', 'runtime-dependency', 'build-output', 'standalone-app', 'delivery-unit',
})


def _safe_json(path: Path) -> dict:
    try:
        reject_reparse_path(path)
        if path.stat().st_size > 2 * 1024 * 1024:
            return {}
        data = json.loads(path.read_text(encoding='utf-8-sig'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _safe_toml(path: Path) -> dict:
    try:
        reject_reparse_path(path)
        if path.stat().st_size > 2 * 1024 * 1024:
            return {}
        data = tomllib.loads(path.read_text(encoding='utf-8-sig'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def analyze_project_graph(source: str | Path) -> ProjectGraph:
    """Build a typed ProjectGraph from manifests, lockfiles, and static references."""
    root = reject_reparse_path(Path(source).expanduser().absolute())
    if not root.is_dir():
        raise ValidationError('Bağımlılık haritası için geçerli proje klasörü gerekli.')

    nodes: list[ProjectNode] = [
        ProjectNode(
            node_id='root',
            role='source-root',
            name=root.name,
            relative_path='.',
            technology='mixed',
        )
    ]
    edges: list[DependencyEdge] = []
    delivery_units: list[str] = []
    warnings: list[str] = []

    # 1. Detect unified Rust + Tauri application (single delivery unit!)
    inventory = sorted(_project_files(root), key=lambda p: p.relative_to(root).as_posix())
    config_names = {'tauri.conf.json', 'tauri.conf.json5', 'Tauri.toml'}
    configs_by_parent = {}
    for p in inventory:
        if p.name in config_names and (p.parent / 'Cargo.toml') in inventory:
            configs_by_parent.setdefault(p.parent, []).append(p)
    configs = []
    for parent, choices in configs_by_parent.items():
        if len(choices) != 1:
            warnings.append(f'Birden çok Tauri yapılandırması: {parent.relative_to(root)}; açık seçim gerekli.')
        else:
            configs.extend(choices)
    if configs:
        for index, tauri_cfg in enumerate(configs):
            suffix = '' if index == 0 else f'-{index}'
            def nid(name):
                return name + suffix
            try:
                from rust_windows_adapter import _load_tauri_config
                cfg = _load_tauri_config(tauri_cfg, portable_only=True)
            except (OSError, ValueError, TypeError):
                cfg = {}
            if not cfg:
                warnings.append(f'Tauri yapılandırması okunamadı: {tauri_cfg.relative_to(root)}')
            package = cfg.get('package') or {}
            app_root = tauri_cfg.parent.parent if tauri_cfg.parent.name == 'src-tauri' else tauri_cfg.parent
            app_name = str(cfg.get('productName') or package.get('productName') or app_root.name)
            app_rel = app_root.relative_to(root).as_posix()
            nodes.append(ProjectNode(nid('tauri-app'), 'delivery-unit', app_name, app_rel, 'Rust + Tauri'))
            edges.append(DependencyEdge('root', nid('tauri-app'), 'contains'))
            delivery_units.append(app_name)
            backend = tauri_cfg.parent
            nodes.append(ProjectNode(nid('tauri-backend'), 'backend', app_name + ' (Rust)', backend.relative_to(root).as_posix(), 'Rust'))
            edges.append(DependencyEdge(nid('tauri-app'), nid('tauri-backend'), 'backend-engine'))
            if app_root / 'package.json' in inventory:
                nodes.append(ProjectNode(nid('tauri-frontend'), 'frontend', app_name + ' (Frontend)', app_rel, 'JavaScript/TypeScript'))
                edges.append(DependencyEdge(nid('tauri-app'), nid('tauri-frontend'), 'frontend-ui'))
                edges.append(DependencyEdge(nid('tauri-backend'), nid('tauri-frontend'), 'embeds-dist'))
            nodes.append(ProjectNode(nid('rt-webview2'), 'runtime-dependency', 'Microsoft Edge WebView2 Runtime', 'system', 'Windows Runtime'))
            edges.append(DependencyEdge(nid('tauri-app'), nid('rt-webview2'), 'requires-runtime', transitive=True))
            doc = _safe_toml(backend / 'Cargo.toml')
            for dep_name, dep_val in (doc.get('dependencies') or {}).items():
                if isinstance(dep_val, dict) and isinstance(dep_val.get('path'), str):
                    dep_path = Path(os.path.abspath(backend / dep_val['path']))
                    if not dep_path.is_relative_to(root):
                        warnings.append(f'Cargo bağımlılığı kaynak dışında: {dep_name}')
                        continue
                    try:
                        reject_reparse_path(dep_path)
                    except ValueError:
                        warnings.append(f'Cargo bağımlılığı güvenle okunamadı: {dep_name}')
                        continue
                    dep_id = nid('cargo-dep-' + dep_name)
                    nodes.append(ProjectNode(dep_id, 'shared-resource', dep_name, dep_path.relative_to(root).as_posix(), 'Rust'))
                    edges.append(DependencyEdge(nid('tauri-backend'), dep_id, 'cargo-path-dep', transitive=True))
            inputs, issues = inspect_includes(root, [p for p in inventory if p.suffix == '.rs' and p.is_relative_to(backend)])
            for i, target in enumerate(sorted(inputs)):
                rel = target.relative_to(root).as_posix()
                rid = nid(f'rust-include-{i}')
                nodes.append(ProjectNode(rid, 'shared-resource', target.name, rel, 'Rust include'))
                edges.append(DependencyEdge(nid('tauri-backend'), rid, 'compile-time-resource'))
            warnings.extend(f'{loc}: {kind} include {raw}' for loc, raw, kind in issues)
            bundle = cfg.get('bundle', (cfg.get('tauri') or {}).get('bundle', {}))
            if isinstance(bundle, dict):
                for idx, sidecar in enumerate(bundle.get('externalBin') or ()):
                    sc_id = nid(f'sidecar-{idx}')
                    nodes.append(ProjectNode(sc_id, 'sidecar', str(sidecar), str(sidecar), 'Binary'))
                    edges.append(DependencyEdge(nid('tauri-app'), sc_id, 'bundles-sidecar'))

    # 2. Detect standalone Cargo / Cargo Workspace (when not Tauri)
    elif (root / 'Cargo.toml').is_file() and not (root / 'Cargo.toml').is_symlink():
        doc = _safe_toml(root / 'Cargo.toml')
        if isinstance(doc.get('workspace'), dict):
            nodes.append(ProjectNode('cargo-ws', 'workspace', root.name, 'Cargo.toml', 'Rust'))
            edges.append(DependencyEdge('root', 'cargo-ws', 'workspace-root'))
            for member in doc['workspace'].get('members', []):
                if not isinstance(member, str):
                    continue
                # Resolve members only against the already bounded inventory.
                pattern = member.replace(chr(92), '/')
                if ':' in pattern or pattern.startswith('/') or '..' in pattern.split('/'):
                    warnings.append('Çalışma alanı dışında Cargo üyesi reddedildi.')
                    continue
                from pathlib import PurePosixPath
                for folder in sorted({p.parent for p in inventory if p.name == 'Cargo.toml'
                                      and p.parent != root and pattern not in ('', '.')
                                      and PurePosixPath('/' + p.parent.relative_to(root).as_posix()).match('/' + pattern)}):
                    if folder.is_dir() and (folder / 'Cargo.toml') in inventory:
                        rel = folder.relative_to(root).as_posix()
                        mdoc = _safe_toml(folder / 'Cargo.toml')
                        mname = str(mdoc.get('package', {}).get('name', folder.name))
                        has_bin = (folder / 'src' / 'main.rs').is_file() or bool(mdoc.get('bin'))
                        role = 'standalone-app' if has_bin else 'shared-resource'
                        nid = 'crate-' + mname
                        nodes.append(ProjectNode(nid, role, mname, rel, 'Rust'))
                        edges.append(DependencyEdge('cargo-ws', nid, 'workspace-member'))
                        if has_bin:
                            delivery_units.append(mname)
        else:
            pkg_name = str(doc.get('package', {}).get('name', root.name))
            nodes.append(ProjectNode('rust-app', 'delivery-unit', pkg_name, '.', 'Rust'))
            edges.append(DependencyEdge('root', 'rust-app', 'contains'))
            delivery_units.append(pkg_name)

    # 3. Detect composite multi-component projects (desktop + helper + native messaging + browser extension)
    primary_found = bool(delivery_units)
    for sub in sorted(root.iterdir()):
        if has_reparse_or_link(sub) or not sub.is_dir() or sub.name in {'.git', 'node_modules', 'target', 'dist', 'build', '.venv', 'venv', '__pycache__'}:
            continue
        if sub.name.casefold() in {'desktop', 'desktop-app', 'desktop_app'} and any(
                sub / marker in inventory for marker in ('main.py', 'app.py', 'requirements.txt', 'pyproject.toml')):
            nodes.append(ProjectNode('desktop-' + sub.name, 'delivery-unit', sub.name, sub.name, 'Python'))
            edges.append(DependencyEdge('root', 'desktop-' + sub.name, 'contains'))
            delivery_units.append(sub.name)
        if (sub / 'manifest.json').is_file():
            manifest = _safe_json(sub / 'manifest.json')
            if manifest.get('manifest_version') in (2, 3):
                ext_id = 'ext-' + sub.name
                ext_name = str(manifest.get('name', sub.name))
                nodes.append(ProjectNode(ext_id, 'standalone-app', ext_name, sub.name, 'Browser Extension'))
                edges.append(DependencyEdge('root', ext_id, 'browser-extension'))
                if ext_name not in delivery_units:
                    delivery_units.append(ext_name)
                perms = manifest.get('permissions', [])
                if isinstance(perms, list) and 'nativeMessaging' in perms:
                    nm_id = 'native-host-' + sub.name
                    nodes.append(ProjectNode(nm_id, 'native-module', 'Native Messaging Host', sub.name, 'Native Host'))
                    edges.append(DependencyEdge(ext_id, nm_id, 'native-messaging', transitive=True))
        elif sub.name.casefold() in {'native-messaging', 'native_messaging', 'native-host', 'native_host'}:
            h_id = 'native-' + sub.name
            nodes.append(ProjectNode(h_id, 'native-module', sub.name, sub.name, 'Native Host'))
            edges.append(DependencyEdge('root', h_id, 'contains'))
        elif sub.name.casefold() in {'helper', 'engine', 'downloader', 'worker'} or sub.name.casefold().endswith('-engine'):
            h_id = 'helper-' + sub.name
            nodes.append(ProjectNode(h_id, 'helper-engine', sub.name, sub.name, 'Helper Engine'))
            edges.append(DependencyEdge('root', h_id, 'uses-helper'))

    # 4. Detect Electron / Python / .NET / Go / Flutter root apps if no delivery unit yet
    if not primary_found:
        if (root / 'package.json').is_file():
            pkg = _safe_json(root / 'package.json')
            deps = {**(pkg.get('dependencies') or {}), **(pkg.get('devDependencies') or {})}
            name = str(pkg.get('name', root.name))
            tech = 'Electron' if 'electron' in deps else 'Node.js'
            nodes.append(ProjectNode('js-app', 'delivery-unit', name, '.', tech))
            edges.append(DependencyEdge('root', 'js-app', 'contains'))
            delivery_units.append(name)
            if tech == 'Electron':
                nodes.append(ProjectNode('rt-electron', 'runtime-dependency', 'Electron Runtime', 'node_modules/electron', 'Electron'))
                edges.append(DependencyEdge('js-app', 'rt-electron', 'requires-runtime', transitive=True))
        elif any((root / m).is_file() for m in ('pyproject.toml', 'requirements.txt', 'main.py', 'app.py')):
            nodes.append(ProjectNode('py-app', 'delivery-unit', root.name, '.', 'Python'))
            edges.append(DependencyEdge('root', 'py-app', 'contains'))
            delivery_units.append(root.name)
            req = root / 'requirements.txt'
            if req in inventory and re.search(r'\b(pyside6|pyqt6|pyqt5)\b', req.read_text(encoding='utf-8-sig', errors='ignore'), re.I):
                nodes.append(ProjectNode('rt-qt', 'runtime-dependency', 'Qt6 / PySide6 / PyQt Runtime', 'site-packages', 'Qt'))
                edges.append(DependencyEdge('py-app', 'rt-qt', 'requires-runtime', transitive=True))
        elif any(root.glob('*.csproj')):
            csproj = sorted(root.glob('*.csproj'))[0]
            nodes.append(ProjectNode('dotnet-app', 'delivery-unit', csproj.stem, csproj.name, '.NET'))
            edges.append(DependencyEdge('root', 'dotnet-app', 'contains'))
            delivery_units.append(csproj.stem)
            text = reject_reparse_path(csproj).read_text(encoding='utf-8-sig', errors='ignore')
            for ref in re.findall(r'<ProjectReference\s+Include="([^"]+)"', text, re.I):
                ref_id = 'csproj-ref-' + Path(ref.replace('\\', '/')).stem
                nodes.append(ProjectNode(ref_id, 'shared-resource', Path(ref.replace('\\', '/')).stem, ref.replace('\\', '/'), '.NET'))
                edges.append(DependencyEdge('dotnet-app', ref_id, 'project-reference', transitive=True))
        elif (root / 'go.mod').is_file():
            nodes.append(ProjectNode('go-app', 'delivery-unit', root.name, 'go.mod', 'Go'))
            edges.append(DependencyEdge('root', 'go-app', 'contains'))
            delivery_units.append(root.name)
        elif (root / 'pubspec.yaml').is_file():
            nodes.append(ProjectNode('flutter-app', 'delivery-unit', root.name, 'pubspec.yaml', 'Flutter'))
            edges.append(DependencyEdge('root', 'flutter-app', 'contains'))
            delivery_units.append(root.name)

    # 5. Test roots
    for test_dir in ('tests', 'test', '__tests__'):
        if (root / test_dir).is_dir() and not (root / test_dir).is_symlink():
            nodes.append(ProjectNode('test-' + test_dir, 'test-root', test_dir, test_dir, 'Tests'))
            edges.append(DependencyEdge('root', 'test-' + test_dir, 'tests'))

    return ProjectGraph(
        source_root=str(root),
        nodes=tuple(nodes),
        edges=tuple(edges),
        delivery_units=tuple(delivery_units),
        warnings=tuple(warnings),
    )
