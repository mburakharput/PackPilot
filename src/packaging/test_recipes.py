"""Read-only test selection and recipe fingerprints shared by audit/test/build."""
import hashlib
import json
import os
import sys
from pathlib import Path
from rust_electron_adapter import try_selected as is_rust_electron
from release_flow import kind_for
from path_safety import resolve_existing


class NoTestRecipe(ValueError):
    pass


def _desktop_pytest_files(source, python_files):
    """Isolate Qt GUI tests per file instead of sharing a long-lived Qt process.

    This is a framework-specific *execution strategy*, not a new script trust
    route: the only executed commands remain standard pytest against discovered
    files in the same verified source tree. An explicit project contract still
    takes precedence over this fallback.
    """
    if len(python_files) < 2:
        return []
    # Inspect bounded configuration, not imported project modules or arbitrary
    # test scripts. Python test sources alone do not authorize execution.
    signals = []
    for filename in ('requirements.txt', 'requirements-test.txt', 'pyproject.toml', 'pytest.ini'):
        candidate = source / filename
        if candidate.is_file() and not candidate.is_symlink() and candidate.stat().st_size <= 262144:
            signals.append(candidate.read_text(encoding='utf-8-sig', errors='replace').casefold())
    if not any(marker in '\n'.join(signals) for marker in
               ('pyside6', 'pyqt6', 'pyqt5', 'pytest-qt', 'qt_api')):
        return []
    return sorted({path.relative_to(source).as_posix() for path in python_files
                   if path.is_file() and not path.is_symlink()
                   and not any(part in {'__pycache__', '.venv'} for part in path.relative_to(source).parts)
                   and (path.name.startswith('test_') or path.name.endswith('_test.py'))})

_TEST_ENTRY_DIRS = ('', 'installer', 'scripts', 'tools', 'dev', 'ci',
                    'test', 'tests', 'testing', 'qa', 'build',
                    'installer/scripts', 'installer/tools', 'installer/tests',
                    'scripts/tests', 'tools/tests', 'dev/tests', '.github/scripts')
_TEST_ENTRY_NAMES = ('Test-Tam-Regresyon.py', 'test_full_regression.py',
                     'run_tests.py', 'run_regression.py', 'test_regression.py',
                     'full_regression.py', 'test_runner.py')


def _recognized_unittest_regression(source):
    """Find a verified unittest launcher in common project-owned locations.

    The search is deliberately bounded, excludes linked directories/files and
    never treats a shell/PowerShell script as executable just because of its
    filename. More than one valid entry is ambiguous and fails closed.
    """
    root = resolve_existing(source)
    matches = []
    for folder in _test_entry_dirs(root):
        parent = root / folder
        if not parent.is_dir() or parent.is_symlink() or parent.is_junction():
            continue
        if any(part.is_symlink() or part.is_junction()
               for part in list(parent.parents) if part != root.parent and part.is_relative_to(root)):
            continue
        for name in _TEST_ENTRY_NAMES:
            script = parent / name
            if (not script.is_file() or script.is_symlink() or script.is_junction()
                    or script.stat().st_size > 128 * 1024
                    or not resolve_existing(script).is_relative_to(root)):
                continue
            content = script.read_text(encoding='utf-8-sig', errors='replace')
            # A test-looking name is never sufficient for automatic execution.
            # Recognize actual unittest-discovery orchestration, not pytest.
            if (all(token in content for token in ('unittest', 'discover', 'subprocess'))
                    and ('test_files' in content or 'glob(' in content or 'glob ' in content)):
                matches.append(script)
    if len(matches) > 1:
        names = ', '.join(path.relative_to(root).as_posix() for path in matches)
        raise ValueError('Birden fazla doğrulanmış proje test çalıştırıcısı bulundu: ' + names)
    return matches[0] if matches else None



# r429: bounded project-owned test entry inventory. Never execute opaque shell
# scripts or silently replace an unverified full-regression command.
_SCRIPT_NAMES = ('test-tam-regresyon', 'tam-testi-baslat', 'run-tests',
                 'run_tests', 'run-regression', 'run_regression',
                 'full-regression', 'full_regression', 'test-all', 'test_all')
_SCRIPT_SUFFIXES = ('.bat', '.cmd', '.ps1', '.py')
_PYTHON_COMPONENT_DIRS = ('installer', 'desktop', 'extension', 'backend',
                          'server', 'api', 'tools', 'scripts', 'apps/backend',
                          'packages/backend', 'services/api')


