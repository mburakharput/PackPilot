"""Discover safe, explicit test/check commands from GitHub Actions YAML."""
from path_safety import resolve_existing
from pathlib import Path
import os
import shlex
import yaml

MAX_WORKFLOW_BYTES = 1024 * 1024


def _steps(document):
    jobs = document.get('jobs') if isinstance(document, dict) else None
    if not isinstance(jobs, dict):
        return
    for job in jobs.values():
        if not isinstance(job, dict):
            continue
        steps = job.get('steps')
        if not isinstance(steps, list):
            continue
        for step in steps:
            if isinstance(step, dict) and isinstance(step.get('run'), str):
                working_directory = step.get('working-directory')
                if working_directory not in (None, '', '.', '${{ github.workspace }}'):
                    raise ValueError('Özel working-directory CI test tarifi güvenle yönlendirilemiyor')
                yield step['run']


def _tokens(line):
    if any(operator in line for operator in ('&&', '||', ';', '|', '>', '<', '`', '$(')):
        return None
    try:
        return shlex.split(line, posix=True)
    except ValueError:
        return None


def _is_test_command(tokens):
    if not tokens:
        return False
    executable = Path(tokens[0]).name.casefold()
    args = [token.casefold() for token in tokens[1:]]
    if executable in ('pytest', 'pytest.exe'):
        return True
    if executable in ('python', 'python3', 'python.exe', 'py'):
        return '-m' in args and 'pytest' in args
    if executable in ('npm', 'npm.cmd'):
        return bool(args and args[0] == 'test')
    if executable in ('node', 'node.exe'):
        return bool(args and args[0] == '--test')
    if executable in ('npx', 'npx.cmd'):
        if args[:2] == ['--yes', 'tsx']:
            return '--test' in args
        return bool(args and args[0] in ('tsc', 'eslint')
                    and (args[0] != 'tsc' or '--noemit' in args))
    if executable == 'dotnet':
        return bool(args and args[0] == 'test')
    if executable in ('mvn', 'mvn.cmd'):
        return 'test' in args
    if executable in ('gradle', 'gradle.bat', 'gradlew', 'gradlew.bat'):
        return 'test' in args
    if executable == 'ctest':
        return True
    if executable == 'cargo':
        return bool(args and args[0] == 'test')
    return False


def discover_test_commands(source):
    """Return allowlisted workflow commands and files to fingerprint; execute nothing."""
    root = resolve_existing(Path(source).expanduser())
    workflow_root = root / '.github' / 'workflows'
    if workflow_root.is_symlink() or not workflow_root.is_dir():
        raise ValueError('CI test workflow klasörü bulunamadı')

    commands = []
    evidence = []
    for workflow in sorted((*workflow_root.glob('*.yml'), *workflow_root.glob('*.yaml'))):
        if workflow.is_symlink() or not workflow.is_file():
            continue
        if workflow.stat().st_size > MAX_WORKFLOW_BYTES:
            raise ValueError('CI workflow dosyası izin verilen boyutu aşıyor')
        document = yaml.safe_load(workflow.read_text(encoding='utf-8-sig'))
        for script in _steps(document):
            for raw_line in script.splitlines():
                line = raw_line.strip()
                if not line or line.startswith(('#', '$')):
                    continue
                tokens = _tokens(line)
                if not _is_test_command(tokens):
                    continue
                command = tokens
                if command not in commands:
                    commands.append(command)
                evidence.append(workflow)
                for token in tokens[1:]:
                    candidate = root / token
                    if (candidate.is_file() and not candidate.is_symlink()
                            and candidate.resolve().is_relative_to(root)):
                        evidence.append(candidate)

    if not commands:
        raise ValueError('CI workflow içinde tanınan test/typecheck/lint komutu bulunamadı')

    package = root / 'package.json'
    lockfile = root / 'package-lock.json'
    if package.is_file() and lockfile.is_file() and any(
            Path(command[0]).name.casefold() in ('npm', 'npm.cmd', 'npx', 'npx.cmd')
            for command in commands):
        npm = 'npm.cmd' if os.name == 'nt' else 'npm'
        if [npm, 'ci'] not in commands:
            commands.insert(0, [npm, 'ci'])
        evidence.extend((package, lockfile))

    safe_evidence = []
    for path in evidence:
        if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root):
            raise ValueError('CI test girdisi kaynak dışında veya güvenli değil')
        safe_evidence.append(path)
    return commands, sorted(set(safe_evidence))
