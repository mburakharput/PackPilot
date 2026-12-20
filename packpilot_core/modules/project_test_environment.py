"""Content-addressed Python test venv, outside the verified source workspace.

Never install into system Python or run pip build hooks; only package indexes and
binary distributions are permitted. A dependency change creates a distinct env.
"""
import hashlib
import json
import os
import platform
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

CACHE_SCHEMA = 2

MANIFESTS = ('requirements.txt', 'requirements-test.txt', 'requirements-dev.txt')
# No pip flags, VCS, editable installs, relative paths or direct URL dependencies.
_SAFE_REQ = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]*(?:\[[A-Za-z0-9_,.-]+\])?(?:\s*(?:===|==|~=|>=|<=|!=|>|<)\s*[A-Za-z0-9_.!+*,-]+(?:\s*,\s*(?:===|==|~=|>=|<=|!=|>|<)\s*[A-Za-z0-9_.!+*,-]+)*)?(?:\s*;\s*[A-Za-z0-9_ ."\x27<>=!()-]+)?$')


# Permit only local, plain requirements-file includes. This is NOT general pip
# options parsing: index URLs, editable/VCS sources and constraints remain denied.
_SAFE_INCLUDE = re.compile(r'^-r\s+([A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*)$')


def declared_requirements(root):
    root = Path(root).resolve()
    values, inputs = [], {}
    processed = set()

    def read_file(name, ancestors):
        # Includes are relative to the including file and confined to the
        # verified project; no absolute paths, '..', symlinks or junctions.
        if len(ancestors) >= 16:
            raise ValueError('Test bağımlılığı dosya zinciri çok derin: ' + name)
        rel = Path(name)
        if rel.is_absolute() or any(part in ('', '.', '..') for part in rel.parts):
            raise ValueError('Test bağımlılığı dosyası güvenli değil: ' + name)
        path = root / rel
        if not path.is_file() or any(node.is_symlink() or node.is_junction()
                                     for node in (path, *list(path.parents)[:len(rel.parts)-1])):
            raise ValueError('Test bağımlılığı dosyası güvenli değil: ' + name)
        if path.stat().st_size > 256 * 1024:
            raise ValueError('Test bağımlılığı dosyası güvenli değil: ' + name)
        key = rel.as_posix()
        if key in ancestors:
            raise ValueError('Test bağımlılığı dosyalarında döngü: ' + key)
        if key in processed:
            return
        content = path.read_bytes()
        inputs[key] = hashlib.sha256(content).hexdigest()
        for line in content.decode('utf-8-sig').splitlines():
            item = line.split('#', 1)[0].strip()
            if not item:
                continue
            include = _SAFE_INCLUDE.fullmatch(item)
            if include:
                child = (rel.parent / include.group(1)).as_posix()
                read_file(child, (*ancestors, key))
            elif _SAFE_REQ.fullmatch(item) and '@' not in item and '\\' not in item:
                values.append(item)
            else:
                raise ValueError('Otomatik test ortamında güvenli olmayan bağımlılık satırı: ' + key)
        processed.add(key)

    for name in MANIFESTS:
        if (root / name).exists():
            read_file(name, ())
    return list(dict.fromkeys(values)), inputs


def _cache_root():
    base = os.environ.get('LOCALAPPDATA') if os.name == 'nt' else os.environ.get('XDG_CACHE_HOME')
    return Path(base) / 'PackPilot' / 'test-envs' if base else Path.home() / '.cache' / 'packpilot' / 'test-envs'



def _declared_python_constraint(root):
    """Read interpreter bounds without importing or executing project source."""
    root = Path(root)
    for filename in ('pyproject.toml', '.python-version'):
        file = root / filename
        if not file.is_file() or file.is_symlink() or file.is_junction() or file.stat().st_size > 256 * 1024:
            continue
        content = file.read_text(encoding='utf-8-sig', errors='replace')
        if filename == '.python-version':
            version = content.strip()
            if re.fullmatch(r'3\.\d{1,2}(?:\.\d+)?', version):
                return '==' + '.'.join(version.split('.')[:2]) + '.*'
        else:
            # PEP 621 [project] requires-python. Avoid reading unrelated keys.
            match = re.search(r'(?m)^\s*requires-python\s*=\s*["\']([^"\']+)["\']', content)
            if match:
                return match.group(1)
    return None


def _installed_python_candidates():
    """Use installed Windows py launcher interpreters; never download Python."""
    candidates = [str(Path(sys.executable).resolve())]
    if os.name == 'nt':
        launcher = shutil.which('py')
        if launcher:
            try:
                listing = subprocess.run([launcher, '-0p'], text=True, capture_output=True,
                                         timeout=8, check=False)
                for line in (listing.stdout + '\n' + listing.stderr).splitlines():
                    # py -0p emits: -V:3.12 * C:\...\python.exe
                    match = re.search(r'([A-Za-z]:\\[^\r\n]*?python(?:w)?\.exe)', line, re.I)
                    if match:
                        candidates.append(match.group(1).strip())
            except (OSError, subprocess.TimeoutExpired):
                pass
        for version in ('3.12', '3.13', '3.11', '3.10'):
            exe = shutil.which('python' + version)
            if exe:
                candidates.append(exe)
    return list(dict.fromkeys(candidates))


def _python_version(executable):
    try:
        result = subprocess.run([str(executable), '-I', '-c',
                                 'import sys;print("{}.{}.{}".format(*sys.version_info[:3]))'],
                                capture_output=True, text=True, timeout=8, check=False)
        if result.returncode == 0:
            parts = result.stdout.strip().split('.')
            if len(parts) == 3 and all(part.isdigit() for part in parts):
                return tuple(map(int, parts))
    except (OSError, subprocess.TimeoutExpired):
        pass
    return None


def _matches_python_constraint(version, constraint):
    if not constraint:
        return True
    try:
        from packaging.specifiers import SpecifierSet
        return SpecifierSet(constraint).contains('.'.join(map(str, version)), prereleases=True)
    except (ImportError, ValueError):
        # Do not pretend that an unparseable constraint is compatible.
        return False


def select_python_interpreter(root, requirements=(), *, candidates=None):
    """Prefer explicitly supported interpreters, then stable 3.12 for pinned stacks.

    Selection is advisory: pip must still resolve the actual dependency graph.
    """
    constraint = _declared_python_constraint(root)
    available = []
    for exe in (candidates if candidates is not None else _installed_python_candidates()):
        version = _python_version(exe)
        if version and version[0] == 3 and _matches_python_constraint(version, constraint):
            available.append((str(Path(exe).resolve()), version))
    if not available:
        raise RuntimeError('Projeyle uyumlu kurulu Python bulunamadı' +
                           (' (requires-python: ' + constraint + ')' if constraint else ''))
    # A pinned GUI/scientific dependency set can lag the newest CPython ABI.
    # The compatible, proven 3.12 interpreter is preferred when available.
    prefer_stable = bool(requirements) and any(
        re.match(r'(?i)^(?:ffsubsync|pyside6|numpy|scipy|torch|opencv-python)(?:\W|$)', item)
        for item in requirements)
    if prefer_stable:
        stable = next((pair for pair in available if pair[1][:2] == (3, 12)), None)
        if stable:
            return stable
    return available[0]


def _pip_failure_reason(lines):
    """Turn a pip resolver error into a useful, specific failure without altering pins."""
    errors = [line.strip() for line in lines
              if re.search(r'(?i)^(?:ERROR:|  ERROR:)', line.strip())]
    if errors:
        return ' | '.join(errors[-2:])[:1200]
    return ''

def plan(source, mode, *, interpreter=None, cache_root=None, include_nested=True):
    requirements, inputs = declared_requirements(source)
    if mode not in {'pytest', 'pytest-file-isolated', 'project-unittest-regression', 'project-declared-tests', 'python-node-full-validation', 'python-multi-project-validation', 'verified-windows-test-chain'}:
        return None
    if mode == 'project-declared-tests':
        # Explicit contracts may intentionally own their interpreter and setup.
        return None
    # unittest is standard-library, but its interpreter must still be isolated
    # from system/site packages; an empty project venv is safe and reusable.
    from test_recipes import _python_component_dirs
    for folder in (_python_component_dirs(source) if include_nested else ()):
        parent = Path(source) / folder
        if not parent.is_dir() or parent.is_symlink() or parent.is_junction():
            continue
        if not any((parent / name).is_dir() for name in ('tests', 'update_tests')):
            continue
        nested_deps, nested_inputs = declared_requirements(parent)
        requirements.extend(nested_deps)
        inputs.update({folder + '/' + key: value for key, value in nested_inputs.items()})
    executable, python_version = ((str(Path(interpreter).resolve()), _python_version(interpreter))
                                  if interpreter else select_python_interpreter(source, requirements))
    if python_version is None:
        raise RuntimeError('Seçilen Python sürümü doğrulanamadı: ' + executable)
    # Default pytest fallback needs the runner even when project requirements omit it.
    dependencies = list(requirements)
    if (mode.startswith('pytest') or mode in ('python-node-full-validation', 'python-multi-project-validation', 'verified-windows-test-chain')) and not any(re.match(r'^pytest(?:\W|$)', item, re.I) for item in dependencies):
        dependencies.append('pytest')
    if (mode.startswith('pytest') or mode in ('python-node-full-validation', 'python-multi-project-validation', 'verified-windows-test-chain')) and any(re.search(r'(?i)\b(?:pyside6|pyqt[56])\b', item) for item in dependencies) and not any(re.match(r'^pytest-qt(?:\W|$)', item, re.I) for item in dependencies):
        dependencies.append('pytest-qt')
    # A local custom wheel is part of the dependency identity. Changing a wheel
    # must invalidate the previous successful environment and test evidence.
    from test_wheel_recovery import wheel_candidates
    from test_local_package_sources import verified_sources
    for record in verified_sources(source):
        inputs['verified-source/' + record['name'] + '/' + record['version']] = record['sha256']
    manifest = Path(source) / 'packpilot-test-wheels.json'
    if manifest.is_file():
        inputs['verified-source/manifest'] = hashlib.sha256(manifest.read_bytes()).hexdigest()
    for dependency in dependencies:
        pinned = _PINNED.fullmatch(dependency.strip()) if '_PINNED' in globals() else None
        if pinned:
            for wheel in wheel_candidates(source, pinned.group(1), pinned.group(2)):
                inputs['wheel/' + wheel.name] = hashlib.sha256(wheel.read_bytes()).hexdigest()
    digest = hashlib.sha256(json.dumps({'schema': CACHE_SCHEMA, 'platform': sys.platform,
                                       'machine': platform.machine(), 'exe': executable,
                                       'version': list(python_version), 'deps': dependencies,
                                       'manifest': inputs}, sort_keys=True).encode()).hexdigest()[:24]
    directory = Path(cache_root) / digest if cache_root else _cache_root() / digest
    return {'source': str(Path(source).resolve()), 'root': directory, 'python': directory / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python'), 'marker': directory / 'packpilot-ready.json', 'dependencies': dependencies, 'inputs': inputs, 'key': digest, 'base_python': executable, 'python_version': python_version}


# Explicit policy for fallback; experimental never counts as an exact lockfile result.
POLICIES = ('strict', 'compatible', 'experimental')
_MISSING = re.compile(r'(?i)No matching distribution found for\s+([A-Za-z0-9_.-]+)==([A-Za-z0-9_.!+*-]+)')
_UNAVAILABLE = re.compile(r'(?i)No matching distribution found for\s+([A-Za-z0-9_.-]+(?:\s*(?:[!<>=~]+)\s*[A-Za-z0-9_.!+*,-]+)?)')
_PINNED = re.compile(r'^([A-Za-z0-9_.-]+)==([A-Za-z0-9_.!+*-]+)$')


def dependency_policy(value=None):
    policy = (value if value is not None else os.environ.get('PACKPILOT_TEST_DEPENDENCY_POLICY', 'strict')).strip().lower()
    if policy not in POLICIES:
        raise ValueError('Geçersiz test bağımlılığı politikası: ' + policy)
    return policy


def _missing_pin(lines):
    for line in reversed(lines):
        match = _MISSING.search(line)
        if match:
            return match.group(1), match.group(2)
    return None


def _unavailable_requirement(lines):
    for line in reversed(lines):
        match = _UNAVAILABLE.search(line)
        if match:
            return match.group(1).strip()
    return None


def _other_unavailable(lines, current_name):
    requirement = _unavailable_requirement(lines)
    if not requirement:
        return None
    name = re.split(r'[!<>=~ ]', requirement, maxsplit=1)[0]
    if name.casefold().replace('_', '-') != current_name.casefold().replace('_', '-'):
        return requirement
    return None

def _version_parts(value):
    parts = value.split('.')
    if not parts or not all(x.isdigit() for x in parts):
        return None
    return tuple(int(x) for x in parts)


def _alternate_versions(lines, name, old, policy):
    """Only select explicitly listed versions, deterministically, with a strict cap."""
    old_parts = _version_parts(old)
    if old_parts is None and policy == 'experimental' and '+' in old:
        # Local build identifiers are often private and absent from indexes.
        # An upstream public version is ONLY an experimental candidate.
        old_parts = _version_parts(old.split('+', 1)[0])
    if old_parts is None:
        return []
    candidates = []
    for line in lines:
        if 'from versions:' not in line:
            continue
        tail = line.split('from versions:', 1)[1]
        for item in re.split(r'[,\s]+', tail):
            value = item.strip().strip(')')
            parsed = _version_parts(value)
            if parsed is None or (parsed == old_parts and '+' not in old):
                continue
            if policy == 'compatible':
                # Semver-ish caution: pre-1.0 must stay in the same minor;
                # stable major releases must stay in the same major.
                if old_parts[0] == 0:
                    if parsed[:2] != old_parts[:2]:
                        continue
                elif parsed[0] != old_parts[0]:
                    continue
            candidates.append((parsed, value))
    # Prefer the numerically closest higher versions, then lower versions.
    candidates = sorted(set(candidates), key=lambda item: (item[0] < old_parts, abs((item[0] + (0,0,0))[0] - (old_parts + (0,0,0))[0]),
                                        abs((item[0] + (0,0,0))[1] - (old_parts + (0,0,0))[1]),
                                        abs((item[0] + (0,0,0))[2] - (old_parts + (0,0,0))[2]), item[0]))
    return [item[1] for item in candidates[:3]]


def _replace_direct_pin(deps, name, old, new):
    result = list(deps)
    for index, entry in enumerate(result):
        found = _PINNED.fullmatch(entry.strip())
        if found and found.group(1).casefold().replace('_', '-') == name.casefold().replace('_', '-') and found.group(2) == old:
            result[index] = found.group(1) + '==' + new
            return result
    return None


def _cache_paths(spec, policy):
    """All state must live under the selected cache root, not a marker path."""
    from path_safety import reject_reparse_path
    root = Path(spec['root'])
    key = spec['key']
    if (not isinstance(key, str) or not re.fullmatch(r'[a-f0-9]{24}', key)
            or not root.is_absolute() or root.name != key):
        raise RuntimeError('Test önbelleği kimliği geçersiz')
    # Production always supplies a Windows venv layout on Windows. Older
    # callers may supply a POSIX layout in mocked test specs; constrain both
    # to the owned directory and reject all other paths.
    exe = Path(spec['python'])
    marker = Path(spec['marker'])
    if exe not in (root / 'bin/python', root / 'Scripts/python.exe') or marker != root / 'packpilot-ready.json':
        raise RuntimeError('Test önbelleği dosya yolu geçersiz')
    if policy != 'strict':
        relative = exe.relative_to(root)
        root = root.parent / hashlib.sha256((key + ':' + policy).encode()).hexdigest()[:24]
        exe = root / relative
        marker = root / 'packpilot-ready.json'
    for path in (root, exe, marker):
        reject_reparse_path(path, allow_missing=True)
    return root, exe, marker


def _cache_marker(spec, exe, policy, substitutions):
    from build_receipt import sha256
    from path_safety import reject_reparse_path
    reject_reparse_path(exe)
    if not exe.is_file():
        raise RuntimeError('Test ortamı yürütücüsü normal dosya değil')
    return {'schema': CACHE_SCHEMA, 'key': spec['key'], 'inputs': spec['inputs'],
            'base_python': spec['base_python'], 'python_version': list(spec['python_version']),
            'dependencies': spec['dependencies'], 'policy': policy,
            'interpreter_sha256': sha256(exe), 'substitutions': substitutions}


def _valid_cache_marker(spec, exe, marker, policy):
    if not exe.is_file() or not marker.is_file() or marker.stat().st_size > 2 * 1024 * 1024:
        return None
    try:
        info = json.loads(marker.read_text(encoding='utf-8'))
        if not isinstance(info, dict) or not isinstance(info.get('substitutions'), list):
            return None
        if policy == 'strict' and info['substitutions']:
            return None
        if info == _cache_marker(spec, exe, policy, info['substitutions']):
            return info
    except (OSError, ValueError, TypeError):
        pass
    return None


def prepare(spec, *, run=None, emit=print, policy=None):
    """Create/reuse an isolated test environment under an advisory process lock.

    Cache state is local, not cryptographically authenticated; it cannot
    replace project tests. The lock protects preparation, not subsequent use.
    """
    if spec is None:
        return None
    from process_file_lock import exclusive_state_lock
    policy = dependency_policy(policy)
    root, exe, marker = _cache_paths(spec, policy)
    with exclusive_state_lock(root, timeout=30):
        root, exe, marker = _cache_paths(spec, policy)
        return _prepare_locked(spec, root, exe, marker, run=run, emit=emit, policy=policy)


def _prepare_locked(spec, root, exe, marker, *, run, emit, policy):
    info = _valid_cache_marker(spec, exe, marker, policy)
    if info is not None:
        emit('TEST_ENVIRONMENT=' + json.dumps({'status': 'reused', 'key': spec['key'], 'policy': policy,
                                               'substitutions': info['substitutions'],
                                               'exact': not info['substitutions']}))
        return str(exe)
    root.parent.mkdir(parents=True, exist_ok=True)
    if root.exists():
        # A cache directory is owned by its content-derived name. Never
        # follow a linked cache location or reset an unrelated directory.
        from path_safety import reject_reparse_path
        reject_reparse_path(root)
        if not root.is_dir() or not re.fullmatch(r'[a-f0-9]{24}', root.name):
            raise RuntimeError('Test önbelleği güvenli biçimde sıfırlanamıyor: ' + str(root))
        shutil.rmtree(root)
    root.mkdir()
    emit('TEST_ENVIRONMENT=' + json.dumps({'status': 'creating', 'key': spec['key'], 'policy': policy,
                                           'python': '.'.join(map(str, spec['python_version']))}))
    history = []
    from test_wheel_recovery import wheel_candidates, rewrite_wheel_requirement
    from test_local_package_sources import verified_sources, matching_verified_source
    source_dir = spec.get('source')
    # A previous interrupted build's wheel must never count as fresh output.
    wheelhouse = Path(tempfile.mkdtemp(prefix=root.name + '-wheels-', dir=root.parent))
    def call(argv):
        history.clear()
        def report(line):
            line = str(line).rstrip()
            history.append(line)
            if len(history) > 120:
                del history[:-120]
            emit(line)
        if run:
            result = run(argv, cwd=str(root.parent), env=os.environ.copy(), on_line=report)
        else:
            result = subprocess.run(argv, cwd=str(root.parent), env=os.environ.copy(),
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, errors='replace')
            for line in result.stdout.splitlines()[-120:]:
                report(line)
        return result.returncode
    local_package_paths = {}
    def install(deps, *, links=(), allow_source=False):
        # Source builds can execute setup/build hooks; require a separate explicit
        # opt-in even when experimental wheel metadata recovery is enabled.
        argv = [str(exe), '-m', 'pip', 'install', '--disable-pip-version-check',
                '--prefer-binary' if allow_source else '--only-binary=:all:']
        for link in links:
            argv += ['--find-links', str(link)]
        # An exact private wheel is passed as a file, never as a PyPI lookup.
        # Other packages and dependencies continue through pip's normal resolver.
        args = []
        for requirement in deps:
            pin = _PINNED.fullmatch(requirement.strip())
            key = (pin.group(1).casefold().replace('_', '-'), pin.group(2)) if pin else None
            args.append(str(local_package_paths.get(key, requirement)))
        return call([*argv, '--', *args])
    try:
        if call([spec['base_python'], '-m', 'venv', '--copies', str(root)]) != 0:
            raise RuntimeError('Sanal ortam oluşturulamadı')
        if not exe.is_file():
            raise RuntimeError('Sanal ortam Python yürütücüsü bulunamadı')
        effective_deps = list(spec['dependencies'])
        substitutions = []
        if effective_deps:
            # A project's exact, local-version wheel is preferred to remote indexes.
            # Nothing found is executed; only verified wheel files are used.
            local_links = []
            if source_dir:
                for item in effective_deps:
                    pinned = _PINNED.fullmatch(item.strip())
                    if pinned:
                        matches = wheel_candidates(source_dir, pinned.group(1), pinned.group(2))
                        if matches:
                            from test_wheel_recovery import safe_wheel_metadata
                            for wheel in matches:
                                safe_wheel_metadata(wheel, pinned.group(1), pinned.group(2))
                            if len(matches) != 1:
                                raise RuntimeError('Özel paket için birden fazla yerel wheel bulundu: ' + pinned.group(1))
                            local_package_paths[(pinned.group(1).casefold().replace('_', '-'), pinned.group(2))] = matches[0]
                            local_links.extend(str(w.parent) for w in matches)
                            emit('TEST_DEPENDENCY_RECOVERY=' + json.dumps({'status': 'local-wheel', 'package': pinned.group(1),
                                                                         'requested': pinned.group(2), 'count': len(matches)}))
            # Build only explicitly declared and SHA-256 verified local source
            # archives, in the isolated test venv and before ANY project tests.
            # A missing private wheel may not be invented from a public release.
            local_sources = verified_sources(source_dir) if source_dir else []
            for item in effective_deps:
                pinned = _PINNED.fullmatch(item.strip())
                if not pinned:
                    continue
                if source_dir and wheel_candidates(source_dir, pinned.group(1), pinned.group(2)):
                    continue
                record = matching_verified_source(local_sources, pinned.group(1), pinned.group(2))
                if not record:
                    continue
                wheelhouse.mkdir(parents=True, exist_ok=True)
                emit('TEST_LOCAL_WHEEL=' + json.dumps({'status': 'building', 'package': record['name'],
                                                      'version': record['version'], 'sha256': record['sha256'],
                                                      'test_only': True}))
                # pip wheel executes build hooks; the input must have an explicit
                # hash-matching project declaration. Wheel output is revalidated.
                built_dir = wheelhouse / ('source-' + record['sha256'][:16])
                built_dir.mkdir(parents=True, exist_ok=True)
                code_build = call([str(exe), '-m', 'pip', 'wheel', '--disable-pip-version-check',
                                   '--no-deps', '--wheel-dir', str(built_dir), '--', str(record['path'])])
                if code_build:
                    raise RuntimeError('Doğrulanmış yerel kaynak için wheel üretilemedi: ' + record['name'])
                from test_wheel_recovery import safe_wheel_metadata
                built = []
                for wheel in sorted(built_dir.glob('*.whl')):
                    try:
                        safe_wheel_metadata(wheel, record['name'], record['version'])
                        built.append(wheel)
                    except ValueError:
                        continue
                if len(built) != 1:
                    raise RuntimeError('Üretilen wheel paket kimliği veya sürümü beklenenle eşleşmiyor: ' + record['name'])
                local_package_paths[(pinned.group(1).casefold().replace('_', '-'), pinned.group(2))] = built[0]
                local_links.append(str(built_dir))
                emit('TEST_LOCAL_WHEEL=' + json.dumps({'status': 'verified', 'package': record['name'],
                                                      'version': record['version'], 'test_only': True}))
            local_links = list(dict.fromkeys(local_links))
            code = install(effective_deps, links=local_links)
            recovery_history = list(history)
            # Bound recovery to two missing pins and at most three candidates per pin.
            # Never override a release dependency, and never silently ignore pip check.
            for step in range(2):
                if code == 0 or policy == 'strict':
                    break
                missing = _missing_pin(recovery_history)
                if not missing:
                    break
                name, old = missing
                candidate_versions = _alternate_versions(recovery_history, name, old, policy)
                direct = any(_replace_direct_pin(effective_deps, name, old, candidate) is not None
                             for candidate in candidate_versions)
                if not direct and policy != 'experimental':
                    emit('TEST_DEPENDENCY_RECOVERY=' + json.dumps({'status': 'blocked-transitive', 'package': name,
                                                                 'requested': old, 'policy': policy}))
                    raise RuntimeError('Dolaylı bağımlılık ' + name + '==' + old + ' kesin sürüm koşulu; deneysel mod gerekir')
                if not direct and policy == 'experimental':
                    # Inspect a known direct parent, download its binary wheel without
                    # running setup code, then rewrite only the exact offending metadata
                    # in a temporary wheelhouse. pip check remains mandatory.
                    candidates = [_PINNED.fullmatch(item.strip()) for item in effective_deps]
                    parents = [match for match in candidates if match]
                    downstream_blocker = None
                    for parent in parents[:8]:
                        if not candidate_versions:
                            break
                        parent_name, parent_version = parent.groups()
                        wheelhouse.mkdir(parents=True, exist_ok=True)
                        # pip download does not execute build hooks for binary wheels.
                        obtained = wheel_candidates(source_dir, parent_name, parent_version) if source_dir else []
                        if not obtained:
                            code_download = call([str(exe), '-m', 'pip', 'download', '--disable-pip-version-check',
                                                  '--no-deps', '--only-binary=:all:', '--dest', str(wheelhouse),
                                                  '--', parent_name + '==' + parent_version])
                            if code_download:
                                continue
                            obtained = [w for w in wheelhouse.glob('*.whl') if w.is_file() and not w.is_symlink()]
                        for parent_wheel in obtained[:3]:
                            try:
                                from test_wheel_recovery import safe_wheel_metadata
                                meta = safe_wheel_metadata(parent_wheel, parent_name, parent_version)
                                from packaging.requirements import Requirement
                                from packaging.utils import canonicalize_name
                                if not any(canonicalize_name(Requirement(req).name) == canonicalize_name(name)
                                           and str(Requirement(req).specifier) == '==' + old
                                           and Requirement(req).marker is None for req in meta['requires']):
                                    continue
                                for alternative in candidate_versions:
                                    patched_dir = wheelhouse / ('patched-' + str(step) + '-' + alternative)
                                    patched = rewrite_wheel_requirement(parent_wheel, patched_dir, name, old, alternative)
                                    changed_deps = [str(patched) if x == parent_name + '==' + parent_version else x
                                                    for x in effective_deps]
                                    if root.exists():
                                        shutil.rmtree(root)
                                    root.mkdir()
                                    if call([spec['base_python'], '-m', 'venv', '--copies', str(root)]) or not exe.is_file():
                                        raise RuntimeError('Deneysel sanal ortam oluşturulamadı')
                                    emit('TEST_DEPENDENCY_RECOVERY=' + json.dumps({'status': 'trying-transitive-experimental',
                                                                                 'parent': parent_name, 'package': name,
                                                                                 'requested': old, 'candidate': alternative}))
                                    code = install(changed_deps, links=local_links)
                                    recovery_history = list(history)
                                    if code and _other_unavailable(recovery_history, name):
                                        downstream_blocker = _other_unavailable(recovery_history, name)
                                        emit('TEST_DEPENDENCY_RECOVERY=' + json.dumps({'status': 'blocked-downstream',
                                                                                      'parent': parent_name, 'after': name,
                                                                                      'unavailable': downstream_blocker}))
                                        if os.environ.get('PACKPILOT_TEST_ALLOW_SDIST_BUILD') == '1':
                                            # Explicit opt-in: only temporary experimental test venv,
                                            # never the user's project or publishing environment.
                                            emit('TEST_DEPENDENCY_RECOVERY=' + json.dumps({
                                                'status': 'source-build-opt-in',
                                                'unavailable_as_wheel': downstream_blocker}))
                                            if root.exists():
                                                shutil.rmtree(root)
                                            root.mkdir()
                                            if call([spec['base_python'], '-m', 'venv', '--copies', str(root)]) or not exe.is_file():
                                                raise RuntimeError('Kaynak paket test ortamı oluşturulamadı')
                                            code = install(changed_deps, links=local_links, allow_source=True)
                                            recovery_history = list(history)
                                            if code == 0:
                                                downstream_blocker = None
                                                effective_deps = changed_deps
                                                substitutions.append({'package': name, 'requested': old,
                                                                      'installed': alternative, 'parent': parent_name,
                                                                      'kind': 'experimental-wheel-metadata'})
                                                substitutions.append({'package': 'source-distribution',
                                                                      'kind': 'experimental-source-build'})
                                                break
                                            downstream_blocker = _other_unavailable(recovery_history, name) or downstream_blocker
                                        break
                                    if code == 0:
                                        effective_deps = changed_deps
                                        substitutions.append({'package': name, 'requested': old,
                                                              'installed': alternative, 'parent': parent_name,
                                                              'kind': 'experimental-wheel-metadata'})
                                        break
                                if code == 0 or downstream_blocker:
                                    break
                            except (ValueError, OSError, __import__('zipfile').BadZipFile):
                                continue
                        if code == 0 or downstream_blocker:
                            break
                    if code and downstream_blocker:
                        raise RuntimeError('Deneysel bağımlılık çözümlemesi ' + name + '==' + old +
                                           ' aşamasını geçti; ancak sonraki zorunlu paket bulunamadı: ' +
                                           downstream_blocker + '. Bu paket yalnızca kaynak dağıtımı olarak bulunuyor olabilir; güvenli otomatik kurulum wheel dosyası gerektirir.')
                    if code:
                        emit('TEST_DEPENDENCY_RECOVERY=' + json.dumps({'status': 'blocked-transitive',
                                                                     'package': name, 'requested': old,
                                                                     'candidates': candidate_versions}))
                        raise RuntimeError('Dolaylı bağımlılık ' + name + '==' + old +
                                           ' için güvenli deneysel wheel çözümü oluşturulamadı')
                    continue
                for alternative in candidate_versions:
                    updated = _replace_direct_pin(effective_deps, name, old, alternative)
                    if updated is None:
                        continue
                    if root.exists():
                        shutil.rmtree(root)
                    root.mkdir()
                    if call([spec['base_python'], '-m', 'venv', '--copies', str(root)]) or not exe.is_file():
                        raise RuntimeError('Alternatif sanal ortam oluşturulamadı')
                    emit('TEST_DEPENDENCY_RECOVERY=' + json.dumps({'status': 'trying', 'package': name,
                                                                 'requested': old, 'candidate': alternative}))
                    code = install(updated, links=local_links)
                    recovery_history = list(history)
                    successor = _missing_pin(recovery_history) if code else None
                    if code == 0 or (successor and successor[0].casefold() != name.casefold()):
                        effective_deps = updated
                        substitutions.append({'package': name, 'requested': old, 'installed': alternative})
                        break
                if code and _missing_pin(recovery_history) == missing:
                    break
            if code:
                reason = _pip_failure_reason(history)
                raise RuntimeError('Test ortamı hazırlanamadı (kod ' + str(code) + ')' +
                                   (': ' + reason if reason else ''))
            if call([str(exe), '-m', 'pip', 'check']):
                raise RuntimeError('Kurulan bağımlılıkların uyumluluk kontrolü başarısız (pip check)')
        from path_safety import reject_reparse_path
        reject_reparse_path(marker, allow_missing=True)
        marker_data = _cache_marker(spec, exe, policy, substitutions)
        # Atomically publish only complete environments; interrupted writes
        # cannot appear as reusable readiness records.
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=root,
                                         prefix='.ready-', delete=False) as fp:
            temporary = Path(fp.name)
            json.dump(marker_data, fp, sort_keys=True)
            fp.flush()
            os.fsync(fp.fileno())
        try:
            os.replace(temporary, marker)
        finally:
            temporary.unlink(missing_ok=True)
        if wheelhouse.exists() and not wheelhouse.is_symlink():
            shutil.rmtree(wheelhouse, ignore_errors=True)
        emit('TEST_ENVIRONMENT=' + json.dumps({'status': 'ready', 'key': spec['key'],
                                              'policy': policy, 'substitutions': substitutions,
                                              'exact': not substitutions}))
        return str(exe)
    except Exception:
        if root.exists() and not root.is_symlink() and not root.is_junction():
            shutil.rmtree(root, ignore_errors=True)
        if wheelhouse.exists() and not wheelhouse.is_symlink():
            shutil.rmtree(wheelhouse, ignore_errors=True)
        emit('TEST_ENVIRONMENT=' + json.dumps({'status': 'failed', 'key': spec['key'], 'policy': policy}))
        raise