def _python_component_dirs(root):
    """Bounded dynamic Python subproject detection, without following links."""
    root = resolve_existing(root)
    found = set(_PYTHON_COMPONENT_DIRS)
    for group in ('apps', 'packages', 'services', 'modules', 'plugins', 'components'):
        parent = root / group
        if not parent.is_dir() or parent.is_symlink() or parent.is_junction():
            continue
        for candidate in parent.iterdir():
            if (candidate.is_dir() and not candidate.is_symlink() and not candidate.is_junction()
                    and candidate.name not in {'node_modules', 'dist', 'build', 'vendor', '__pycache__', '.venv'}
                    and candidate.resolve().is_relative_to(root)):
                if any((candidate / d).is_dir() and not (candidate / d).is_symlink()
                       for d in ('tests', 'update_tests')):
                    found.add(candidate.relative_to(root).as_posix())
                    if len(found) > 96:
                        raise ValueError('Python bileşen keşif sınırı aşıldı')
    return tuple(sorted(found, key=lambda name: (-len(name), name)))


def _test_entry_dirs(root):
    found = set(_TEST_ENTRY_DIRS)
    for component in _python_component_dirs(root):
        found.add(component)
        found.add(component + '/scripts')
        found.add(component + '/tools')
        found.add(component + '/tests')
    if len(found) > 400:
        raise ValueError('Test betiği arama sınırı aşıldı')
    return sorted(found)


def _own_file(root, file):
    if not file.is_file() or file.is_symlink() or file.is_junction():
        return False
    if any(parent.is_symlink() or parent.is_junction()
           for parent in file.parents if parent.is_relative_to(root)):
        return False
    return resolve_existing(file).is_relative_to(root)


def _test_entry_inventory(source):
    root = resolve_existing(source)
    found = []
    for folder in _test_entry_dirs(root):
        parent = root / folder
        if not parent.is_dir() or parent.is_symlink() or parent.is_junction():
            continue
        for file in parent.iterdir():
            if file.stem.casefold() not in _SCRIPT_NAMES or file.suffix.casefold() not in _SCRIPT_SUFFIXES:
                continue
            if not _own_file(root, file) or file.stat().st_size > 128 * 1024:
                continue
            found.append(file)
    return sorted(set(found))


def _nested_python_tests(source):
    root = resolve_existing(source)
    suites, files = [], []
    for folder in _python_component_dirs(root):
        parent = root / folder
        if not parent.is_dir() or parent.is_symlink() or parent.is_junction():
            continue
        if any(path.is_symlink() or path.is_junction()
               for path in parent.parents if path.is_relative_to(root)):
            continue
        for testdir in ('tests', 'update_tests'):
            suite = parent / testdir
            if not suite.is_dir() or suite.is_symlink() or suite.is_junction():
                continue
            paths = [file for file in suite.rglob('*.py')
                     if (file.name.startswith('test_') or file.name.endswith('_test.py')) and _own_file(root, file) and not any(part in
                     {'__pycache__', '.venv', 'node_modules'} for part in file.relative_to(root).parts)]
            if paths:
                suites.append(suite.relative_to(root).as_posix())
                files.extend(paths)
        for name in ('requirements.txt', 'requirements-test.txt',
                     'requirements-dev.txt', 'pyproject.toml', 'pytest.ini',
                     'setup.cfg', 'conftest.py'):
            file = parent / name
            if _own_file(root, file):
                files.append(file)
    return suites, files


def _uncovered_nested_suites(source, runner, suites):
    """Do not pytest suites owned by a native regression orchestrator twice."""
    if runner is None:
        return list(suites)
    owned = []
    for component in _python_component_dirs(source):
        parent = source / component
        if runner.is_relative_to(parent):
            owned.append(component + '/')
    return [suite for suite in suites if not any(suite.startswith(prefix) for prefix in owned)]


def _enforce_opaque_regression_safety(source, runner, inventory):
    # Opaque launchers may own additional test gates. A known regression Python
    # orchestrator can safely take precedence; otherwise unknown shell launchers
    # must not be silently claimed as covered by fallback pytest.
    unknown = [file for file in inventory if file.suffix.casefold() in ('.ps1', '.bat', '.cmd')]
    if unknown and runner is None:
        names = ', '.join(x.relative_to(source).as_posix() for x in unknown)
        raise ValueError('Özel tam test başlatıcısı bulundu fakat kapsamı doğrulanamadı: ' + names +
                         '. Güvenli packpilot-tests.json test sözleşmesi tanımlayın.')

