"""Real, cancellable pytest runs and durable reports; no publication actions."""
import ast
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
import xml.etree.ElementTree as ET

SCOPES = ('source', 'ui', 'pipeline', 'full')
COUNT_KEYS = ('passed', 'failed', 'errors', 'skipped', 'xfail', 'xpass', 'blocked')
EXCLUDED = {'.git', '.venv', 'venv', 'node_modules', '__pycache__', 'fixtures', 'dist', 'build'}


def redact(text):
    text = re.sub(r'(?i)\b(?:gh[pousr]_[A-Za-z0-9_]{12,}|github_pat_[A-Za-z0-9_]{12,})', '[gizlendi]', str(text))
    return re.sub(r'''(?i)((?:password|secret|access_token|api_key|authorization)\s*[:=]\s*)[^\s,;"'<>]+''', r'\1[gizlendi]', text)


_COLLECTED = re.compile(r'(?:^|\s)collected (\d+) items?')
_RESULT = re.compile(r'^(\S+::\S.*?) (PASSED|FAILED|SKIPPED|ERROR|XFAIL|XPASS)\b')
_RUNNING = re.compile(r'^(\S+::\S.*?)\s*$')


class ProgressTracker:
    """Turn pytest -v output into real counters; no total means no percentage."""

    def __init__(self):
        self.total = None
        self.counts = {'passed': 0, 'failed': 0, 'errors': 0, 'skipped': 0}
        self.current = ''

    @property
    def done(self):
        return sum(self.counts.values())

    def feed(self, line):
        line = line.strip()
        found = _COLLECTED.search(line)
        if found:
            self.total = int(found.group(1))
            return self.snapshot()
        result = _RESULT.match(line)
        if result:
            self.current = result.group(1)
            outcome = result.group(2)
            key = ('failed' if outcome == 'FAILED' else 'errors' if outcome == 'ERROR' else
                   'skipped' if outcome in ('SKIPPED', 'XFAIL') else 'passed')
            self.counts[key] += 1
            return self.snapshot()
        return None

    def snapshot(self):
        percent = None if not self.total else min(100, int(self.done * 100 / self.total))
        remaining = None if self.total is None else max(0, self.total - self.done)
        return {'total': self.total, 'done': self.done, 'remaining': remaining, 'percent': percent,
                'current': self.current, **self.counts}


def completed_nodeids(journal):
    """Node ids that finished (any verdict) in an interrupted run's journal."""
    done = []
    try:
        for line in Path(journal).read_text(encoding='utf-8', errors='replace').splitlines():
            match = _RESULT.match(line.strip())
            if match and match.group(2) != 'ERROR':
                done.append(match.group(1))
    except OSError:
        return []
    return done


def failed_nodeids(cases, allowed_files):
    """Rebuild pytest node ids of failed/error cases from JUnit classnames."""
    result = []
    files = sorted(allowed_files, key=len, reverse=True)
    for case in cases or ():
        if case.get('status') not in ('failed', 'errors'):
            continue
        dotted = case.get('class', '')
        for path in files:
            module = path[:-3].replace('/', '.')
            if dotted == module or dotted.startswith(module + '.'):
                parts = [p for p in dotted[len(module):].split('.') if p]
                result.append('::'.join([path, *parts, case['name']]))
                break
    return result


