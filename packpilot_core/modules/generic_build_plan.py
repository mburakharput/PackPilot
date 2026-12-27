"""Technology-neutral candidate build planning; never executes or authorizes release."""
from path_safety import reject_reparse_path, has_reparse_or_link
import json
import os
import shutil
from pathlib import Path
from fnmatch import fnmatchcase


EXCLUDED_PARTS = {'.git', '.venv', 'venv', 'node_modules', 'bin', 'obj', 'dist', 'build', 'target'}


def _project_files(root, pattern):
    root = reject_reparse_path(Path(root).absolute())
    result = []
    for current, dirs, files in os.walk(root, followlinks=False):
        base = Path(current)
        dirs[:] = [name for name in dirs if name not in EXCLUDED_PARTS
                   and not has_reparse_or_link(base / name)]
        for name in files:
            if name not in EXCLUDED_PARTS and fnmatchcase(name.lower() if os.name == 'nt' else name, pattern.lower() if os.name == 'nt' else pattern):
                path = base / name
                if not has_reparse_or_link(path) and path.is_file():
                    result.append(path)
    return sorted(result)


def _json_object(path):
    try:
        data = json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def check_plan_tools(plan, *, locator=None):
    """Read-only check for executable tools required by a resolved candidate plan."""
    if locator is None:
        from tool_check import check_tools
        installed = check_tools()
        def locator(name):
            direct = shutil.which(name)
            if direct:
                return direct
            return next((item['path'] for item in installed.values()
                         if item.get('path') and Path(item['path']).stem.lower() == Path(name).stem.lower()), None)
    missing, found, seen = [], [], set()
    if plan.get('issues') or not plan.get('steps'):
        return {'ready': False, 'found': found, 'missing': missing,
                'blocked_by': 'Derleme tarifi çözümlenmedi'}
    for stage, step in enumerate(plan['steps'], 1):
        if not step:
            continue
        name = str(step[0])
        if name in seen:
            continue
        seen.add(name)
        path = Path(name)
        resolved = str(path) if path.is_file() and not path.is_symlink() else (
            locator(name) if path.name == name else None)
        row = {'tool': name, 'stage': stage}
        if resolved:
            row['path'] = str(resolved)
            found.append(row)
        else:
            missing.append(row)
    for name in plan.get('extra_tools', []):
        if name not in seen:
            path = locator(name)
            row = {'tool': name, 'stage': 1}
            (found if path else missing).append({**row, **({'path': str(path)} if path else {})})
    return {'ready': not missing, 'found': found, 'missing': missing,
            'blocked_by': 'Gerekli araçlar eksik' if missing else None}


def _node_build_plan(folder):
    """Return (engine, steps, issues) for a deterministic Node/web folder."""
    package = _json_object(folder / 'package.json')
    scripts = package.get('scripts', {}) if package else {}
    if not isinstance(scripts, dict) or not isinstance(scripts.get('build'), str) or not scripts['build'].strip():
        return None, [], ['package.json içinde build script’i bulunamadı']
    locks = [name for name in ('package-lock.json', 'pnpm-lock.yaml', 'yarn.lock', 'bun.lock', 'bun.lockb')
             if (folder / name).is_file() and not (folder / name).is_symlink()]
    if len(locks) > 1:
        return None, [], ['Birden fazla paket yöneticisi kilit dosyası bulundu; tek bir kilit dosyası seçilmeli']
    if len(locks) != 1:
        return None, [], ['Deterministik npm lockfile bulunamadı']
    lock = locks[0]
    if lock == 'pnpm-lock.yaml':
        return 'pnpm', [['pnpm.cmd', 'install', '--frozen-lockfile'], ['pnpm.cmd', 'run', 'build']], []
    if lock == 'yarn.lock':
        return 'Yarn', [['yarn.cmd', 'install', '--frozen-lockfile'], ['yarn.cmd', 'run', 'build']], []
    if lock in ('bun.lock', 'bun.lockb'):
        return 'Bun', [['bun', 'install', '--frozen-lockfile'], ['bun', 'run', 'build']], []
    return 'npm', [['npm.cmd', 'ci'], ['npm.cmd', 'run', 'build']], []