def _node_native_test_recipe(source, package, scripts):
    """Select the lockfile-owned Node package manager, without running shell commands.

    Project commands are read from package.json; conflicting lockfiles are an
    ambiguity, not permission to pick a random environment.
    """
    managers = {
        'npm': ('package-lock.json', 'npm-shrinkwrap.json'),
        'pnpm': ('pnpm-lock.yaml',),
        'yarn': ('yarn.lock',),
        'bun': ('bun.lock', 'bun.lockb'),
    }
    found = {manager: [source / name for name in names if (source / name).is_file()]
             for manager, names in managers.items()}
    found = {manager: files for manager, files in found.items() if files}
    if len(found) > 1:
        raise ValueError('Birden fazla Node kilit dosyası bulundu; paket yöneticisi belirsiz')
    declared = json.loads(package.read_text(encoding='utf-8-sig')).get('packageManager', '')
    if declared and not isinstance(declared, str):
        raise ValueError('packageManager alanı geçersiz')
    declared_manager = declared.partition('@')[0] if declared else ''
    if declared_manager and declared_manager not in managers:
        raise ValueError('Bilinmeyen Node paket yöneticisi: ' + declared_manager)
    manager = next(iter(found), declared_manager or 'npm')
    if declared_manager and declared_manager != manager:
        raise ValueError('packageManager ile kilit dosyası uyuşmuyor')
    if manager != 'npm' and not found:
        raise ValueError('Node test ortamı için paket yöneticisinin kilit dosyası gerekli')
    if manager == 'npm':
        command = 'npm.cmd' if os.name == 'nt' else 'npm'
        setup = [[command, 'ci']] if found else []
        run = [command, 'test']
    elif manager == 'pnpm':
        command = 'pnpm.cmd' if os.name == 'nt' else 'pnpm'
        setup = [[command, 'install', '--frozen-lockfile']]
        run = [command, 'test']
    elif manager == 'yarn':
        command = 'yarn.cmd' if os.name == 'nt' else 'yarn'
        # Yarn 1 uses --frozen-lockfile; Berry uses --immutable.
        setup = [[command, 'install', '--frozen-lockfile']]
        run = [command, 'test']
    else:
        command = 'bun.exe' if os.name == 'nt' else 'bun'
        setup = [[command, 'install', '--frozen-lockfile']]
        run = [command, 'run', 'test']
    return ('npm' if manager == 'npm' else 'node-' + manager + '-tests'), setup + [run], [package, *found.get(manager, [])]


def _node_quality_scripts(scripts):
    """Select declared, nonduplicate quality gates; never invent shell scripts."""
    selected = []
    test_script = scripts.get('test', '')
    if isinstance(test_script, str) and test_script.strip():
        selected.append(('test', 'test'))
    alias = next((key for key in ('typecheck', 'type-check', 'check-types', 'lint:types')
                  if isinstance(scripts.get(key), str) and scripts[key].strip()), None)
    if alias:
        # A test entry may already include its own tsc command or alias.
        if not (isinstance(test_script, str) and
                ('tsc --noemit' in test_script.casefold() or
                 ('run ' + alias).casefold() in test_script.casefold())):
            selected.append(('typecheck', alias))
    build_script = scripts.get('build', '')
    if isinstance(build_script, str) and 'vite build' in build_script.casefold():
        if not (isinstance(test_script, str) and
                ('vite build' in test_script.casefold() or 'run build' in test_script.casefold())):
            selected.append(('vite-build', 'build'))
    return selected


# A bounded discovery surface for project-owned independent Node applications.
# Do not recurse into dependencies, build output or arbitrary nested scripts.
_NODE_PROJECT_FOLDERS = ('', 'installer', 'extension', 'desktop', 'web', 'frontend',
                         'client', 'app', 'ui', 'scripts', 'tools',
                         'apps/desktop', 'apps/web', 'apps/client',
                         'packages/extension', 'packages/web', 'packages/ui')


def _workspace_patterns(root):
    """Read only bounded, literal one-level Node workspace patterns."""
    patterns = set()
    package = root / 'package.json'
    if package.is_file() and not package.is_symlink() and package.stat().st_size <= 1024 * 1024:
        data = json.loads(package.read_text(encoding='utf-8-sig'))
        workspaces = data.get('workspaces', []) if isinstance(data, dict) else []
        if isinstance(workspaces, dict):
            workspaces = workspaces.get('packages', [])
        if isinstance(workspaces, list):
            patterns.update(value for value in workspaces if isinstance(value, str))
    manifest = root / 'pnpm-workspace.yaml'
    if manifest.is_file() and not manifest.is_symlink() and manifest.stat().st_size < 65536:
        # Minimal YAML subset only. Complex YAML isn't interpreted as a script.
        for line in manifest.read_text(encoding='utf-8-sig').splitlines():
            match = __import__('re').match(r'''^\s*-\s*['"]?([a-zA-Z0-9_./*-]+)['"]?\s*(?:#.*)?$''', line)
            if match:
                patterns.add(match.group(1))
            elif line.lstrip().startswith('- '):
                raise ValueError('Desteklenmeyen pnpm workspace kalıbı; açık test sözleşmesi gerekli')
    safe = []
    for value in patterns:
        value = value.strip('/').replace('\\', '/')
        parts = value.split('/')
        if (1 <= len(parts) <= 3 and parts[-1] in ('*',) or
                1 <= len(parts) <= 3 and '*' not in value):
            if all(part not in ('', '.', '..', '**') and not part.startswith('.') and
                   (part == '*' or all(char.isalnum() or char in ('-', '_') for char in part)) for part in parts):
                safe.append(value)
    if len(safe) != len(patterns):
        raise ValueError('Desteklenmeyen Node workspace kalıbı; açık test sözleşmesi gerekli')
    return sorted(set(safe))