def test_sources_digest(root, selected_files):
    """Fingerprint the exact selected test sources used by a run."""
    root = Path(root).absolute()
    manifest = {}
    for relative in sorted(set(selected_files)):
        path = root / relative
        manifest[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()


def category(path):
    name = Path(path).name.casefold()
    if any(word in name for word in ('source', 'technology', 'metadata', 'archive', 'component', 'logo', 'svg', 'intelligence', 'python', 'javascript')):
        return 'source'
    if any(word in name for word in ('ui', 'gui', 'navigation', 'layout', 'responsive', 'dashboard', 'theme', 'chooser')):
        return 'ui'
    return 'pipeline'


def _has_test_definitions(path):
    """Ignore empty test_*.py stubs without executing or importing them.

    Syntax-invalid files remain discoverable so pytest reports the real error.
    Dynamic pytest collection hooks remain discoverable as well.
    """
    try:
        if path.stat().st_size > 2 * 1024 * 1024:
            return True  # let pytest surface oversized/invalid test sources
        tree = ast.parse(path.read_text(encoding='utf-8-sig'))
    except (OSError, SyntaxError, UnicodeError, ValueError):
        return True
    for item in tree.body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and (
                item.name.startswith('test_') or item.name in ('pytest_generate_tests', 'pytest_collect_file')):
            return True
        if isinstance(item, ast.ClassDef) and item.name.startswith('Test'):
            if any(isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef))
                   and method.name.startswith('test_') for method in item.body):
                return True
        # unittest.TestCase can use a class name unrelated to Test; keep it.
        if isinstance(item, ast.ClassDef) and any(
                isinstance(base, (ast.Name, ast.Attribute)) and
                (getattr(base, 'id', '') == 'TestCase' or getattr(base, 'attr', '') == 'TestCase')
                for base in item.bases):
            return True
    return False


def discover_tests(root):
    from local_source_prepare import _path_has_link_component
    root = Path(root).absolute()
    if _path_has_link_component(root) or not root.is_dir():
        raise ValueError('PackPilot test kaynak klasÃ¶rÃ¼ bulunamadÄ± veya baÄŸlantÄ± iÃ§eriyor.')
    found = []
    for current, dirs, files in os.walk(root, followlinks=False):
        folder = Path(current)
        dirs[:] = [name for name in dirs if name not in EXCLUDED
                   and not name.startswith('.') and not _path_has_link_component(folder / name)]
        for name in files:
            if not name.startswith('test_') or not name.endswith('.py'):
                continue
            path = folder / name
            if _path_has_link_component(path) or not _has_test_definitions(path):
                continue
            relative = path.relative_to(root).as_posix()
            found.append({'path': relative, 'scope': category(relative)})
            if len(found) > 4000:
                raise ValueError('Test dosyasÄ± sayÄ±sÄ± gÃ¼venli sÄ±nÄ±rÄ± aÅŸÄ±yor.')
    return sorted(found, key=lambda row: row['path'])


def parse_junit(path):
    path = Path(path)
    if not path.is_file() or path.stat().st_size > 32 * 1024 * 1024:
        raise ValueError('JUnit sonucu yok veya boyut sÄ±nÄ±rÄ±nÄ± aÅŸÄ±yor.')
    raw = path.read_text(encoding='utf-8')
    if re.search(r'<!\s*(DOCTYPE|ENTITY)', raw, re.I):
        raise ValueError('GÃ¼vensiz XML test raporu.')
    root = ET.fromstring(raw)
    counts = dict.fromkeys(COUNT_KEYS, 0)
    cases = []
    for node in root.iter('testcase'):
        status, reason = 'passed', ''
        error, failure, skipped = node.find('error'), node.find('failure'), node.find('skipped')
        if error is not None:
            status, reason = 'errors', error.get('message', '')
        elif failure is not None:
            reason = failure.get('message', '')
            status = 'xpass' if 'XPASS(strict)' in reason else 'failed'
        elif skipped is not None:
            reason = skipped.get('message', '')
            status = 'xfail' if skipped.get('type') == 'pytest.xfail' else 'skipped'
        elif any(item.get('name') == 'packpilot.outcome' and item.get('value') == 'xpass'
                 for item in node.findall('./properties/property')):
            status = 'xpass'
        counts[status] += 1
        environment_blocked = status == 'skipped' and any(word in reason.casefold() for word in (
            'privilege', 'unavailable', 'not installed', 'environment', 'ortam', 'yetki', 'eriÅŸim'))
        if environment_blocked:
            counts['blocked'] += 1  # Subset of skipped; never added to total again.
        try:
            duration = max(0.0, float(node.get('time', '0')))
        except ValueError:
            duration = 0.0
        cases.append({'name': node.get('name', ''), 'class': node.get('classname', ''),
                      'status': status, 'seconds': duration, 'reason': redact(reason)[:2000],
                      'environment_blocked': environment_blocked})
    return counts, cases