def _plan_host_only(root, output, host_tech, *, selected_recipe=None, portable_only=False):
    """Plan a single host technology without special per-combination adapters."""
    from packpilot_core.adapters.other_languages import OTHER_LANGUAGE_SPECS, plan_other_language
    if host_tech in OTHER_LANGUAGE_SPECS:
        other = plan_other_language(root)
        return (other.get('display_name'), other.get('steps', []),
                other.get('output_kind'), other.get('issues', []),
                [other['evidence']] if other.get('evidence') else [],
                other.get('selection_required', False))
    if host_tech == 'python':
        specs = _project_files(root, '*.spec')
        candidates = [p.relative_to(root).as_posix() for p in specs]
        selected = selected_recipe if isinstance(selected_recipe, str) else None
        if selected is not None and selected not in candidates:
            return None, [], None, ['Seçilen PyInstaller tarifi kaynakta bulunmuyor'], candidates, False
        if len(specs) > 1 and selected is None:
            return None, [], None, ['Birden fazla PyInstaller tarifi bulundu; seçim gerekli'], candidates, True
        if specs:
            spec = root / (selected or candidates[0])
            return ('PyInstaller',
                    [['python', '-m', 'PyInstaller', '--noconfirm', '--clean',
                      '--distpath', str(output / 'dist'), '--workpath', str(output / 'work'), str(spec)]],
                    'python-executable-candidate', [], candidates, False)
        return None, [], None, ['PyInstaller .spec tarifi bulunamadı; genel paketleme tahmin edilmedi'], [], False
    if host_tech == 'dotnet':
        from source_candidates import dotnet_desktop_target_issue, is_dotnet_test_project
        projects = sorted({
            path for pattern in ('*.csproj', '*.fsproj', '*.vbproj')
            for path in _project_files(root, pattern)
            if not is_dotnet_test_project(root, path)
        })
        candidates = [p.relative_to(root).as_posix() for p in projects]
        selected = selected_recipe if isinstance(selected_recipe, str) else None
        if selected is not None and selected not in candidates:
            return None, [], None, ['Seçilen .NET projesi kaynakta bulunmuyor'], candidates, False
        if len(projects) > 1 and selected is None:
            return None, [], None, ['Birden fazla .NET projesi bulundu; seçim gerekli'], candidates, True
        if projects:
            project = root / (selected or candidates[0])
            issue = dotnet_desktop_target_issue(project)
            if issue:
                return None, [], None, [issue], candidates, False
            return ('dotnet',
                    [['dotnet', 'publish', str(project), '--configuration', 'Release',
                      '--output', str(output / 'publish')]],
                    'dotnet-publish-directory-candidate', [], candidates, False)
        return None, [], None, ['.NET uygulama projesi bulunamadı'], [], False
    if host_tech == 'go':
        gomod = root / 'go.mod'
        if not gomod.is_file() or gomod.is_symlink():
            return None, [], None, ['go.mod bulunamadı'], [], False
        return ('Go',
                [['go', 'build', '-trimpath', '-o', str(output / 'go-build' / (root.name + '.exe')), '.']],
                'go-build-directory-candidate', [], [], False)
    if host_tech == 'java':
        pom = root / 'pom.xml'
        gradle = [root / n for n in ('build.gradle', 'build.gradle.kts') if (root / n).is_file() and not (root / n).is_symlink()]
        if pom.is_file() and not pom.is_symlink() and not gradle:
            return 'Maven', [['mvn.cmd', '-B', 'package']], 'java-package-candidate', [], [], False
        if len(gradle) == 1 and not pom.exists():
            return 'Gradle', [['gradle.bat', 'build']], 'java-package-candidate', [], [], False
        return None, [], None, ['Tek bir Maven veya Gradle build recipe bulunamadı'], [], False
    if host_tech == 'cpp':
        if (root / 'CMakeLists.txt').is_file() and not (root / 'CMakeLists.txt').is_symlink():
            return ('CMake',
                    [['cmake', '-S', str(root), '-B', str(output / 'cmake-build')],
                     ['cmake', '--build', str(output / 'cmake-build'), '--config', 'Release']],
                    'cpp-build-directory-candidate', [], [], False)
        if (root / 'meson.build').is_file() and not (root / 'meson.build').is_symlink():
            return ('Meson',
                    [['meson', 'setup', str(output / 'meson-build'), str(root), '--buildtype=release'],
                     ['meson', 'compile', '-C', str(output / 'meson-build')]],
                    'cpp-build-directory-candidate', [], [], False)
        return None, [], None, ['CMakeLists.txt veya meson.build bulunamadı'], [], False
    if host_tech == 'rust':
        from rust_windows_adapter import plan as plan_rust
        rp = plan_rust(root, output, selected_recipe, portable_only=portable_only)
        return (rp.get('engine'), rp.get('steps', []), rp.get('output_kind'),
                rp.get('issues', []), rp.get('recipe_candidates', []), rp.get('selection_required', False))
    return None, [], None, ['Bu ana teknoloji için genel bileşik plan desteklenmiyor'], [], False


