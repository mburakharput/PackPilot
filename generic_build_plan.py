"""Technology-neutral candidate build planning; never executes or authorizes release."""
from path_safety import resolve_existing
import json
import shutil
from pathlib import Path


EXCLUDED_PARTS = {'.git', '.venv', 'venv', 'node_modules', 'bin', 'obj', 'dist', 'build', 'target'}


def _project_files(root, pattern):
    return sorted(path for path in root.rglob(pattern)
                  if not any(part in EXCLUDED_PARTS for part in path.relative_to(root).parts)
                  and not path.is_symlink())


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
    return {'ready': not missing, 'found': found, 'missing': missing,
            'blocked_by': 'Gerekli araçlar eksik' if missing else None}


def plan_candidate(source, output, *, selected_recipe=None):
    """Produce explicit argv steps for an untrusted source tree without running it."""
    from technology_detection import detect_project

    from project_roots import resolve_project_root
    root = resolve_project_root(resolve_existing(Path(source).expanduser()))
    output = Path(output).expanduser().absolute()
    detected = detect_project(root)
    root_technologies = set(detected['root_technologies'])
    if detected['primary'] not in ('unknown', 'multiple'):
        root_technologies.add(detected['primary'])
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
            lock = next((name for name in ('package-lock.json', 'pnpm-lock.yaml', 'yarn.lock')
                         if (root / name).is_file() and not (root / name).is_symlink()), None)
            if lock is None:
                issues.append('Tekrarlanabilir Node lockfile bulunamadı')
            if builder and lock == 'package-lock.json':
                engine = 'electron-builder'
                steps = [['npm.cmd', 'ci'], ['npx.cmd', 'electron-builder', '--win', '--publish', 'never']]
                output_kind = 'electron-installer-candidate'
            elif forge and lock == 'package-lock.json':
                engine = 'electron-forge'
                steps = [['npm.cmd', 'ci'], ['npx.cmd', 'electron-forge', 'make']]
                output_kind = 'electron-installer-candidate'
            else:
                issues.append('Electron builder/forge ve desteklenen lockfile birlikte doğrulanamadı')

    elif 'node' in root_technologies:
        package = _json_object(root / 'package.json')
        scripts = package.get('scripts', {}) if package else {}
        if not isinstance(scripts, dict) or not isinstance(scripts.get('build'), str) or not scripts['build'].strip():
            issues.append('package.json içinde build script’i bulunamadı')
        elif (root / 'package-lock.json').is_file() and not (root / 'package-lock.json').is_symlink():
            engine = 'npm'
            steps = [['npm.cmd', 'ci'], ['npm.cmd', 'run', 'build']]
            output_kind = 'web-build-candidate'
        else:
            issues.append('Deterministik npm lockfile bulunamadı')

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
            issues.append('PyInstaller .spec tarifi bulunamadı; genel paketleme tahmin edilmedi')

    elif 'dotnet' in root_technologies:
        projects = _project_files(root, '*.csproj')
        recipe_candidates = [path.relative_to(root).as_posix() for path in projects]
        selected = selected_recipe if isinstance(selected_recipe, str) else None
        if selected is not None and selected not in recipe_candidates:
            issues.append('Seçilen .NET projesi kaynakta bulunmuyor')
        elif len(projects) > 1 and selected is None:
            selection_required = True
            issues.append('Birden fazla .NET projesi bulundu; seçim gerekli')
        elif projects:
            project = root / (selected or recipe_candidates[0])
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
            wrapper = root / 'gradlew.bat'
            executable = str(wrapper) if wrapper.is_file() and not wrapper.is_symlink() else 'gradle.bat'
            engine = 'Gradle'
            steps = [[executable, 'build']]
            output_kind = 'java-package-candidate'
        else:
            issues.append('Tek bir Maven veya Gradle build recipe bulunamadı')

    elif 'cpp' in root_technologies:
        cmake = root / 'CMakeLists.txt'
        if cmake.is_file() and not cmake.is_symlink():
            engine = 'CMake'
            steps = [['cmake', '-S', str(root), '-B', str(output / 'cmake-build')],
                     ['cmake', '--build', str(output / 'cmake-build'), '--config', 'Release']]
            output_kind = 'cpp-build-directory-candidate'
        else:
            issues.append('CMakeLists.txt bulunamadı')

    if not steps and not issues:
        issues.append('Bu teknoloji için güvenli candidate build komutu bulunamadı')
    return {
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