def report_markdown(report):
    lines = ['# PackPilot Test Merkezi', '', f"Durum: {report['status']}",
             f"BaÅŸlangÄ±Ã§: {report['started_at']}", f"Kapsam: {report['scope']}",
             f"SÃ¼re: {report.get('seconds', 0):.2f} saniye", '', '## DoÄŸrulanmÄ±ÅŸ sonuÃ§lar', '']
    counts = report.get('counts')
    if counts is None:
        lines.append('JUnit sonucu Ã¼retilemedi; baÅŸarÄ±/baÅŸarÄ±sÄ±zlÄ±k sayÄ±larÄ± bilinmiyor.')
    else:
        lines.extend(f'- {key}: {counts[key]}' for key in COUNT_KEYS)
        lines.append('- blocked, skipped iÃ§indeki ortam engelleridir; toplamda ikinci kez sayÄ±lmaz.')
    if report.get('reason'):
        lines.extend(['', 'AÃ§Ä±klama: ' + report['reason']])
    lines.extend(['', '## Komut ve ortam', '', '```json',
                  json.dumps({'command': report.get('command'), 'environment': report.get('environment')},
                             ensure_ascii=False, indent=2), '```', '', '## BaÅŸarÄ±sÄ±z / atlanan testler', ''])
    for case in report.get('cases', []):
        if case['status'] != 'passed':
            lines.append(f"- {case['status']}: {case['class']}::{case['name']} â€” {case['reason']}")
    lines.extend(['', 'Statik test sonucu; gerÃ§ek kurulum, gÃ¼venilir imza veya yayÄ±n onayÄ± deÄŸildir.'])
    return '\n'.join(lines)


@dataclass(frozen=True)
class RunRequest:
    source_root: Path
    history_root: Path
    scope: str = 'source'
    selected: tuple = ()
    timeout: float = 300
    authorized: bool = False
    source_information: dict = field(default_factory=dict)
    continue_on_failure: bool = False
    nodeids: tuple = ()
    deselect: tuple = ()
    expected_test_sources_sha256: str = ''