_COMPOSITE_HOST_TECHNOLOGIES = frozenset({
    'python', 'dotnet', 'go', 'java', 'cpp', 'rust',
    'php', 'ruby', 'zig', 'elixir', 'delphi', 'lazarus', 'haskell', 'lua', 'nim',
})

_FRONTEND_SUBDIRS = (
    'frontend', 'web', 'client', 'ui',
    'apps/web', 'apps/frontend', 'apps/client',
    'packages/web', 'packages/frontend', 'packages/ui',
)
_BACKEND_SUBDIRS = (
    'backend', 'server', 'api', 'desktop', 'app', 'service', 'core', 'native',
    'apps/api', 'apps/backend', 'apps/server', 'apps/desktop',
    'packages/backend', 'packages/api',
)


def _node_build_plan_for_subdir(root, folder):
    """Build deterministic Node/web steps targeting a subdirectory without shell cd."""
    engine, steps, issues = _node_build_plan(folder)
    if issues or not steps:
        return engine, [], issues
    rel = folder.relative_to(root).as_posix()
    scoped = []
    for cmd in steps:
        tool = cmd[0]
        if engine == 'npm':
            scoped.append([tool, '--prefix', rel, *cmd[1:]])
        elif engine == 'pnpm':
            scoped.append([tool, '--dir', rel, *cmd[1:]])
        else:
            scoped.append([tool, '--cwd', rel, *cmd[1:]])
    return engine, scoped, []