def _workspace_members(root):
    members = set()
    for pattern in _workspace_patterns(root):
        # No deep recursive globs: a one-level star means a single directory.
        for parent in root.glob(pattern):
            if (parent.is_dir() and not parent.is_symlink() and not parent.is_junction()
                    and parent.resolve().is_relative_to(root.resolve())
                    and not any(p.is_symlink() or p.is_junction() for p in parent.parents if p.is_relative_to(root))):
                members.add(parent)
                if len(members) > 64:
                    raise ValueError('Node workspace üye sayısı sınırı aşıldı')
    return members


def _discover_node_projects(source, *, technology=None):
    root = resolve_existing(source)
    projects = []
    frontend = None
    candidates = [root / folder for folder in _NODE_PROJECT_FOLDERS]
    candidates.extend(_workspace_members(root))
    # Tauri's frontend is owned by its Cargo configuration, not by a fixed
    # folder name. A nested product (desktop-next, apps/foo, etc.) must not
    # lose its declared JS tests merely because its folder is unfamiliar.
    from rust_windows_adapter import _tauri_manifest, tauri_frontend_root
    from technology_detection import detect_project
    if (technology if technology is not None else detect_project(root).get('primary')) == 'rust':
        cfg = _tauri_manifest(root)
        if cfg:
            # A crate selected on its own may have no frontend package.
            # Never inspect the parent outside the approved source tree.
            candidate = cfg.parent.parent if cfg.parent.name == 'src-tauri' else cfg.parent
            if candidate.is_relative_to(root):
                frontend = tauri_frontend_root(root, cfg)
                candidates.append(frontend)
    for parent in sorted(set(candidates)):
        if not parent.is_dir() or parent.is_symlink() or parent.is_junction():
            continue
        if any(part.is_symlink() or part.is_junction() for part in parent.parents
               if part.is_relative_to(root)):
            continue
        package = parent / 'package.json'
        if not package.is_file() or package.is_symlink() or package.is_junction():
            continue
        if package.stat().st_size > 1024 * 1024:
            raise ValueError('Node proje tanımı çok büyük: ' + parent.relative_to(root).as_posix())
        data = json.loads(package.read_text(encoding='utf-8-sig'))
        if not isinstance(data, dict) or not isinstance(data.get('scripts', {}), dict):
            raise ValueError('Node scripts alanı hatalı: ' + parent.relative_to(root).as_posix())
        scripts = data.get('scripts', {})
        if _node_quality_scripts(scripts):
            if parent == frontend:
                from path_safety import reject_reparse_path
                locks = [parent / name for name in ('package-lock.json', 'npm-shrinkwrap.json', 'pnpm-lock.yaml', 'yarn.lock', 'bun.lock', 'bun.lockb') if (parent / name).is_file()]
                if len(locks) != 1:
                    raise ValueError('Tauri frontend testleri için tek kilit dosyası gerekli.')
                reject_reparse_path(locks[0])
            projects.append((parent, package, scripts))
    return projects