class RegressionRunner:
    def __init__(self, *, on_log=lambda text: None, on_result=lambda data: None, on_progress=lambda data: None):
        self.on_log, self.on_result, self.on_progress = on_log, on_result, on_progress
        self.cancelled = threading.Event()
        self.thread = None
        self.process = None

    def start(self, request):
        self._prepare(request)
        self.thread = threading.Thread(target=self._run, args=(request,), daemon=True, name='packpilot-pytest')
        self.thread.start()

    def run_blocking(self, request):
        """Execute on the caller's worker thread (used by the Qt worker adapter)."""
        self._prepare(request)
        self.run_prepared(request)

    def prepare(self, request):
        """Validate and reset run state before a Qt worker is started."""
        self._prepare(request)

    def run_prepared(self, request):
        """Execute a request prepared by the GUI thread; preserve early cancellation."""
        self.thread = threading.current_thread()
        try:
            self._run(request)
        finally:
            self.thread = None

    def _prepare(self, request):
        self.validate_request(request)
        self.cancelled.clear()
        self.process = None

    def validate_request(self, request):
        if not request.authorized:
            raise ValueError('Testleri baÅŸlatma isteÄŸi gerekli.')
        if self.thread is not None and self.thread.is_alive():
            raise ValueError('Bir test Ã§alÄ±ÅŸmasÄ± zaten sÃ¼rÃ¼yor.')
        if request.scope not in SCOPES or not 1 <= request.timeout <= 7200:
            raise ValueError('Test kapsamÄ± veya sÃ¼re sÄ±nÄ±rÄ± geÃ§ersiz.')
        if (request.expected_test_sources_sha256
                and not re.fullmatch(r'[a-f0-9]{64}', request.expected_test_sources_sha256)):
            raise ValueError('Devam kaydÄ±nÄ±n kaynak Ã¶zeti geÃ§ersiz.')

    def stop(self):
        self.cancelled.set()

    def _kill(self, process):
        if process.poll() is not None:
            return
        if os.name == 'nt':
            try:
                subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'],
                    capture_output=True, timeout=10, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            except (OSError, subprocess.TimeoutExpired):
                pass
        if process.poll() is None:
            process.kill()

    def _run(self, request):
        started = time.monotonic()
        run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ-') + uuid.uuid4().hex[:10]
        report = {'schema': 1, 'run_id': run_id, 'started_at': datetime.now(timezone.utc).isoformat(),
            'scope': request.scope, 'status': 'blocked', 'counts': None, 'cases': [],
            'source_information': request.source_information, 'command': [],
            'environment': {'platform': platform.platform(), 'python': platform.python_version(),
                            'isolated': True, 'live_publication_authorized': False}}
        folder = None
        timed_out = threading.Event()
        try:
            from local_source_prepare import _path_has_link_component
            history = Path(request.history_root).absolute()
            if _path_has_link_component(history):
                raise ValueError('Test geÃ§miÅŸi yolu baÄŸlantÄ± iÃ§eremez.')
            history.mkdir(parents=True, exist_ok=True)
            folder = history / run_id
            folder.mkdir()
            available = discover_tests(request.source_root)
            allowed = {row['path']: row for row in available}
            selected = tuple(request.selected) or tuple(row['path'] for row in available
                if request.scope == 'full' or row['scope'] == request.scope)
            if not selected or any(path not in allowed for path in selected):
                raise ValueError('Ã‡alÄ±ÅŸtÄ±rÄ±labilir test bulunamadÄ± veya test seÃ§imi gÃ¼ncel kaynakla eÅŸleÅŸmiyor.')
            python = sys.executable if not getattr(sys, 'frozen', False) else shutil.which('python')
            if not python:
                raise ValueError('Testler iÃ§in Python ve pytest kurulumu gerekli.')
            root = Path(request.source_root).absolute()
            junit = folder / 'junit.xml'
            temporary = folder / 'temporary'
            temporary.mkdir()
            private_home = folder / 'profile'
            private_home.mkdir()
            environment = dict(os.environ)
            for key in list(environment):
                if re.search(r'(?i)(token|password|secret|credential|private_key|access_key)', key):
                    environment.pop(key)
            environment.update(PYTEST_DISABLE_PLUGIN_AUTOLOAD='1', PYTHONDONTWRITEBYTECODE='1',
                PYTEST_ADDOPTS='', GIT_ALLOW_PROTOCOL='file', GH_HOST='127.0.0.1', NO_PROXY='*',
                PYTHONIOENCODING='utf-8', QT_QPA_PLATFORM='offscreen', PACKPILOT_OFFLINE_TESTS='1',
                TMP=str(temporary), TEMP=str(temporary), USERPROFILE=str(private_home),
                APPDATA=str(private_home / 'AppData'), LOCALAPPDATA=str(private_home / 'LocalAppData'),
                GH_CONFIG_DIR=str(private_home / 'gh'), GIT_CONFIG_GLOBAL=str(private_home / 'gitconfig'),
                GIT_CONFIG_SYSTEM='NUL' if os.name == 'nt' else '/dev/null',
                GIT_CONFIG_COUNT='1', GIT_CONFIG_KEY_0='safe.directory', GIT_CONFIG_VALUE_0=folder.as_posix() + '/*')
            paths = [str(Path(__file__).resolve().parent)]
            paths.extend(str(Path(entry).absolute()) for entry in os.environ.get('PYTHONPATH', '').split(os.pathsep) if entry)
            environment['PYTHONPATH'] = os.pathsep.join(dict.fromkeys(paths))
            for key in ('HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'SSH_AUTH_SOCK'):
                environment.pop(key, None)
            command = [python, '-m', 'pytest', '-v', '-p', 'no:cacheprovider',
                '-p', 'packpilot_test_isolation', '-o', 'addopts=', '--tb=short',
                '--junitxml=' + str(junit), '--basetemp=' + str(temporary / 'pytest'),
                *[str(root / path) for path in selected]]
            for nodeid in request.nodeids:
                if nodeid.split('::', 1)[0] not in allowed or not re.fullmatch(r'[^\x00-\x1f]+', nodeid):
                    raise ValueError('Test dÃ¼ÄŸÃ¼mÃ¼ seÃ§ili kaynakla eÅŸleÅŸmiyor.')
            if request.nodeids:
                command = command[:command.index(str(root / selected[0]))] + [
                    str(root / n.split('::', 1)[0]) + ('::' + n.split('::', 1)[1]) for n in request.nodeids]
            for nodeid in request.deselect:
                if nodeid.split('::', 1)[0] not in allowed:
                    raise ValueError('Devam kaydÄ± seÃ§ili kaynakla eÅŸleÅŸmiyor.')
                command += ['--deselect', nodeid]
            # Independent Test Center: opt-in full diagnostics, unlike build gates.
            if not request.continue_on_failure:
                command.append('--maxfail=1')
            # Plugin discovery stays disabled; load only the declared Qt test
            # dependency when available in the same Python environment.
            if not getattr(sys, 'frozen', False):
                import importlib.util
                if importlib.util.find_spec('pytestqt') is not None:
                    command[4:4] = ['-p', 'pytestqt.plugin']
                    environment['PYTEST_QT_API'] = 'pyside6'
            report['command'] = command
            report['selected_files'] = list(selected)
            report['test_sources_sha256'] = test_sources_digest(root, selected)
            if (request.expected_test_sources_sha256
                    and report['test_sources_sha256'] != request.expected_test_sources_sha256):
                raise ValueError('Kesilen çalışmanın test içeriği değişmiş; devam isteği geçersiz.')
            report['source_root'] = str(root)
            if getattr(sys, 'frozen', False):
                # A frozen app cannot assume its external Python has pytest, Qt,
                # or pytest-qt. Check in this worker thread before starting a long run.
                check = subprocess.run(
                    [python, '-c',
                     'import importlib.util, json; print(json.dumps({m: bool(importlib.util.find_spec(m)) for m in ("pytest", "pytestqt", "PySide6")}))'],
                    capture_output=True, text=True, encoding='utf-8', errors='replace',
                    timeout=15, env=environment, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                if check.returncode:
                    raise ValueError('Harici test Python ortamÄ± denetlenemedi.')
                try:
                    modules = json.loads(check.stdout.strip())
                except (ValueError, TypeError):
                    raise ValueError('Harici Python baÄŸÄ±mlÄ±lÄ±k denetimi geÃ§ersiz sonuÃ§ dÃ¶ndÃ¼rdÃ¼.')
                if not modules.get('pytest'):
                    raise ValueError('Harici Python ortamÄ±nda pytest kurulu deÄŸil.')
                qt_required = any(
                    b'qtbot' in (root / path).read_bytes()[:2 * 1024 * 1024]
                    or b'pytestqt' in (root / path).read_bytes()[:2 * 1024 * 1024]
                    for path in selected)
                if qt_required:
                    missing = [module for module in ('pytestqt', 'PySide6') if not modules.get(module)]
                    if missing:
                        raise ValueError('Qt testleri iÃ§in harici Python ortamÄ±nda eksik: ' + ', '.join(missing))
                    command[4:4] = ['-p', 'pytestqt.plugin']
                    environment['PYTEST_QT_API'] = 'pyside6'
                    report['command'] = command
            if self.cancelled.is_set():
                report['status'], report['reason'] = 'cancelled', 'Ã‡alÄ±ÅŸma baÅŸlamadan durduruldu.'
                return
            self.process = subprocess.Popen(command, cwd=root, env=environment, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace',
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            process = self.process
            def watch():
                while process.poll() is None:
                    if self.cancelled.wait(0.1):
                        self._kill(process)
                        return
                    if time.monotonic() - started >= request.timeout:
                        timed_out.set()
                        self._kill(process)
                        return
            watcher = threading.Thread(target=watch, daemon=True, name='packpilot-pytest-stop')
            watcher.start()
            size = 0
            tracker = ProgressTracker()
            with (folder / 'journal.log').open('w', encoding='utf-8') as log:
                for raw in process.stdout:
                    line = redact(raw[:16384])
                    size += len(line.encode('utf-8'))
                    if size <= 8 * 1024 * 1024:
                        log.write(line)
                        log.flush()
                        self.on_log(line)
                    snapshot = tracker.feed(line)
                    if snapshot is not None:
                        self.on_progress(snapshot)
            process.stdout.close()
            report['returncode'] = process.wait()
            # Do not report the Qt worker finished while its bounded process-tree
            # termination helper may still be running taskkill.
            watcher.join(timeout=11)
            report['status'] = ('cancelled' if self.cancelled.is_set() else 'timeout' if timed_out.is_set()
                                else 'completed' if report['returncode'] == 0 else 'failed')
            if request.expected_test_sources_sha256:
                try:
                    unchanged = test_sources_digest(root, selected) == request.expected_test_sources_sha256
                except OSError:
                    unchanged = False
                if not unchanged:
                    report['status'] = 'blocked'
                    report['reason'] = ('Test kaynakları koşu sırasında değişti; devam koşusunun sonucu '
                                        'güvenilir kabul edilmedi.')
            if junit.is_file():
                report['counts'], report['cases'] = parse_junit(junit)
                junit.write_text(redact(junit.read_text(encoding='utf-8')), encoding='utf-8')
            elif report['status'] not in ('cancelled', 'timeout'):
                report['status'] = 'blocked'
                report['reason'] = 'pytest sonuÃ§ raporu Ã¼retmedi; gÃ¼nlÃ¼kte ortam veya toplama hatasÄ±nÄ± inceleyin.'
            if report.get('returncode') == 5:
                report['status'], report['reason'] = 'blocked', 'SeÃ§ilen kapsamda test toplanmadÄ±.'
        except Exception as exc:
            report['reason'] = redact(type(exc).__name__ + ': ' + str(exc))[:2000]
            if self.process is not None and self.process.poll() is None:
                self._kill(self.process)
        finally:
            report['seconds'] = round(time.monotonic() - started, 3)
            report['finished_at'] = datetime.now(timezone.utc).isoformat()
            if folder is not None:
                try:
                    payload = redact(json.dumps(report, ensure_ascii=False, indent=2))
                    (folder / 'report.json').write_text(payload, encoding='utf-8')
                    (folder / 'report.md').write_text(report_markdown(report), encoding='utf-8')
                    report['report_directory'] = str(folder)
                except OSError as exc:
                    report['persistence_error'] = type(exc).__name__
            self.on_result(report)


def history_reports(root):
    from local_source_prepare import _path_has_link_component
    root = Path(root)
    if not root.is_dir() or _path_has_link_component(root):
        return []
    found = []
    total = 0
    for path in sorted(root.glob('*/report.json'), reverse=True)[:100]:
        if _path_has_link_component(path) or path.stat().st_size > 32 * 1024 * 1024:
            continue
        total += path.stat().st_size
        if total > 32 * 1024 * 1024:
            break
        try:
            value = json.loads(path.read_text(encoding='utf-8'))
            if isinstance(value, dict) and value.get('schema') == 1:
                value['report_directory'] = str(path.parent)
                found.append(value)
        except (ValueError, OSError):
            continue
    return found