def _plan_split_composite(root, output, *, selected_recipe=None, portable_only=False):
    """Discover and plan a split-folder frontend + backend composite project."""
    from technology_detection import detect_project
    frontends = []
    for rel in _FRONTEND_SUBDIRS:
        sub = root / rel
        if sub.is_dir() and not has_reparse_or_link(sub) and (sub / 'package.json').is_file():
            frontends.append(sub)
    backends = []
    for rel in _BACKEND_SUBDIRS:
        sub = root / rel
        if sub.is_dir() and not has_reparse_or_link(sub):
            sub_det = detect_project(sub)
            prim = sub_det.get('primary')
            if prim in _COMPOSITE_HOST_TECHNOLOGIES:
                backends.append((sub, prim))
    if not frontends or not backends:
        return None
    if len(frontends) > 1 or len(backends) > 1:
        return {
            'technology': 'multiple',
            'engine': None,
            'steps': [],
            'output_kind': None,
            'composite': True,
            'candidate_only': True,
            'release_eligible': False,
            'issues': ['Birden fazla alt ön yüz veya arka uç klasörü bulundu; tekil seçim gerekli'],
            'recipe_candidates': [],
            'selection_required': True,
        }
    fe_dir = frontends[0]
    be_dir, host_tech = backends[0]
    if fe_dir == be_dir:
        return None
    web_engine, web_steps, web_issues = _node_build_plan_for_subdir(root, fe_dir)
    host_engine, host_steps, host_kind, host_issues, candidates, sel_req = _plan_host_only(
        be_dir, output, host_tech, selected_recipe=selected_recipe, portable_only=portable_only,
    )
    combined_issues = [*web_issues, *host_issues]
    if combined_issues or not web_steps or not host_steps:
        return {
            'technology': host_tech,
            'engine': None,
            'steps': [],
            'output_kind': None,
            'composite': True,
            'frontend_dir': fe_dir.relative_to(root).as_posix(),
            'backend_dir': be_dir.relative_to(root).as_posix(),
            'candidate_only': True,
            'release_eligible': False,
            'issues': combined_issues or ['Ayrık klasörlü karma proje için güvenli derleme planı oluşturulamadı'],
            'recipe_candidates': candidates,
            'selection_required': sel_req,
            'selected_recipe': None,
        }
    return {
        'technology': host_tech,
        'engine': f'{host_engine} + {web_engine}',
        'steps': [*web_steps, *host_steps],
        'output_kind': host_kind,
        'composite': True,
        'components': [web_engine, host_engine],
        'frontend_dir': fe_dir.relative_to(root).as_posix(),
        'backend_dir': be_dir.relative_to(root).as_posix(),
        'candidate_only': True,
        'release_eligible': False,
        'issues': [],
        'recipe_candidates': candidates,
        'selection_required': sel_req,
        'selected_recipe': selected_recipe if candidates else None,
    }