def _node_project_stages(root, projects, *, composite=False):
    """Test every independent Node package in its own project directory.

    The package manager's native directory option is used instead of changing
    process cwd (the project test process API is source-root based). Each
    package must have its own reproducible lockfile; monorepo-only workspace
    locks require an explicit test contract rather than a guessed install.
    """
    commands, files = [], []
    members = _workspace_members(root)
    installed_workspace = False
    for parent, package, scripts in projects:
        relative = parent.relative_to(root).as_posix()
        has_own_lock = any((parent / file).is_file() for file in
                           ('package-lock.json', 'npm-shrinkwrap.json', 'pnpm-lock.yaml',
                            'yarn.lock', 'bun.lock', 'bun.lockb'))
        if parent != root and parent in members and not has_own_lock:
            # Workspace children inherit the ROOT's lock and install. Never
            # synthesize npm install inside a child without its own lock.
            root_package = root / 'package.json'
            if not root_package.is_file() or not (root / 'pnpm-workspace.yaml').is_file() and not _workspace_patterns(root):
                raise ValueError('Node workspace kök yapılandırması eksik')
            root_data = json.loads(root_package.read_text(encoding='utf-8-sig'))
            root_mode, root_cmd, tracked = _node_native_test_recipe(root, root_package,
                                                                   root_data.get('scripts', {}))
            manager = 'npm' if root_mode == 'npm' else root_mode.removeprefix('node-').removesuffix('-tests')
            if len(root_cmd) < 2:
                raise ValueError('Workspace için kök kilit dosyası gerekli')
            child_data = json.loads(package.read_text(encoding='utf-8-sig'))
            declared = str(child_data.get('packageManager', '')).split('@')[0]
            if declared and declared != manager:
                raise ValueError('Workspace üyesinin paket yöneticisi kökle uyuşmuyor')
            if not installed_workspace:
                commands.extend(root_cmd[:-1])
                installed_workspace = True
            if manager == 'npm':
                prefix = [root_cmd[-1][0], '--workspace', relative]
            elif manager == 'pnpm':
                prefix = [root_cmd[-1][0], '--filter', './' + relative]
            elif manager == 'yarn':
                name = child_data.get('name', '')
                if not isinstance(name, str) or not __import__('re').fullmatch(r'(@[a-zA-Z0-9_.-]+/)?[a-zA-Z0-9_.-]+', name):
                    raise ValueError('Yarn workspace üyesinin güvenli paket adı eksik')
                prefix = [root_cmd[-1][0], 'workspace', name]
            else:
                raise ValueError('Bu workspace paket yöneticisi için açık test sözleşmesi gerekli: ' + manager)
            setup = []
            files.extend(tracked)
            files.append(root / 'pnpm-workspace.yaml') if (root / 'pnpm-workspace.yaml').is_file() else None
            mode = root_mode
        else:
            mode, base_commands, tracked = _node_native_test_recipe(parent, package, scripts)
            tool = base_commands[-1][0]
            manager = mode.removeprefix('node-').removesuffix('-tests')
            if mode == 'npm':
                manager = 'npm'
            if parent == root:
                prefix = [tool]
                setup = base_commands[:-1] if not installed_workspace else []
                if setup:
                    installed_workspace = True
            elif manager == 'npm':
                prefix = [tool, '--prefix', relative]
                setup = [prefix + ['ci']] if len(base_commands) > 1 else []
            elif manager == 'pnpm':
                prefix = [tool, '--dir', relative]
                setup = [prefix + ['install', '--frozen-lockfile']]
            elif manager == 'yarn':
                prefix = [tool, '--cwd', relative]
                setup = [prefix + ['install', '--frozen-lockfile']]
            elif manager == 'bun':
                prefix = [tool, '--cwd', relative]
                setup = [prefix + ['install', '--frozen-lockfile']]
            else:
                raise ValueError('Desteklenmeyen Node paket yöneticisi: ' + manager)
            files.extend(tracked)
        files.append(package)  # Every workspace member must invalidate past test receipts.
        checks = _node_quality_scripts(scripts)
        commands.extend(setup)
        commands.extend(prefix + (['test'] if key == 'test' and not composite and manager == 'npm' and parent not in members else ['run', key])
                        for _, key in checks)
        files.extend(tracked)
        for name in ('tsconfig.json', 'vite.config.ts', 'vite.config.js',
                     'vitest.config.ts', 'vitest.config.js'):
            path = parent / name
            if path.is_file() and not path.is_symlink():
                files.append(path)
        for base in ('src', 'test', 'tests'):
            folder = parent / base
            if folder.is_dir() and not folder.is_symlink() and not folder.is_junction():
                for path in folder.rglob('*'):
                    if path.is_file() and not path.is_symlink() and path.suffix in ('.js', '.jsx', '.ts', '.tsx') and not any(
                            x in {'.git', 'node_modules', 'dist', 'build'} for x in path.relative_to(root).parts):
                        files.append(path)
    return commands, files


def _composite_python_node(source, suites, python_suite_files, node_projects=None):
    """Combine independently identified Python + Node checks, without double-running suites."""
    node_projects = node_projects if node_projects is not None else _discover_node_projects(source)
    if not suites or not node_projects:
        return None
    # The rest of this function builds the Python command from project-owned
    # unittest/pytest and all Node stages independently.
    node_commands, node_files = _node_project_stages(source, node_projects, composite=True)
    runner = _recognized_unittest_regression(source)
    isolated = _desktop_pytest_files(source, python_suite_files) if runner is None else []
    if runner is not None:
        python_commands = [[os.path.normcase(sys.executable), '-u', runner.relative_to(source).as_posix()]]
        nested_suites, _ = _nested_python_tests(source)
        nested_suites = _uncovered_nested_suites(source, runner, nested_suites)
        if nested_suites:
            python_commands.extend([os.path.normcase(sys.executable), '-m', 'pytest', '-v', '--maxfail=1', suite] for suite in nested_suites)
    elif isolated:
        python_commands = [[os.path.normcase(sys.executable), '-m', 'pytest', '-v', '--maxfail=1', path] for path in isolated]
    else:
        python_commands = [[os.path.normcase(sys.executable), '-m', 'pytest', '-v', suite] for suite in suites]
    commands = python_commands + node_commands
    files = list(node_files) + list(python_suite_files)
    if runner:
        files.append(runner)
    for name in ('requirements.txt', 'requirements-test.txt', 'requirements-dev.txt',
                 'pytest.ini', 'pyproject.toml', 'setup.cfg', 'conftest.py',
                 'tsconfig.json', 'vite.config.ts', 'vite.config.js', 'vitest.config.ts',
                 'vitest.config.js'):
        if (source / name).is_file():
            files.append(source / name)
    # Include JS/TS source and tests so a successful receipt cannot silently be
    # reused after edits to the tested code.
    for parent_name in ('src', 'tests', 'test', 'extension', 'desktop', 'web'):
        parent = source / parent_name
        if parent.is_dir() and not parent.is_symlink():
            for path in parent.rglob('*'):
                if (path.is_file() and not path.is_symlink()
                        and path.suffix in ('.js', '.jsx', '.ts', '.tsx')
                        and not any(seg in {'node_modules', 'dist', 'build', '.git'} for seg in path.relative_to(source).parts)):
                    files.append(path)
    return 'python-node-full-validation', commands, files


