"""Read-only, conservative source-resource and runtime requirement discovery.

This reports requirements; it neither installs dependencies nor assumes that a
recognized ecosystem has a working Windows build adapter. It never runs project code.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re

# Markers are deliberately explicit; this inventory can grow without changing
# the trusted build command selection in generic_build_plan.
ECOSYSTEMS = {
    'python': {'markers': ('pyproject.toml', 'requirements.txt', 'Pipfile', 'poetry.lock', 'uv.lock', 'setup.py', '*.spec'), 'runtime': 'Python 3', 'assets': ('assets', 'resources', 'templates', 'static', 'config')},
    'electron': {'markers': ('electron-builder.yml', 'electron-builder.yaml', 'electron-builder.json', 'forge.config.js', 'forge.config.ts'), 'runtime': 'Electron / Node.js', 'assets': ('assets', 'resources', 'public', 'build')},
    'node': {'markers': ('package.json',), 'runtime': 'Node.js', 'assets': ('public', 'assets', 'static', 'config')},
    'nextjs': {'markers': ('next.config.js', 'next.config.mjs', 'next.config.ts', 'next.config.cjs'), 'runtime': 'Node.js / Next.js', 'assets': ('public', '.next/static')},
    'dotnet': {'markers': ('*.csproj', '*.fsproj', '*.vbproj', '*.sln', '*.slnx'), 'runtime': '.NET', 'assets': ('wwwroot', 'Resources', 'Assets', 'Content')},
    'java': {'markers': ('pom.xml', 'build.gradle', 'build.gradle.kts', 'gradlew'), 'runtime': 'JRE / JVM', 'assets': ('src/main/resources', 'resources')},
    'kotlin': {'markers': ('*.kt', 'build.gradle.kts'), 'runtime': 'Kotlin / JVM', 'assets': ('src/main/resources',)},
    'cpp': {'markers': ('CMakeLists.txt', '*.vcxproj', 'meson.build', 'Makefile'), 'runtime': 'Native C/C++ runtime', 'assets': ('assets', 'resources', 'data')},
    'rust': {'markers': ('Cargo.toml',), 'runtime': 'Rust native runtime', 'assets': ('assets', 'resources')},
    'go': {'markers': ('go.mod',), 'runtime': 'Go native binary', 'assets': ('assets', 'static', 'templates')},
    'flutter': {'markers': ('pubspec.yaml',), 'runtime': 'Flutter / Dart', 'assets': ('assets', 'fonts')},
    'dart': {'markers': ('pubspec.yaml',), 'runtime': 'Dart SDK', 'assets': ('assets',)},
    'php': {'markers': ('composer.json',), 'runtime': 'PHP', 'assets': ('public', 'resources', 'storage')},
    'ruby': {'markers': ('Gemfile', '*.gemspec'), 'runtime': 'Ruby', 'assets': ('app/assets', 'public', 'config')},
    'swift': {'markers': ('Package.swift', '*.xcodeproj'), 'runtime': 'Swift platform runtime', 'assets': ('Resources', 'Assets.xcassets')},
    'android': {'markers': ('AndroidManifest.xml', 'gradle.properties', 'settings.gradle'), 'runtime': 'Android', 'assets': ('app/src/main/res', 'app/src/main/assets')},
    'ios': {'markers': ('Podfile', '*.xcworkspace', '*.xcodeproj'), 'runtime': 'iOS', 'assets': ('Assets.xcassets',)},
    'unity': {'markers': ('ProjectSettings/ProjectVersion.txt',), 'runtime': 'Unity Player', 'assets': ('Assets', 'StreamingAssets')},
    'godot': {'markers': ('project.godot',), 'runtime': 'Godot engine', 'assets': ('assets', 'scenes')},
    'tauri': {'markers': ('src-tauri/tauri.conf.json', 'src-tauri/Cargo.toml', 'src-tauri/tauri.conf.json5'), 'runtime': 'Tauri / WebView2', 'assets': ('public', 'src-tauri/icons')},
    'qt': {'markers': ('*.qrc', '*.pro', 'CMakeLists.txt'), 'runtime': 'Qt shared/runtime plugins', 'assets': ('resources', 'assets', 'translations')},
    'browser-extension': {'markers': ('manifest.json',), 'runtime': 'Chromium / Firefox', 'assets': ('icons', 'assets')},
    'csharp': {'markers': ('*.csproj',), 'runtime': '.NET', 'assets': ('Resources',)},
    'powershell': {'markers': ('*.psd1', '*.psm1'), 'runtime': 'PowerShell', 'assets': ('Resources',)},
}
EXCLUDED = frozenset({'.git', '.venv', 'venv', 'node_modules', '__pycache__', '.pytest_cache', 'dist', 'build', 'target', 'bin', 'obj', '.next', 'Jobs'})
MAX_FILES = 20000
MAX_READ = 2 * 1024 * 1024


def _safe_file(root, path):
    if not path.is_relative_to(root) or not path.is_file():
        return False
    for item in (path, *path.relative_to(root).parents):
        # relative parent elements must be reconstructed under root
        target = item if item.is_absolute() else root / item
        if target.is_symlink() or (hasattr(target, 'is_junction') and target.is_junction()):
            return False
    return True


def _scan(root):
    found = []
    for base, directories, filenames in os.walk(root, followlinks=False):
        parent = Path(base)
        directories[:] = sorted(name for name in directories if name not in EXCLUDED
                                and not (parent / name).is_symlink()
                                and not (hasattr(parent / name, 'is_junction') and (parent / name).is_junction()))
        for name in sorted(filenames):
            path = parent / name
            if path.is_symlink() or (hasattr(path, 'is_junction') and path.is_junction()):
                continue
            found.append(path.relative_to(root).as_posix())
            if len(found) > MAX_FILES:
                raise ValueError('Kaynak denetiminde 20.000 dosya sınırı aşıldı')
    return found


def _json(root, relative, warnings):
    path = root / relative
    if not _safe_file(root, path):
        return {}
    if path.stat().st_size > MAX_READ:
        warnings.append(f'{relative}: yapılandırma dosyası çok büyük')
        return {}
    try:
        value = json.loads(path.read_text(encoding='utf-8-sig'))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError, UnicodeError) as exc:
        warnings.append(f'{relative}: JSON okunamadı: {type(exc).__name__}')
        return {}


def _declared_resources(root, files, technologies, warnings):
    """Record only explicit local paths; never interpret script expressions."""
    declared = set()
    package = _json(root, 'package.json', warnings) if 'package.json' in files else {}
    if package:
        for field in ('main', 'module', 'browser'):
            name = package.get(field)
            if isinstance(name, str) and not any(ch in name for ch in '*${}'):
                declared.add(name)
        build = package.get('build', {})
        if isinstance(build, dict):
            for name in build.get('extraResources', []) if isinstance(build.get('extraResources'), list) else []:
                if isinstance(name, str):
                    declared.add(name)
                elif isinstance(name, dict) and isinstance(name.get('from'), str):
                    declared.add(name['from'])
    manifest = _json(root, 'manifest.json', warnings) if 'manifest.json' in files else {}
    if manifest:
        for field in ('background', 'action', 'browser_action'):
            value = manifest.get(field)
            if isinstance(value, dict):
                for key in ('service_worker', 'default_popup', 'default_icon'):
                    item = value.get(key)
                    if isinstance(item, str): declared.add(item)
                    elif isinstance(item, dict): declared.update(v for v in item.values() if isinstance(v, str))
        icons = manifest.get('icons')
        if isinstance(icons, dict): declared.update(v for v in icons.values() if isinstance(v, str))
        for script in manifest.get('content_scripts', []) if isinstance(manifest.get('content_scripts'), list) else []:
            if isinstance(script, dict):
                for key in ('js', 'css'):
                    if isinstance(script.get(key), list): declared.update(v for v in script[key] if isinstance(v, str))
    if 'python' in technologies:
        # Static string literals to common resource load APIs, not arbitrary code evaluation.
        for filename in files:
            if not filename.endswith('.py') or filename.count('/') > 3: continue
            path = root / filename
            if path.stat().st_size > 200000: continue
            try: contents = path.read_text(encoding='utf-8')
            except (OSError, UnicodeError): continue
            for match in re.finditer(r"(?:read_text|read_bytes|open)\s*\(\s*[\"']((?:assets|resources|templates|static|config)/[^\"']+)[\"']", contents):
                declared.add(match.group(1))
    checked, missing, dynamic = [], [], []
    for value in sorted(declared):
        if not value or value.startswith(('http:', 'https:', 'data:', '/', '\\')) or re.match(r'^[A-Za-z]:', value):
            dynamic.append(value); continue
        if any(ch in value for ch in '*?${}'):
            dynamic.append(value); continue
        parts = Path(value.replace('\\', '/')).parts
        if '..' in parts or '.' in parts or not parts:
            dynamic.append(value); continue
        target = root.joinpath(*parts)
        if not target.is_relative_to(root): dynamic.append(value); continue
        if target.exists() and not target.is_symlink() and not (hasattr(target, 'is_junction') and target.is_junction()):
            checked.append(value)
        else:
            missing.append(value)
    return checked, missing, dynamic


def inspect_source(source):
    """Return evidence only; status never certifies a runnable installer."""
    root = Path(source).expanduser().resolve()
    if not root.is_dir(): raise ValueError('Geçerli kaynak klasörü gerekli')
    files = _scan(root)
    names = set(files)
    warnings = []
    detected = []
    evidence = {}
    for technology, spec in ECOSYSTEMS.items():
        matches = sorted({name for name in files for marker in spec['markers']
                          if ('*' not in marker and name == marker or
                              marker.startswith('*.') and name.endswith(marker[1:]) and '/' not in name)})
        if matches:
            detected.append(technology)
            evidence[technology] = matches[:25]
    from rust_source_context import TAURI_NAMES
    tauri_configs = sorted(n for n in names if Path(n).name in TAURI_NAMES and Path(n).with_name('Cargo.toml').as_posix() in names)
    if tauri_configs:
        detected.extend(['rust', 'tauri'])
        evidence['tauri'] = tauri_configs[:25]
        evidence.setdefault('rust', [Path(n).with_name('Cargo.toml').as_posix() for n in tauri_configs[:25]])
    pkg = _json(root, 'package.json', warnings) if 'package.json' in names else {}
    if pkg:
        deps = {}
        for key in ('dependencies', 'devDependencies', 'optionalDependencies'):
            if isinstance(pkg.get(key), dict): deps.update(pkg[key])
        if 'next' in deps: detected.append('nextjs'); evidence['nextjs'] = ['package.json:next']
        if 'electron' in deps: detected.append('electron'); evidence['electron'] = ['package.json:electron']
        if any(str(key).startswith('@tauri-apps/') for key in deps):
            detected.append('tauri'); evidence['tauri'] = ['package.json:tauri']
    detected = sorted(set(detected))
    present_assets = sorted({item for tech in detected for item in ECOSYSTEMS[tech]['assets']
                             if (root / item).exists() and not (root / item).is_symlink()})
    checked, missing, dynamic = _declared_resources(root, files, detected, warnings)
    if 'rust' in detected:
        from rust_source_context import inspect_includes
        try:
            inputs, issues = inspect_includes(root, [root / n for n in files if n.endswith('.rs')])
            checked = sorted(set(checked) | {p.relative_to(root).as_posix() for p in inputs})
            for location, target, reason in issues[:25]:
                warnings.append(f'Rust include: {location} -> {target} ({reason})')
        except (ValueError, OSError) as exc:
            warnings.append('Rust include ön incelemesi: ' + str(exc))
    build_supported = sorted(set(detected) & {'python', 'electron', 'node', 'nextjs', 'dotnet', 'java', 'cpp', 'rust', 'tauri', 'browser-extension'})
    return {'schema': 1, 'technologies': detected,
            'evidence': evidence, 'runtime_requirements': {tech: ECOSYSTEMS[tech]['runtime'] for tech in detected},
            'resource_directories': present_assets, 'declared_resources_present': checked,
            'declared_resources_missing': missing, 'declared_resources_unresolved': dynamic,
            'existing_build_adapter_candidates': build_supported,
            'supported_for_release': False, 'file_count_scanned': len(files), 'warnings': warnings,
            'notice': 'Salt okunur ön inceleme; bir kaynağın derlenebilir veya kurulumunun çalışır olduğunu kanıtlamaz.'}