def plan_candidate(source, output, *, selected_recipe=None, portable_only=False):
    """Produce explicit argv steps for an untrusted source tree without running it."""
    from technology_detection import detect_project

    from project_roots import resolve_project_root
    root = resolve_project_root(reject_reparse_path(Path(source).expanduser().absolute()))
    output = Path(output).expanduser().absolute()
    detected = detect_project(root)
    root_technologies = set(detected['root_technologies'])
    if detected['primary'] not in ('unknown', 'multiple'):
        root_technologies.add(detected['primary'])
    if not detected['root_technologies'] or detected['primary'] in ('unknown', 'multiple'):
        split_plan = _plan_split_composite(
            root, output, selected_recipe=selected_recipe, portable_only=portable_only,
        )
        if split_plan is not None:
            return split_plan
    if detected['primary'] == 'multiple':
        non_web = root_technologies - {'node', 'web'}
        has_web = bool(root_technologies & {'node', 'web'})
        if has_web and len(non_web) == 1 and next(iter(non_web)) in _COMPOSITE_HOST_TECHNOLOGIES:
            host_tech = next(iter(non_web))
            web_engine, web_steps, web_issues = _node_build_plan(root)
            host_engine, host_steps, host_kind, host_issues, candidates, sel_req = _plan_host_only(
                root, output, host_tech, selected_recipe=selected_recipe, portable_only=portable_only,
            )
            combined_issues = [*web_issues, *host_issues]
            if not combined_issues and web_steps and host_steps:
                return {
                    'technology': host_tech,
                    'engine': f'{host_engine} + {web_engine}',
                    'steps': [*web_steps, *host_steps],
                    'output_kind': host_kind,
                    'composite': True,
                    'components': [web_engine, host_engine],
                    'candidate_only': True,
                    'release_eligible': False,
                    'issues': [],
                    'recipe_candidates': candidates,
                    'selection_required': sel_req,
                    'selected_recipe': selected_recipe if candidates else None,
                }
            return {
                'technology': host_tech,
                'engine': None,
                'steps': [],
                'output_kind': None,
                'composite': True,
                'candidate_only': True,
                'release_eligible': False,
                'issues': combined_issues or ['Karma proje için güvenli derleme planı oluşturulamadı'],
                'recipe_candidates': candidates,
                'selection_required': sel_req,
                'selected_recipe': None,
            }
    if detected['primary'] in ('unknown', 'multiple'):
        return {'technology': detected['primary'], 'engine': None, 'steps': [],
                'output_kind': None, 'candidate_only': True, 'release_eligible': False,
                'issues': ['Ana proje teknolojisi tekil biçimde belirlenemedi'],
                'recipe_candidates': [], 'selection_required': True}

    issues = []
    steps = []
    engine = None
    output_kind = None
    recipe_candidates = []
    selection_required = False

    if detected['primary'] == 'rust':
        from rust_windows_adapter import plan
        return plan(root, output, selected_recipe, portable_only=portable_only)

    from packpilot_core.adapters.other_languages import OTHER_LANGUAGE_SPECS, plan_other_language
    if detected['primary'] in OTHER_LANGUAGE_SPECS:
        other = plan_other_language(root)
        return {
            'technology': detected['primary'],
            'engine': other.get('display_name'),
            'steps': other.get('steps', []),
            'test_steps': other.get('test_steps', []),
            'output_kind': other.get('output_kind'),
            'inno_setup_eligible': other.get('inno_setup_eligible', False),
            'candidate_only': True,
            'release_eligible': False,
            'issues': other.get('issues', []),
            'recipe_candidates': [other['evidence']] if other.get('evidence') else [],
            'selection_required': other.get('selection_required', False),
            'selected_recipe': other.get('evidence'),
        }

    if detected['primary'] in {'unity', 'godot', 'unreal', 'gamemaker'}:
        from packpilot_core.adapters.platform_and_game import PLATFORM_ADAPTER_SPECS
        spec = PLATFORM_ADAPTER_SPECS[detected['primary']]
        export_steps = {
            'godot': [['godot', '--headless', '--export-release', 'Windows Desktop', str(output / 'game-export' / (root.name + '.exe'))]],
            'unity': [['Unity', '-batchmode', '-nographics', '-quit', '-projectPath', str(root), '-buildWindows64Player', str(output / 'game-export' / (root.name + '.exe'))]],
            'unreal': [['RunUAT', 'BuildCookRun', f'-project={root}', '-platform=Win64', '-clientconfig=Shipping', '-cook', '-stage', '-pak', f'-stagingdirectory={output / "game-export"}']],
            'gamemaker': [['Igor', '--', 'windows', 'Run']],
        }[detected['primary']]
        return {
            'technology': detected['primary'],
            'engine': spec.display_name,
            'steps': export_steps,
            'output_kind': 'game-export',
            'inno_setup_eligible': False,
            'candidate_only': True,
            'release_eligible': False,
            'issues': [],
            'recipe_candidates': [],
            'selection_required': False,
            'selected_recipe': None,
            'license_or_sdk_note': spec.license_or_sdk_note,
        }

    if 'electron' in root_technologies:
        from electron_project import inspect_project as inspect_electron_project
        desktop = inspect_electron_project(root)
        if desktop and desktop['nextjs'] and desktop['app_dir'] != '.':
            from next_electron_adapter import plan
            return plan(root,output,desktop)
        package = _json_object(root / 'package.json')
        if package is None:
            issues.append('Kök Electron package.json okunamadı')
        else:
            dev = package.get('devDependencies', {})
            dependencies = package.get('dependencies', {})
            builder = any(isinstance(group, dict) and 'electron-builder' in group
                          for group in (dev, dependencies))
            forge = any(isinstance(group, dict) and any(
                str(name).startswith('@electron-forge/') for name in group)
                        for group in (dev, dependencies))
            scripts = package.get('scripts', {})
            if not isinstance(scripts, dict) or not any(
                    isinstance(scripts.get(name), str) and scripts[name].strip()
                    for name in ('build', 'dist', 'make')):
                issues.append('Electron package.json içinde build/dist/make betiği yok')
            locks = [name for name in ('package-lock.json', 'pnpm-lock.yaml', 'yarn.lock', 'bun.lock', 'bun.lockb')
                     if (root / name).is_file() and not (root / name).is_symlink()]
            manager = package.get('packageManager', 'npm')
            mgr_name = manager.split('@', 1)[0] if isinstance(manager, str) else ''
            if len(locks) != 1:
                issues.append('Electron Windows paketlemesi için tek bir lockfile gerekli.')
            elif not portable_only and (locks[0] != 'package-lock.json' or mgr_name != 'npm'):
                issues.append('Electron Windows paketlemesi npm ve package-lock.json gerektirir.')
            elif portable_only and locks[0] not in ('package-lock.json', 'pnpm-lock.yaml', 'yarn.lock', 'bun.lock', 'bun.lockb'):
                issues.append('Electron taşınabilir paketlemesi için geçerli lockfile gerekli.')
            if builder == forge:
                issues.append('Electron Builder veya Forge tariflerinden yalnız biri seçilebilir.')
            if desktop and desktop['app_dir'] != '.':
                issues.append('İç içe Electron uygulaması için doğrulanmış bir Windows tarifi gerekli.')
            if not issues:
                engine = 'electron-builder' if builder else 'electron-forge'
                if portable_only:
                    package_step = (['electron-builder', '--win', '--dir', '--publish', 'never'] if builder
                                    else ['electron-forge', 'package', '--platform', 'win32'])
                    output_kind = 'electron-app-image-candidate'
                    lock = locks[0]
                    if lock == 'pnpm-lock.yaml':
                        steps = [['pnpm.cmd', 'install', '--frozen-lockfile'], ['pnpm.cmd', 'exec', *package_step]]
                    elif lock == 'yarn.lock':
                        steps = [['yarn.cmd', 'install', '--frozen-lockfile'], ['yarn.cmd', *package_step]]
                    elif lock in ('bun.lock', 'bun.lockb'):
                        steps = [['bun', 'install', '--frozen-lockfile'], ['bunx', *package_step]]
                    else:
                        steps = [['npm.cmd', 'ci'], ['npx.cmd', '--no-install', *package_step]]
                else:
                    package_step = (['electron-builder', '--win', '--publish', 'never'] if builder
                                    else ['electron-forge', 'make', '--platform', 'win32'])
                    output_kind = 'electron-installer-candidate'
                    steps = [['npm.cmd', 'ci'], ['npx.cmd', '--no-install', *package_step]]

    elif 'node' in root_technologies:
        node_engine, node_steps, node_issues = _node_build_plan(root)
        if node_issues:
            issues.extend(node_issues)
        else:
            engine = node_engine
            steps = node_steps
            output_kind = 'web-build-candidate'

    elif 'python' in root_technologies:
        specs = _project_files(root, '*.spec')
        recipe_candidates = [path.relative_to(root).as_posix() for path in specs]
        selected = selected_recipe if isinstance(selected_recipe, str) else None
        if selected is not None and selected not in recipe_candidates:
            issues.append('Seçilen PyInstaller tarifi kaynakta bulunmuyor')
        elif len(specs) > 1 and selected is None:
            selection_required = True
            issues.append('Birden fazla PyInstaller tarifi bulundu; seçim gerekli')
        elif specs:
            spec = root / (selected or recipe_candidates[0])
            engine = 'PyInstaller'
            steps = [['python', '-m', 'PyInstaller', '--noconfirm', '--clean',
                      '--distpath', str(output / 'dist'), '--workpath', str(output / 'work'),
                      str(spec)]]
            output_kind = 'python-executable-candidate'
        else:
            pyproject = root / 'pyproject.toml'
            setup_py = root / 'setup.py'
            pyproject_text = ''
            setup_text = ''
            if pyproject.is_file() and not pyproject.is_symlink():
                try:
                    pyproject_text = pyproject.read_text(encoding='utf-8-sig', errors='ignore')
                except OSError:
                    pass
            if setup_py.is_file() and not setup_py.is_symlink():
                try:
                    setup_text = setup_py.read_text(encoding='utf-8-sig', errors='ignore')
                except OSError:
                    pass
            if '[tool.briefcase]' in pyproject_text:
                engine = 'Briefcase'
                steps = [['briefcase', 'build', 'windows']]
                output_kind = 'python-briefcase-candidate'
            elif 'cx_freeze' in setup_text.casefold() or 'cx_freeze' in pyproject_text.casefold():
                engine = 'cx_Freeze'
                steps = [['python', 'setup.py', 'build_exe']]
                output_kind = 'python-cxfreeze-candidate'
            else:
                issues.append('PyInstaller .spec tarifi bulunamadı; genel paketleme tahmin edilmedi')

    elif 'dotnet' in root_technologies:
        from source_candidates import dotnet_desktop_target_issue, is_dotnet_test_project
        projects = sorted({
            path for pattern in ('*.csproj', '*.fsproj', '*.vbproj')
            for path in _project_files(root, pattern)
            if not is_dotnet_test_project(root, path)
        })
        recipe_candidates = [path.relative_to(root).as_posix() for path in projects]
        selected = selected_recipe if isinstance(selected_recipe, str) else None
        if selected is not None and selected not in recipe_candidates:
            issues.append('Seçilen .NET projesi kaynakta bulunmuyor')
        elif len(projects) > 1 and selected is None:
            selection_required = True
            issues.append('Birden fazla .NET projesi bulundu; seçim gerekli')
        elif projects:
            project = root / (selected or recipe_candidates[0])
            issue = dotnet_desktop_target_issue(project)
            if issue:
                issues.append(issue)
            else:
                engine = 'dotnet'
                steps = [['dotnet', 'publish', str(project), '--configuration', 'Release',
                          '--output', str(output / 'publish')]]
                output_kind = 'dotnet-publish-directory-candidate'
        else:
            issues.append('.NET uygulama projesi bulunamadı')

    elif 'java' in root_technologies:
        from java_windows_adapter import source_plan
        direct = None
        try:
            direct = source_plan(root, output)
        except (OSError, ValueError) as exc:
            issues.append(str(exc))
        pom = root / 'pom.xml'
        gradle = [root / name for name in ('build.gradle', 'build.gradle.kts')
                  if (root / name).is_file() and not (root / name).is_symlink()]
        if direct is not None and (pom.exists() or gradle):
            issues.append('JDK ve Maven/Gradle tarifleri birlikte tanımlanamaz; tek yöntem seçin.')
        elif direct is not None:
            engine = 'JDK'
            steps = direct
            output_kind = 'java-package-candidate'
        elif pom.is_file() and not pom.is_symlink() and not gradle:
            engine = 'Maven'
            steps = [['mvn.cmd', '-B', 'package']]
            output_kind = 'java-package-candidate'
        elif len(gradle) == 1 and not pom.exists():
            # Use the SDK version selected and verified by PackPilot. Do not run
            # project-owned Gradle wrapper scripts or let them download a runtime.
            engine = 'Gradle'
            steps = [['gradle.bat', 'build']]
            output_kind = 'java-package-candidate'
        else:
            issues.append('Tek bir Maven veya Gradle build recipe bulunamadı')

    elif 'cpp' in root_technologies:
        cmake = root / 'CMakeLists.txt'
        meson = root / 'meson.build'
        slns = sorted(p for p in root.glob('*.sln') if p.is_file() and not p.is_symlink())
        vcxprojs = sorted(p for p in root.glob('*.vcxproj') if p.is_file() and not p.is_symlink())
        if cmake.is_file() and not cmake.is_symlink():
            engine = 'CMake'
            steps = [['cmake', '-S', str(root), '-B', str(output / 'cmake-build')],
                     ['cmake', '--build', str(output / 'cmake-build'), '--config', 'Release']]
            output_kind = 'cpp-build-directory-candidate'
        elif meson.is_file() and not meson.is_symlink():
            engine = 'Meson'
            steps = [['meson', 'setup', str(output / 'meson-build'), str(root), '--buildtype=release'],
                     ['meson', 'compile', '-C', str(output / 'meson-build')]]
            output_kind = 'cpp-build-directory-candidate'
        elif len(slns) == 1 or (not slns and len(vcxprojs) == 1):
            target_proj = slns[0] if len(slns) == 1 else vcxprojs[0]
            engine = 'MSBuild'
            steps = [[
                'msbuild', str(target_proj),
                '/p:Configuration=Release', '/p:Platform=x64',
                f'/p:OutDir={output / "msbuild-release"}\\',
            ]]
            output_kind = 'cpp-build-directory-candidate'
        elif (root / 'build.ninja').is_file() and not (root / 'build.ninja').is_symlink():
            engine = 'Ninja'
            steps = [['ninja', '-C', str(root)]]
            output_kind = 'cpp-build-directory-candidate'
        else:
            pro_files = sorted(p for p in root.glob('*.pro') if p.is_file() and not p.is_symlink())
            if len(pro_files) == 1:
                engine = 'qmake'
                steps = [['qmake', str(pro_files[0]), '-o', str(output / 'qmake-build' / 'Makefile')]]
                output_kind = 'cpp-build-directory-candidate'
            else:
                issues.append('CMakeLists.txt, meson.build, build.ninja veya tekil .sln/.vcxproj/.pro bulunamadı')

    elif 'go' in root_technologies:
        gomod = root / 'go.mod'
        wails = root / 'wails.json'
        fyne_toml = root / 'FyneApp.toml'
        if gomod.is_file() and not gomod.is_symlink():
            gomod_text = ''
            try:
                gomod_text = gomod.read_text(encoding='utf-8-sig')
            except OSError:
                pass
            if wails.is_file() and not wails.is_symlink() and portable_only:
                engine = 'Wails'
                steps = [['wails', 'build', '-clean', '-nopackage']]
                output_kind = 'go-build-directory-candidate'
            elif (fyne_toml.is_file() or 'fyne.io/fyne' in gomod_text) and portable_only:
                engine = 'Fyne'
                steps = [['go', 'build', '-trimpath', '-ldflags=-H=windowsgui',
                          '-o', str(output / 'go-build' / (root.name + '.exe')), '.']]
                output_kind = 'go-build-directory-candidate'
            else:
                module_name = root.name
                for line in gomod_text.splitlines():
                    stripped = line.strip()
                    if stripped.startswith('module '):
                        mod = stripped.split(None, 1)[1].strip().strip('"')
                        candidate_name = mod.rstrip('/').rsplit('/', 1)[-1]
                        if candidate_name and all(c.isalnum() or c in '._-' for c in candidate_name):
                            module_name = candidate_name
                        break
                engine = 'Go'
                steps = [['go', 'build', '-trimpath', '-o', str(output / 'go-build' / (module_name + '.exe')), '.']]
                output_kind = 'go-build-directory-candidate'
        else:
            issues.append('go.mod bulunamadı')

    elif 'flutter' in root_technologies:
        pubspec = root / 'pubspec.yaml'
        if pubspec.is_file() and not pubspec.is_symlink() and (root / 'windows').is_dir():
            engine = 'Flutter'
            steps = [['flutter', 'pub', 'get'], ['flutter', 'build', 'windows', '--release']]
            output_kind = 'flutter-windows-directory-candidate'
        else:
            issues.append('Flutter Windows masaüstü projesi (pubspec.yaml + windows/) bulunamadı')

    if not steps and not issues:
        issues.append('Bu teknoloji için güvenli candidate build komutu bulunamadı')
    result = {
        'technology': detected['primary'],
        'engine': engine,
        'steps': steps,
        'output_kind': output_kind,
        'candidate_only': True,
        'release_eligible': False,
        'issues': issues,
        'recipe_candidates': recipe_candidates,
        'selection_required': selection_required,
        'selected_recipe': selected_recipe if not issues and recipe_candidates else None,
    }

    from rust_electron_adapter import try_selected, configure
    if detected['primary'] == 'electron' and try_selected(root) and not issues:
        try:
            configured = configure(root, output, result)
            configured.setdefault('composite', True)
            configured.setdefault('components', ['Cargo', 'electron-builder'])
            return configured
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            result.update(steps=[], output_kind=None, issues=[str(exc)])
    return result
