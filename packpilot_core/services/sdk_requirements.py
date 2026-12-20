"""Project SDK discovery, deterministic selection and build-environment binding.

Only declarative project metadata is inspected. No project-provided script is
executed during discovery. Installed candidates are individually version-probed;
PATH order alone is never treated as a compatibility decision.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Callable

from packpilot_core.services.toolchain_center import TOOL_VERSION_COMMANDS, probe_tool

_VERSION = re.compile(r"(?<![0-9])(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:[-+]([0-9A-Za-z.-]+))?")
_TOOL_KEYS = frozenset(TOOL_VERSION_COMMANDS)
_DEFAULT_SELECTION_FILE = Path.home() / '.package-pilotage' / 'sdk-selections.json'
_MAX_PROJECT_FILE = 1_000_000
_MAX_SELECTION_FILE = 64 * 1024


def _version_info(text: str) -> tuple[tuple[int, int, int], bool] | None:
    match = _VERSION.search(str(text or ''))
    if not match:
        return None
    parts = tuple(int(match.group(i) or 0) for i in (1, 2, 3))
    suffix = (match.group(4) or '').casefold()
    prerelease = bool(suffix and any(tag in suffix for tag in ('alpha', 'beta', 'rc', 'pre', 'dev', 'snapshot')))
    return parts, prerelease


def _tuple(text: str) -> tuple[int, ...] | None:
    info = _version_info(text)
    if not info:
        return None
    return tuple(info[0])


def _minimum(text: str) -> str | None:
    """Extract a declared lower bound without interpreting upper-bound-only ranges."""
    value = str(text or '').strip()
    if not value or value.casefold() in {'stable', 'lts', 'latest', 'system'}:
        return None
    match = re.search(r'(?:>=|~=|~>|\^|=|>)?\s*v?(\d+(?:\.\d+){0,2})', value)
    return match.group(1) if match else None


def _pinned_range(value: str) -> tuple[str, bool]:
    """Expand major/minor SDK pins to a closed lower/open upper range."""
    minimum = _minimum(value)
    if not minimum:
        return '', False
    parts = minimum.split('.')
    if len(parts) >= 3:
        return minimum, True
    numbers = tuple(int(part) for part in parts)
    if len(numbers) == 1:
        return f'>={numbers[0]}.0.0 <{numbers[0] + 1}.0.0', False
    return f'>={numbers[0]}.{numbers[1]}.0 <{numbers[0]}.{numbers[1] + 1}.0', False


def _constraint_bounds(text: str) -> tuple[str | None, str | None]:
    value = str(text or '').strip()
    minimum = _minimum(value)
    if not minimum:
        return None, None
    maximum = None
    upper = re.search(r'<\s*v?(\d+(?:\.\d+){0,2})', value)
    if upper:
        maximum = upper.group(1)
    else:
        compatible_release = re.search(r'~=\s*v?(\d+(?:\.\d+){0,2})', value)
        operator = re.search(r'(^|[\s,])([\^~])\s*v?(\d+(?:\.\d+){0,2})', value)
        if compatible_release:
            parts_text = compatible_release.group(1)
            parts = tuple(int(part) for part in parts_text.split('.'))
            parts = parts + (0,) * (3 - len(parts))
            ceiling = (parts[0] + 1, 0, 0) if len(parts_text.split('.')) <= 2 else (parts[0], parts[1] + 1, 0)
            maximum = '.'.join(map(str, ceiling))
        elif operator:
            parts_text = operator.group(3)
            parts = tuple(int(part) for part in parts_text.split('.'))
            parts = parts + (0,) * (3 - len(parts))
            major, minor, patch = parts[:3]
            if operator.group(2) == '^':
                ceiling = (major + 1, 0, 0) if major else ((0, minor + 1, 0) if minor else (0, 0, patch + 1))
            else:
                ceiling = (major + 1, 0, 0) if len(parts_text.split('.')) == 1 else (major, minor + 1, 0)
            maximum = '.'.join(map(str, ceiling))
    return minimum, maximum


def _satisfies(candidate: str, minimum: str, maximum_exclusive: str | None = None, *,
               exact_version: str | None = None, prerelease: bool = False) -> bool:
    have = _version_info(candidate)
    wanted = _version_info(minimum)
    upper = _version_info(maximum_exclusive) if maximum_exclusive else None
    if not have or not wanted:
        return False
    if (have[1] or prerelease) and not wanted[1]:
        return False
    if exact_version and have[0] != (_version_info(exact_version) or ((-1, -1, -1), False))[0]:
        return False
    if have[0] < wanted[0]:
        return False
    return not upper or have[0] < upper[0]


def _read(path: Path) -> str:
    try:
        if not os.path.lexists(path):
            return ''
        from packpilot_core.modules.path_safety import reject_reparse_path
        reject_reparse_path(path)
        if not path.is_file() or path.stat().st_size > _MAX_PROJECT_FILE:
            return ''
        return path.read_text(encoding='utf-8-sig', errors='replace')
    except OSError:
        return ''


def _add(rows: dict[str, list[dict[str, Any]]], tool: str, value: str, source: str, *, exact: bool = False) -> None:
    minimum, maximum = _constraint_bounds(value)
    if minimum:
        row = {'minimum': minimum, 'source': source}
        if maximum:
            row['maximum_exclusive'] = maximum
        if exact and len(minimum.split('.')) == 3:
            row['exact_version'] = minimum
            if re.search(r'-[0-9A-Za-z]', str(value)):
                row['unsupported_constraint'] = True
        if ('||' in str(value) or re.search(r'(^|[\s,])>(?![=])\s*\d', str(value))
                or '!=' in str(value)):
            row['unsupported_constraint'] = True
        rows.setdefault(tool, []).append(row)


def _pom_java_requirement(text: str) -> str | None:
    if not text:
        return None
    try:
        root = ET.fromstring(text)
        for element in root.iter():
            name = element.tag.rsplit('}', 1)[-1]
            if name in {'maven.compiler.release', 'maven.compiler.source', 'maven.compiler.target'}:
                if element.text and _minimum(element.text):
                    return _minimum(element.text)
            if name == 'properties':
                for child in list(element):
                    prop = child.tag.rsplit('}', 1)[-1]
                    if prop in {'maven.compiler.release', 'maven.compiler.source', 'maven.compiler.target'}:
                        if child.text and _minimum(child.text):
                            return _minimum(child.text)
    except ET.ParseError:
        return None
    return None


def _wrapper_version(text: str, prefix: str) -> str | None:
    match = re.search(r'distributionUrl\s*=\s*[^\r\n]*?' + re.escape(prefix) + r'-(\d+(?:\.\d+){1,2})(?:-[^/\\?#]+)?-(?:bin|all)\.zip', text, re.I)
    return match.group(1) if match else None


def detect_requirements(root: str | Path) -> dict[str, dict[str, str]]:
    """Return explicit minimum SDK versions declared by common project files.

    When several files constrain one SDK, the strongest numeric lower bound is
    retained and all contributing files are recorded.
    """
    root = Path(root).expanduser().absolute()
    from packpilot_core.modules.path_safety import reject_reparse_path
    reject_reparse_path(root)
    if not root.is_dir():
        return {}
    rows: dict[str, list[dict[str, Any]]] = {}

    nvmrc = _read(root / '.nvmrc').strip().lstrip('v')
    if nvmrc:
        pinned, exact = _pinned_range(nvmrc)
        _add(rows, 'node', pinned, '.nvmrc', exact=exact)
    package_text = _read(root / 'package.json')
    if package_text:
        try:
            package = json.loads(package_text)
            if isinstance(package, dict):
                engines = package.get('engines') if isinstance(package.get('engines'), dict) else {}
                for key in ('node', 'npm'):
                    if isinstance(engines.get(key), str):
                        _add(rows, key, engines[key], f'package.json engines.{key}')
                manager = package.get('packageManager')
                if isinstance(manager, str):
                    match = re.match(r'\s*(pnpm|yarn|bun)@([^+\s]+)', manager, re.I)
                    if match:
                        _add(rows, match.group(1).casefold(), match.group(2), 'package.json packageManager', exact=True)
        except (ValueError, TypeError):
            pass

    gomod = re.search(r'^go\s+(\d+\.\d+(?:\.\d+)?)', _read(root / 'go.mod'), re.M)
    if gomod:
        _add(rows, 'go', gomod.group(1), 'go.mod')

    cargo_text = _read(root / 'Cargo.toml')
    cargo = re.search(r'^rust-version\s*=\s*["\']([^"\']+)', cargo_text, re.M)
    if cargo:
        _add(rows, 'rustc', cargo.group(1), 'Cargo.toml rust-version')
    rust_toolchain = _read(root / 'rust-toolchain.toml') or _read(root / 'rust-toolchain')
    if rust_toolchain:
        channel = re.search(r'^\s*channel\s*=\s*["\']([^"\']+)', rust_toolchain, re.M)
        if channel:
            pinned, exact = _pinned_range(channel.group(1))
            _add(rows, 'rustc', pinned, 'rust-toolchain channel', exact=exact)

    global_json = _read(root / 'global.json')
    if global_json:
        try:
            version = (json.loads(global_json).get('sdk') or {}).get('version')
            if isinstance(version, str):
                _add(rows, 'dotnet', version, 'global.json')
        except (ValueError, TypeError, AttributeError):
            pass

    pyver = _read(root / '.python-version').strip()
    if pyver:
        pinned, exact = _pinned_range(pyver)
        _add(rows, 'python', pinned, '.python-version', exact=exact)
    pyproject = _read(root / 'pyproject.toml')
    requires_python = re.search(r'^requires-python\s*=\s*["\']([^"\']+)', pyproject, re.M)
    if requires_python:
        _add(rows, 'python', requires_python.group(1), 'pyproject.toml requires-python')

    java_version = _read(root / '.java-version').strip()
    if java_version:
        pinned, exact = _pinned_range(java_version)
        _add(rows, 'javac', pinned, '.java-version', exact=exact)
    pom = _read(root / 'pom.xml')
    if pom:
        _add(rows, 'javac', _pom_java_requirement(pom) or '', 'pom.xml compiler requirement')
    maven_wrapper = _read(root / '.mvn' / 'wrapper' / 'maven-wrapper.properties')
    maven_version = _wrapper_version(maven_wrapper, 'apache-maven')
    if maven_version:
        _add(rows, 'maven', maven_version, '.mvn/wrapper/maven-wrapper.properties', exact=True)
    gradle_wrapper = _read(root / 'gradle' / 'wrapper' / 'gradle-wrapper.properties')
    gradle_version = _wrapper_version(gradle_wrapper, 'gradle')
    if gradle_version:
        _add(rows, 'gradle', gradle_version, 'gradle/wrapper/gradle-wrapper.properties', exact=True)
    for filename in ('build.gradle', 'build.gradle.kts'):
        text = _read(root / filename)
        if text:
            toolchain = re.search(r'JavaLanguageVersion\s*\.of\s*\(\s*(\d+)\s*\)', text)
            enum_version = re.search(r'JavaVersion\.VERSION_(\d+)', text)
            match = toolchain or enum_version
            if match:
                _add(rows, 'javac', match.group(1), filename + ' Java toolchain')

    fvm = _read(root / '.fvmrc')
    if fvm:
        try:
            value = json.loads(fvm)
            if isinstance(value, dict) and isinstance(value.get('flutter'), str):
                pinned, exact = _pinned_range(value['flutter'])
                _add(rows, 'flutter', pinned, '.fvmrc', exact=exact)
        except (ValueError, TypeError):
            pinned, exact = _pinned_range(fvm)
            _add(rows, 'flutter', pinned, '.fvmrc', exact=exact)
    dart_version = _read(root / '.dart-version').strip()
    if dart_version:
        pinned, exact = _pinned_range(dart_version)
        _add(rows, 'dart', pinned, '.dart-version', exact=exact)
    pubspec = _read(root / 'pubspec.yaml')
    if pubspec:
        env_block = re.search(r'(?ms)^environment\s*:\s*\n((?:^[ \t]+.*\n?)*)', pubspec)
        if env_block:
            for line in env_block.group(1).splitlines():
                match = re.match(r'^\s*(sdk|flutter)\s*:\s*["\']?([^"\'#]+)', line)
                if match:
                    _add(rows, 'dart' if match.group(1) == 'sdk' else 'flutter',
                         match.group(2).strip(), 'pubspec.yaml environment.' + match.group(1))

    cmake = _read(root / 'CMakeLists.txt')
    cmake_min = re.search(r'cmake_minimum_required\s*\(\s*VERSION\s+(\d+(?:\.\d+){0,2})', cmake, re.I)
    if cmake_min:
        _add(rows, 'cmake', cmake_min.group(1), 'CMakeLists.txt')
    meson = _read(root / 'meson.build')
    meson_min = re.search(r'meson_version\s*:\s*["\']([^"\']+)', meson, re.I)
    if meson_min:
        _add(rows, 'meson', meson_min.group(1), 'meson.build')

    tool_versions = _read(root / '.tool-versions')
    tool_map = {'nodejs': 'node', 'python': 'python', 'rust': 'rustc', 'golang': 'go',
                'java': 'javac', 'maven': 'maven', 'gradle': 'gradle', 'flutter': 'flutter',
                'dart': 'dart', 'cmake': 'cmake', 'meson': 'meson', 'ninja': 'ninja'}
    for line in tool_versions.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0] in tool_map:
            pinned, exact = _pinned_range(parts[1])
            _add(rows, tool_map[parts[0]], pinned, '.tool-versions ' + parts[0], exact=exact)

    result: dict[str, dict[str, str]] = {}
    for tool, constraints in sorted(rows.items()):
        usable = [row for row in constraints if _tuple(row['minimum']) is not None]
        if not usable:
            continue
        strongest = max(usable, key=lambda row: _tuple(row['minimum']) or (0,))
        maxima = [row.get('maximum_exclusive') for row in usable if row.get('maximum_exclusive')]
        maximum = min(maxima, key=lambda value: _tuple(value) or (999, 999, 999)) if maxima else None
        sources = sorted({row['source'] for row in usable})
        combined = {'minimum': strongest['minimum'], 'source': '; '.join(sources)}
        if maximum:
            combined['maximum_exclusive'] = maximum
        exact_values = sorted({row['exact_version'] for row in usable if row.get('exact_version')})
        if len(exact_values) == 1:
            combined['exact_version'] = exact_values[0]
        if any(row.get('unsupported_constraint') for row in usable):
            combined['invalid_constraint'] = 'Alternatifli veya katı sürüm aralığı güvenli biçimde çözümlenemedi; gereksinimi sadeleştirin.'
        elif len(exact_values) > 1:
            combined['invalid_constraint'] = 'Birden fazla dosya farklı kesin SDK sürümü istiyor.'
        elif exact_values and ((_tuple(exact_values[0]) or (0,)) < (_tuple(strongest['minimum']) or (0,))
                               or (maximum and (_tuple(exact_values[0]) or (0,)) >= (_tuple(maximum) or (0,)))):
            combined['invalid_constraint'] = 'Kesin SDK sürümü diğer alt/üst sürüm kısıtlarıyla çelişiyor.'
        elif maximum and (_tuple(strongest['minimum']) or (0,)) >= (_tuple(maximum) or (0,)):
            combined['invalid_constraint'] = 'Beyan edilen sürüm aralığının alt ve üst sınırları çelişiyor.'
        result[tool] = combined
    return result


def _run_version(path: str, args: tuple[str, ...], timeout: int = 8):
    from packpilot_core.services.toolchain_center import run_tool_command
    return run_tool_command(path, args, timeout=timeout)


def installed_candidates(tool: str, *, path_value: str | None = None) -> list[dict[str, Any]]:
    """Probe every PATH copy of a known SDK, retaining only successful version runs."""
    command = TOOL_VERSION_COMMANDS.get(tool)
    if not command:
        return []
    path_value = os.environ.get('PATH', '') if path_value is None else path_value
    seen: set[str] = set()
    paths: list[str] = []
    for directory in path_value.split(os.pathsep):
        hit = shutil.which(command[0], path=directory) if directory else None
        if hit:
            normalized = os.path.normcase(os.path.realpath(hit))
            if normalized not in seen:
                seen.add(normalized)
                paths.append(hit)
    if not paths:
        status_key = {'javac': 'java'}.get(tool, tool)
        try:
            from tool_check import check_tools
            fallback = check_tools().get(status_key, {}).get('path')
            if fallback:
                paths.append(str(fallback))
        except (OSError, ValueError, KeyError):
            pass
    candidates: list[dict[str, Any]] = []
    for path in paths:
        try:
            proc = _run_version(path, command[1:])
        except (OSError, subprocess.SubprocessError):
            continue
        output = ((proc.stdout or '') + '\n' + (proc.stderr or '')).strip()
        info = _version_info(output)
        if proc.returncode == 0 and info:
            candidates.append({'path': str(Path(path).absolute()), 'version': '.'.join(map(str, info[0])),
                               'raw_version': output, 'prerelease': info[1], 'healthy': True})
    return candidates


def compatible_candidates(minimum: str, candidates: list[dict[str, Any]], *,
                          maximum_exclusive: str | None = None, exact_version: str | None = None) -> list[dict[str, Any]]:
    """Return only healthy, stable candidates satisfying the complete version range."""
    compatible = [c for c in candidates if isinstance(c, dict) and isinstance(c.get('path'), str)
                  and isinstance(c.get('version'), str) and c.get('healthy', True) is not False
                  and _satisfies(c['version'], minimum, maximum_exclusive, exact_version=exact_version,
                                 prerelease=bool(c.get('prerelease')))]
    return sorted(compatible, key=lambda c: _tuple(c['version']) or (999, 999, 999))


def select_candidate(minimum: str, candidates: list[dict[str, Any]], *, maximum_exclusive: str | None = None,
                     exact_version: str | None = None, selected_path: str | None = None) -> dict[str, Any] | None:
    """Choose a user-pinned compatible SDK, otherwise the lowest compatible version."""
    wanted = _tuple(minimum)
    if not wanted:
        return None
    compatible = compatible_candidates(minimum, candidates, maximum_exclusive=maximum_exclusive, exact_version=exact_version)
    if selected_path is not None:
        selected_norm = os.path.normcase(os.path.realpath(selected_path))
        return next((c for c in compatible
                     if os.path.normcase(os.path.realpath(c['path'])) == selected_norm), None)
    return compatible[0] if compatible else None


def _probe_status(info, minimum: str, maximum_exclusive: str | None = None, exact_version: str | None = None) -> dict[str, Any]:
    if not info or not getattr(info, 'installed', False):
        return {'status': 'missing', 'detail': 'Araç kurulu değil.'}
    if not getattr(info, 'healthy', False) or not _tuple(getattr(info, 'version', '') or ''):
        return {'status': 'unverified', 'detail': 'Sürüm veya sağlık doğrulanamadı.'}
    if _satisfies(info.version, minimum, maximum_exclusive, exact_version=exact_version):
        return {'status': 'compatible', 'detail': 'Kurulu sürüm gereksinimi karşılıyor.',
                'selected_path': info.path, 'selected_version': info.version}
    requirement = f'>= {minimum}' + (f' ve < {maximum_exclusive}' if maximum_exclusive else '')
    return {'status': 'version_mismatch', 'detail': f'Kurulu {info.version}, gerekli aralık {requirement}.'}


def evaluate_requirements(root: str | Path, *, probe: Callable = probe_tool,
                          candidate_provider: Callable | None = None,
                          selected_paths: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """Compare requirements against all installed candidates, not only PATH[0]."""
    results = []
    use_candidates = candidate_provider is not None or probe is probe_tool
    provider = candidate_provider or installed_candidates
    selected_paths = selected_paths or {}
    for tool, req in sorted(detect_requirements(root).items()):
        item: dict[str, Any] = {'tool': tool, 'required': req['minimum'], 'source': req['source']}
        if req.get('maximum_exclusive'):
            item['maximum_exclusive'] = req['maximum_exclusive']
        if req.get('exact_version'):
            item['exact_version'] = req['exact_version']
        if req.get('invalid_constraint'):
            item.update(status='invalid_constraint', detail=req['invalid_constraint'])
            results.append(item)
            continue
        if use_candidates:
            try:
                candidates = provider(tool)
            except (OSError, ValueError, TypeError, subprocess.SubprocessError):
                candidates = []
            chosen = select_candidate(req['minimum'], candidates, maximum_exclusive=req.get('maximum_exclusive'),
                                      exact_version=req.get('exact_version'), selected_path=selected_paths.get(tool))
            item['candidate_count'] = len(candidates)
            item['candidates'] = [{'path': c['path'], 'version': c['version']} for c in candidates]
            if chosen:
                item.update(status='compatible', selected_path=chosen['path'], selected_version=chosen['version'],
                            detail='Gereksinimi karşılayan SDK seçildi.' if tool in selected_paths else
                                   'Gereksinimi karşılayan en düşük kurulu SDK seçildi.')
            elif tool in selected_paths:
                item.update(status='selection_invalid', detail='Seçilen SDK kurulu adaylar arasında değil veya minimum sürümü karşılamıyor.')
            elif candidates:
                best = max(candidates, key=lambda c: _tuple(c['version']) or (0,))
                requirement = f'>= {req["minimum"]}' + (f' ve < {req["maximum_exclusive"]}' if req.get('maximum_exclusive') else '')
                item.update(status='version_mismatch', detail=f'Kurulu en yüksek sürüm {best["version"]}, gerekli aralık {requirement}.')
            else:
                item.update(_probe_status(probe(tool), req['minimum'], req.get('maximum_exclusive'), req.get('exact_version')))
        else:
            item.update(_probe_status(probe(tool), req['minimum'], req.get('maximum_exclusive'), req.get('exact_version')))
        results.append(item)
    return results


def load_selections(path: str | Path | None = None) -> dict[str, str]:
    path = Path(path or _DEFAULT_SELECTION_FILE).expanduser()
    try:
        from packpilot_core.modules.path_safety import reject_reparse_path
        reject_reparse_path(path)
        if not path.is_file() or path.stat().st_size > _MAX_SELECTION_FILE:
            return {}
        raw = path.read_text(encoding='utf-8-sig')
        def unique(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError('Yinelenen SDK seçim alanı.')
                result[key] = value
            return result
        data = json.loads(raw, object_pairs_hook=unique)
        selections = data.get('selections') if isinstance(data, dict) and data.get('schema') == 1 else None
        if not isinstance(selections, dict):
            return {}
        return {tool: value for tool, value in selections.items()
                if tool in _TOOL_KEYS and isinstance(value, str) and value and len(value) <= 2048}
    except (OSError, ValueError, TypeError):
        return {}


def save_selections(selections: dict[str, str], path: str | Path | None = None) -> Path:
    from packpilot_core.storage import atomic_write_json
    from packpilot_core.modules.path_safety import reject_reparse_path
    path = Path(path or _DEFAULT_SELECTION_FILE).expanduser().absolute()
    if not isinstance(selections, dict) or set(selections) - _TOOL_KEYS:
        raise ValueError('SDK seçimleri bilinmeyen araç içeriyor.')
    cleaned = {}
    for tool, value in selections.items():
        if not isinstance(value, str) or not value or len(value) > 2048 or any(ord(c) < 32 for c in value):
            raise ValueError('SDK seçim yolu geçersiz.')
        cleaned[tool] = value
    reject_reparse_path(path.parent, allow_missing=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    reject_reparse_path(path, allow_missing=True)
    atomic_write_json(path, {'schema': 1, 'selections': cleaned}, max_bytes=_MAX_SELECTION_FILE)
    return path


def apply_selected_toolchains(environment: dict[str, str], results: list[dict[str, Any]]) -> dict[str, str]:
    """Return a private build environment with selected SDK directories first."""
    env = dict(environment)
    directories: list[str] = []
    for row in results:
        if row.get('status') != 'compatible' or not row.get('selected_path'):
            continue
        executable = Path(row['selected_path']).expanduser().absolute()
        directory = str(executable.parent)
        if os.path.isdir(directory):
            directories.append(directory)
        tool = row['tool']
        if tool in {'javac', 'java'} and executable.parent.name.casefold() == 'bin':
            env['JAVA_HOME'] = str(executable.parent.parent)
        elif tool == 'dotnet':
            env['DOTNET_ROOT'] = str(executable.parent)
        elif tool == 'flutter' and executable.parent.name.casefold() == 'bin':
            env['FLUTTER_ROOT'] = str(executable.parent.parent)
    existing = env.get('PATH', '')
    combined = []
    seen = set()
    for value in [*directories, *existing.split(os.pathsep)]:
        if not value:
            continue
        normalized = os.path.normcase(os.path.realpath(value))
        if normalized not in seen:
            seen.add(normalized)
            combined.append(value)
    env['PATH'] = os.pathsep.join(combined)
    return env


def resolve_project_toolchains(root: str | Path, environment: dict[str, str] | None = None, *,
                                selection_file: str | Path | None = None,
                                candidate_provider: Callable | None = None,
                                probe: Callable = probe_tool) -> dict[str, Any]:
    """Resolve explicit project SDK constraints and return the isolated build env.

    Any declared SDK requirement that is missing, too old, or unverifiable blocks
    the build. No SDK is installed or downloaded by this function.
    """
    selections = load_selections(selection_file)
    results = evaluate_requirements(root, probe=probe, candidate_provider=candidate_provider,
                                    selected_paths=selections)
    failures = [row for row in results if row.get('status') != 'compatible']
    env = apply_selected_toolchains(environment or os.environ, results) if not failures else dict(environment or os.environ)
    return {'ready': not failures, 'requirements': results, 'failures': failures,
            'selected': {row['tool']: {'path': row['selected_path'], 'version': row['selected_version']}
                         for row in results if row.get('status') == 'compatible'},
            'environment': env, 'selection_file': str(selection_file or _DEFAULT_SELECTION_FILE)}