def describe(source, app, version):
    source = Path(source)
    from technology_detection import detect_project
    technology = detect_project(source)
    from project_test_contract import discover as discover_project_tests
    declared = discover_project_tests(source, app)
    if declared is not None:
        return declared
    node_projects = _discover_node_projects(source, technology=technology.get('primary', 'unknown'))
    suites = [name for name in ('tests', 'update_tests') if (source / name).is_dir()]
    nested_suites, nested_files = _nested_python_tests(source)
    suites.extend(nested_suites)
    files = []
    python_suite_files = [path for name in suites for path in (source / name).rglob('*.py')
                          if _own_file(source, path)]
    python_extra_files = [path for path in nested_files if path not in python_suite_files]
    inventory = _test_entry_inventory(source)
    # Uniform policy: explicitly declared tests have already been selected above.
    # Neither application name nor its internal source layout may bypass
    # ambiguous-launcher checks for undeclared projects.
    project_runner = _recognized_unittest_regression(source) if suites else None
    if project_runner:
        nested_suites = _uncovered_nested_suites(source, project_runner, nested_suites)
    # A simple project-owned Windows test launcher can explicitly enumerate
    # multiple independent quality gates. Translate only verified invocations
    # into argv; never start the shell or interpret its control flow.
    from static_test_launcher import discover as discover_static_launcher
    static_launcher = None if project_runner else discover_static_launcher(source, inventory)
    if static_launcher is not None:
        mode, commands, files = static_launcher
        files += python_suite_files + python_extra_files
        files += [source / name for name in ('requirements.txt', 'requirements-test.txt', 'requirements-dev.txt', 'pytest.ini', 'pyproject.toml', 'setup.cfg', 'conftest.py') if (source / name).is_file()]
    else:
        _enforce_opaque_regression_safety(source, project_runner, inventory)
    if static_launcher is not None:
        pass  # Verified launcher commands already selected above.
    elif suites and (node_projects or (source / 'package.json').is_file()) and python_suite_files:
        if not node_projects:
            raise ValueError('Karma projede package.json içinde doğrulama betiği bulunamadı')
        mixed = _composite_python_node(source, suites, python_suite_files, node_projects)
        mode, commands, files = mixed
        files += python_extra_files + inventory
    elif suites and (python_suite_files or 'python' in technology['root_technologies']):
        isolated = _desktop_pytest_files(source, python_suite_files) if project_runner is None else []
        if project_runner is not None:
            mode = 'project-unittest-regression'
            commands = [[os.path.normcase(sys.executable), '-u', project_runner.relative_to(source).as_posix()]]
            if nested_suites:
                commands.extend([os.path.normcase(sys.executable), '-m', 'pytest', '-v', '--maxfail=1', suite] for suite in nested_suites)
                mode = 'python-multi-project-validation'
            files.append(project_runner)
        else:
            mode = 'pytest-file-isolated' if isolated else ('python-multi-project-validation' if nested_suites else 'pytest')
            commands = ([[os.path.normcase(sys.executable), '-m', 'pytest', '-v', '--maxfail=1', filename]
                         for filename in isolated] if isolated else
                        [[os.path.normcase(sys.executable), '-m', 'pytest', '-v', suite] for suite in suites])
        files += python_suite_files + python_extra_files + inventory
        files += [source / name for name in ('requirements.txt', 'requirements-test.txt', 'requirements-dev.txt', 'pytest.ini', 'pyproject.toml', 'setup.cfg', 'conftest.py') if (source / name).is_file()]
    elif technology.get('primary') == 'rust' or (technology.get('primary') == 'electron' and is_rust_electron(source)):
        from rust_windows_adapter import test_inputs
        command, files = test_inputs(source)
        commands = [command]
        mode = 'cargo-tests'
        if node_projects:
            node_commands, node_files = _node_project_stages(source, node_projects)
            commands = [*node_commands, *commands]
            files += node_files
            mode = 'cargo-node-tests'
    elif node_projects:
        commands, files = _node_project_stages(source, node_projects)
        if len(node_projects) == 1:
            parent, package, scripts = node_projects[0]
            selected = _node_quality_scripts(scripts)
            native_mode = _node_native_test_recipe(parent, package, scripts)[0]
            mode = native_mode if len(selected) == 1 and selected[0][1] == 'test' else 'node-full-validation'
        else:
            mode = 'node-full-validation'
    elif 'dotnet' in technology['root_technologies'] and 'python' not in technology['root_technologies']:
        projects = sorted({
            path for pattern in ('*.csproj', '*.fsproj', '*.vbproj')
            for path in source.rglob(pattern)
            if not any(part in {'.git', 'bin', 'obj', 'node_modules'}
                       for part in path.relative_to(source).parts)
            and not path.is_symlink()
        })
        from source_candidates import is_dotnet_test_project
        test_projects = [path for path in projects if is_dotnet_test_project(source, path)]
        if not test_projects:
            raise NoTestRecipe('Tek bir doğrulanabilir .NET test projesi gerekli')
        if len(test_projects) != 1:
            raise ValueError('Tek bir doğrulanabilir .NET test projesi gerekli')
        mode = 'dotnet-tests'
        test_project = test_projects[0]
        commands = [['dotnet', 'test', str(test_project), '--configuration', 'Release',
                     '--verbosity', 'minimal']]
        scope = test_project.parent
        files = [test_project]
        files += [path for ext in ('*.cs', '*.fs', '*.vb') for path in scope.rglob(ext)
                  if not any(part in {'.git', 'bin', 'obj', 'node_modules'}
                             for part in path.relative_to(source).parts)]
        files += [path for path in source.rglob('*.sln')
                  if not path.is_symlink() and '.git' not in path.relative_to(source).parts]
        files += [source / name for name in
                  ('global.json', 'NuGet.Config', 'nuget.config', 'Directory.Build.props',
                   'Directory.Build.targets', 'Directory.Packages.props')
                  if (source / name).is_file()]
    elif 'java' in technology['root_technologies']:
        pom = source / 'pom.xml'
        gradle = next((source / name for name in ('build.gradle', 'build.gradle.kts')
                       if (source / name).is_file() and not (source / name).is_symlink()), None)
        if pom.is_file() and gradle is not None:
            raise ValueError('Maven ve Gradle tarifleri birlikte bulundu; test motoru belirsiz')
        if pom.is_file() and not pom.is_symlink():
            test_sources = sorted({
                path for ext in ('*.java', '*.kt')
                for path in ((source / 'src' / 'test').rglob(ext) if (source / 'src' / 'test').is_dir() else ())
                if not path.is_symlink()
            })
            if not test_sources:
                raise NoTestRecipe('Maven için src/test altında Java/Kotlin test kaynağı bulunamadı')
            mode = 'maven-tests'
            maven = 'mvn.cmd' if os.name == 'nt' else 'mvn'
            commands = [[maven, '-B', 'test']]
            files = [pom, *test_sources]
            files += [path for path in (source / 'mvnw', source / 'mvnw.cmd',
                                        source / '.mvn' / 'wrapper' / 'maven-wrapper.properties')
                      if path.is_file() and not path.is_symlink()]
        elif gradle is not None:
            test_sources = sorted({
                path for ext in ('*.java', '*.kt')
                for path in ((source / 'src' / 'test').rglob(ext) if (source / 'src' / 'test').is_dir() else ())
                if not path.is_symlink()
            })
            if not test_sources:
                raise NoTestRecipe('Gradle için src/test altında Java/Kotlin test kaynağı bulunamadı')
            wrapper = source / ('gradlew.bat' if os.name == 'nt' else 'gradlew')
            gradle_executable = str(wrapper) if wrapper.is_file() and not wrapper.is_symlink() else ('gradle.bat' if os.name == 'nt' else 'gradle')
            mode = 'gradle-tests'
            commands = [[gradle_executable, 'test']]
            files = [gradle, *test_sources]
            files += [path for path in (source / 'gradlew', source / 'gradlew.bat',
                                        source / 'gradle' / 'wrapper' / 'gradle-wrapper.properties')
                      if path.is_file() and not path.is_symlink()]
        else:
            raise NoTestRecipe('Java projesi için tek bir Maven veya Gradle test tarifi gerekli')
    elif 'go' in technology['root_technologies']:
        manifest = source / 'go.mod'
        if manifest.is_symlink() or not manifest.is_file():
            raise NoTestRecipe('Go için go.mod bulunamadı')
        go_tests = [path for path in source.rglob('*_test.go')
                    if not path.is_symlink() and not any(part in {'.git', 'vendor', 'build', 'dist'}
                    for part in path.relative_to(source).parts)]
        if not go_tests:
            raise NoTestRecipe('Go projesinde çalıştırılabilir *_test.go bulunamadı')
        mode = 'go-tests'
        commands = [['go', 'test', './...']]
        files = [manifest]
        files += [source / name for name in ('go.sum', 'go.work', 'go.work.sum')
                  if (source / name).is_file()]
        files += [path for path in source.rglob('*.go')
                  if not path.is_symlink() and not any(part in {'.git', 'vendor', 'build', 'dist'}
                  for part in path.relative_to(source).parts)]
    elif 'cpp' in technology['root_technologies']:
        preset_file = source / 'CMakePresets.json'
        if preset_file.is_symlink() or not preset_file.is_file():
            raise NoTestRecipe('CMake için açık bir CMakePresets.json test tarifi gerekli')
        try:
            presets = json.loads(preset_file.read_text(encoding='utf-8-sig'))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ValueError('CMakePresets.json okunamadı') from exc
        configure = presets.get('configurePresets', []) if isinstance(presets, dict) else []
        build_presets = presets.get('buildPresets', []) if isinstance(presets, dict) else []
        test_presets = presets.get('testPresets', []) if isinstance(presets, dict) else []
        if not all(isinstance(items, list) for items in (configure, build_presets, test_presets)):
            raise ValueError('CMake test preset listeleri geçersiz')
        choices = []
        for test_preset in test_presets:
            if not isinstance(test_preset, dict) or not isinstance(test_preset.get('name'), str):
                continue
            configure_name = test_preset.get('configurePreset')
            build_matches = [item for item in build_presets if isinstance(item, dict)
                             and item.get('configurePreset') == configure_name]
            configure_matches = [item for item in configure if isinstance(item, dict)
                                 and item.get('name') == configure_name]
            if len(build_matches) == 1 and len(configure_matches) == 1:
                choices.append((configure_name, build_matches[0]['name'], test_preset['name']))
        if len(choices) != 1:
            raise ValueError('Tek bir eşleşen CMake configure/build/test preset üçlüsü gerekli')
        configure_name, build_name, test_name = choices[0]
        mode = 'cmake-presets'
        commands = [
            ['cmake', '--preset', configure_name],
            ['cmake', '--build', '--preset', build_name],
            ['ctest', '--preset', test_name],
        ]
        files = [preset_file, source / 'CMakeLists.txt']
    elif 'flutter' in technology['root_technologies']:
        pubspec = source / 'pubspec.yaml'
        if pubspec.is_symlink() or not pubspec.is_file():
            raise NoTestRecipe('Flutter için pubspec.yaml bulunamadı')
        dart_tests = sorted(
            path for path in (source / 'test').rglob('*_test.dart')
            if not path.is_symlink()
        ) if (source / 'test').is_dir() else []
        if not dart_tests:
            raise NoTestRecipe('Flutter projesinde test/*_test.dart bulunamadı')
        mode = 'flutter-tests'
        commands = [['flutter', 'test']]
        files = [pubspec, *dart_tests]
    elif 'browser-extension' in technology['root_technologies'] and (source / 'manifest.json').is_file():
        mode = 'extension-checks'
        commands = []
        files = [source / 'manifest.json']
        if app != 'generic-project' and kind_for(app) == 'extension':
            commands.append([os.path.normcase(sys.executable), str(Path(__file__).with_name('paketleyici.py')), '--app', app,
                             '--source', str(source), '--expected-version', version])
        for script in sorted(source.rglob('*.js')):
            if not script.is_symlink() and not any(part in {'.git', 'node_modules', 'dist', 'build'} for part in script.relative_to(source).parts):
                files.append(script)
                commands.append(['node', '--check', str(script)])
        if not commands:
            raise NoTestRecipe('Eklenti projesinde doğrulanabilir JS dosyası bulunamadı')
    elif suites:
        mode = 'pytest'
        commands = [[sys.executable, '-m', 'pytest', '-v', *suites]]
        files = [source / name for name in ('pytest.ini', 'pyproject.toml', 'setup.cfg', 'conftest.py', 'tests/conftest.py') if (source / name).is_file()]
    elif app != 'generic-project' and kind_for(app) == 'extension':
        mode = 'extension-checks'
        commands = [[os.path.normcase(sys.executable), str(Path(__file__).with_name('paketleyici.py')), '--app', app,
                     '--source', str(source), '--expected-version', version]]
        files = [source / 'manifest.json']
        for script in sorted(source.rglob('*.js')):
            if '.git' not in script.relative_to(source).parts:
                files.append(script)
                commands.append(['node', '--check', str(script)])
    else:
        from packpilot_core.adapters.other_languages import OTHER_LANGUAGE_SPECS, plan_other_language
        primary_tech = technology.get('primary')
        if primary_tech in OTHER_LANGUAGE_SPECS:
            other = plan_other_language(source)
            test_steps = other.get('test_steps') or []
            evidence_name = other.get('evidence')
            if test_steps and evidence_name and (source / evidence_name).is_file():
                mode = f'{primary_tech}-tests'
                commands = [list(step) for step in test_steps]
                files = [source / evidence_name]
            else:
                raise NoTestRecipe(f'{primary_tech} için tanımlı yerel test tarifi bulunamadı')
        else:
            raise NoTestRecipe('Yerel test tarifi bulunamadı')
    fingerprints = {}
    resolved_source = resolve_existing(source)
    for path in sorted(set(files)):
        if path.is_symlink() or not path.is_file() or not resolve_existing(path).is_relative_to(resolved_source):
            raise ValueError('Test tarifi dosyası eksik veya kaynak dışında')
        fingerprints[path.relative_to(source).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return {'mode': mode, 'commands': commands, 'fingerprints': fingerprints}
