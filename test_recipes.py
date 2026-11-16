"""Read-only test selection and recipe fingerprints shared by audit/test/build."""
import hashlib
import json
import os
import sys
from pathlib import Path
from release_flow import kind_for
from path_safety import resolve_existing


class NoTestRecipe(ValueError):
    pass


def describe(source, app, version):
    source = Path(source)
    from technology_detection import detect_project
    technology = detect_project(source)
    suites = [name for name in ('tests', 'update_tests') if (source / name).is_dir()]
    files = []
    python_suite_files = [path for name in suites for path in (source / name).rglob('*.py')]
    own_source = all((source / name).is_file() for name in
                     ('packpilot_package.py', 'frozen_cli.py', 'tools/build_packpilot_payload.py'))
    if app == 'packpilot' or own_source:
        from packpilot_package import TEST_FILES
        mode = 'pilotage-smoke'
        source_version = (source / 'VERSION.txt').read_text(encoding='utf-8-sig').strip() if own_source else version
        commands = [[os.path.normcase(sys.executable), 'packpilot_package.py', '.', source_version, '--test']]
        files = [source / name for name in (*TEST_FILES, 'packpilot_package.py', 'tools/run_audit_tests.py')]
    elif suites and (python_suite_files or 'python' in technology['root_technologies']):
        mode = 'pytest'
        commands = [[os.path.normcase(sys.executable), '-m', 'pytest', '-q', *suites]]
        files += python_suite_files
        files += [source / name for name in ('pytest.ini', 'pyproject.toml', 'setup.cfg', 'conftest.py') if (source / name).is_file()]
    elif 'node' in technology['root_technologies'] and (source / 'package.json').is_file():
        package = source / 'package.json'
        data = json.loads(package.read_text(encoding='utf-8-sig'))
        scripts = data.get('scripts', {})
        if isinstance(scripts, dict) and isinstance(scripts.get('test'), str) and scripts['test'].strip():
            mode = 'npm'
            npm = 'npm.cmd' if os.name == 'nt' else 'npm'
            commands = [[npm, 'test']]
            lockfile = source / 'package-lock.json'
            if lockfile.is_file() and not lockfile.is_symlink():
                commands.insert(0, [npm, 'ci'])
                files = [package, lockfile]
            else:
                files = [package]
        else:
            if not (source / '.github' / 'workflows').is_dir():
                raise ValueError('package.json içinde gerçek test betiği yok')
            from ci_test_discovery import discover_test_commands
            try:
                commands, files = discover_test_commands(source)
            except ValueError as exc:
                raise ValueError('package.json içinde test betiği veya tanınan CI test komutu yok') from exc
            mode = 'ci-workflow-checks'
    elif 'dotnet' in technology['root_technologies'] and 'python' not in technology['root_technologies']:
        projects = sorted(
            path for path in source.rglob('*.csproj')
            if not any(part in {'.git', 'bin', 'obj', 'node_modules'}
                       for part in path.relative_to(source).parts)
            and not path.is_symlink()
        )
        test_projects = [path for path in projects if
                         'test' in path.stem.casefold()
                         or any(part.casefold() in ('test', 'tests')
                                for part in path.relative_to(source).parts[:-1])]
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
        files += [path for path in scope.rglob('*.cs')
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
            test_sources = sorted(path for path in (source / 'src' / 'test').rglob('*.java')
                                  if not path.is_symlink()) if (source / 'src' / 'test').is_dir() else []
            if not test_sources:
                raise NoTestRecipe('Maven için src/test altında Java test kaynağı bulunamadı')
            mode = 'maven-tests'
            maven = 'mvn.cmd' if os.name == 'nt' else 'mvn'
            commands = [[maven, '-B', 'test']]
            files = [pom, *test_sources]
            files += [path for path in (source / 'mvnw', source / 'mvnw.cmd',
                                        source / '.mvn' / 'wrapper' / 'maven-wrapper.properties')
                      if path.is_file() and not path.is_symlink()]
        elif gradle is not None:
            test_sources = sorted(path for path in (source / 'src' / 'test').rglob('*.java')
                                  if not path.is_symlink()) if (source / 'src' / 'test').is_dir() else []
            if not test_sources:
                raise NoTestRecipe('Gradle için src/test altında Java test kaynağı bulunamadı')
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
    elif 'rust' in technology['root_technologies']:
        manifest = source / 'Cargo.toml'
        if manifest.is_symlink() or not manifest.is_file():
            raise NoTestRecipe('Rust için Cargo.toml bulunamadı')
        mode = 'cargo-tests'
        commands = [['cargo', 'test', '--locked'] if (source / 'Cargo.lock').is_file()
                    else ['cargo', 'test']]
        files = [manifest]
        files += [source / name for name in ('Cargo.lock', 'rust-toolchain.toml', 'rust-toolchain')
                  if (source / name).is_file()]
        files += [path for base in ('src', 'tests') if (source / base).is_dir()
                  for path in (source / base).rglob('*.rs')
                  if not path.is_symlink() and not any(part in {'.git', 'target'} for part in path.relative_to(source).parts)]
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
    elif suites:
        mode = 'pytest'
        commands = [[sys.executable, '-m', 'pytest', '-q', *suites]]
        files = [source / name for name in ('pytest.ini', 'pyproject.toml', 'setup.cfg', 'conftest.py') if (source / name).is_file()]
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
        raise NoTestRecipe('Yerel test tarifi bulunamadı')
    fingerprints = {}
    resolved_source = resolve_existing(source)
    for path in sorted(set(files)):
        if path.is_symlink() or not path.is_file() or not resolve_existing(path).is_relative_to(resolved_source):
            raise ValueError('Test tarifi dosyası eksik veya kaynak dışında')
        fingerprints[path.relative_to(source).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return {'mode': mode, 'commands': commands, 'fingerprints': fingerprints}
