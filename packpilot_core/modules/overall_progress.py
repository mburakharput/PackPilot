"""Evidence-based progress for five-stage packaging jobs.

A stage marker confirms that earlier stages ended.  Within the current stage,
only validated completed/total counters earn progress; wall-clock time never
pretends to be work.  Percentages represent *work estimates*, not release proof.
"""
import math
import time


class OverallProgress:
    # Relative *work* budgets, not equal stage lengths or timers.  Building is
    # normally the most expensive step.  Caller may supply a custom work plan.
    defaults = [5., 5., 20., 65., 5.]

    def __init__(self, previous=None, clock=time.monotonic, plan=None, weights=None):
        self.clock = clock
        self.previous_counts = previous.get('counts', {}) if isinstance(previous, dict) else {}
        self.counts = {}
        self.weights = list(weights if weights is not None else self.defaults)
        if len(self.weights) != 5 or not all(isinstance(n, (float, int)) and not isinstance(n, bool)
                                               and math.isfinite(n) and n > 0 for n in self.weights):
            raise ValueError('Five finite positive stage work weights are required')
        self.calibrated = weights is not None
        self.stage = 0
        self.started = clock()
        self.stage_started = self.started
        self.durations = [None] * 5
        self.floor = 0
        self.measured = 0.
        self.phase_progress = {}
        self.completed_stages = 0
        self.plan_locked = False
        if plan:
            self.workload(plan)
            self.counts.update({key: plan[key] for key in ('source_bytes', 'tests') if key in plan})
            if not self.calibrated:
                size_mib = max(0, plan.get('source_bytes', 0)) / (1024 * 1024)
                self.weights[0] = max(2., min(30., 2. + size_mib / 50))
                self.weights[2] = max(5., min(80., plan.get('tests', 0) * .25 + 5))
            self.plan_locked = bool(plan.get('file_count_scanned'))
        self._allocate()

    def _allocate(self):
        total = sum(self.weights)
        self.stage_start = 100. * sum(self.weights[:self.stage]) / total
        self.stage_share = 100. * self.weights[self.stage] / total

    def enter(self, number):
        index = min(4, max(0, number - 1))
        if index <= self.stage:
            return
        self.durations[self.stage] = max(.01, self.clock() - self.stage_started)
        self.stage = index
        self.completed_stages = index
        self.stage_started = self.clock()
        self.measured = 0.
        self.phase_progress = {}
        self._allocate()
        self.percent()

    def workload(self, audit):
        if self.plan_locked or self.stage > 0 or not isinstance(audit, dict):
            return
        technologies = audit.get('technologies', [])
        factors = {
            'python': 60., 'electron': 120., 'node': 80., 'dotnet': 70.,
            'cpp': 120., 'java': 80., 'nextjs': 110., 'rust': 130.,
            'go': 55., 'flutter': 110., 'zig': 65., 'nim': 50.,
            'lazarus': 55., 'delphi': 70., 'haskell': 110.,
            'php': 35., 'ruby': 35., 'elixir': 60., 'lua': 30.,
            'browser-extension': 25., 'unity': 150., 'godot': 90.,
            'unreal': 180., 'gamemaker': 90.,
        }
        baseline = max((factors.get(x, 60.) for x in technologies), default=80.)
        count = audit.get('file_count_scanned', 1)
        if isinstance(count, int) and not isinstance(count, bool) and count > 0:
            self.counts['files'] = count
            if not self.calibrated:
                scale = max(.5, min(5., math.sqrt(count / 100)))
                self.weights[1] = max(1., count / 500)
                self.weights[2] = max(5., 15 * scale)
                self.weights[3] = baseline * scale
        self._allocate()
        # Never lower or artificially raise already observed progress on replan.

    def observe(self, event):
        if not isinstance(event, dict):
            return
        # Cleanup also runs when a test fails. Only the explicit stage marker
        # can confirm that packaging reached final verification.
        if event.get('phase') == 'cleanup':
            return
        completed, total = event.get('completed'), event.get('total')
        if (type(completed) is not int or type(total) is not int
                or total <= 0 or not 0 <= completed <= total):
            return
        unit = event.get('unit')
        if unit not in ('bytes', 'tests', 'files', 'steps', 'items'):
            return
        phase = str(event.get('phase') or 'unnamed')
        key = (self.stage, phase, unit)
        ratio = completed / total
        self.phase_progress[key] = max(self.phase_progress.get(key, 0.), ratio)
        # Multiple unrelated sub-operations must not each consume 100% of a
        # stage. For multiple phases, a per-phase work budget must be supplied.
        portion = event.get('work_share')
        offset = event.get('work_offset')
        valid_portion = (isinstance(portion, (int, float)) and not isinstance(portion, bool)
                         and math.isfinite(portion) and 0 < portion <= 1)
        valid_offset = (isinstance(offset, (int, float)) and not isinstance(offset, bool)
                        and math.isfinite(offset) and 0 <= offset < 1)
        if valid_portion and valid_offset and offset + portion <= 1 + 1e-9:
            # Declared, nonoverlapping work segments: an actual completed
            # command contributes only its own budget, never a whole stage.
            self.measured = max(self.measured, min(1., offset + ratio * portion))
        elif valid_portion and offset is None:
            self.measured = max(self.measured, min(1., ratio * portion))
        elif len(self.phase_progress) == 1 and offset is None and portion is None:
            # Reserve 5% of stage for uninstrumented finalization.
            self.measured = max(self.measured, .95 * ratio)
        self.percent()

    def stage_percent(self):
        if not self.phase_progress:
            return None
        return min(99, int(self.measured * 100))

    def percent(self):
        value = int(self.stage_start + self.stage_share * self.measured)
        self.floor = max(self.floor, min(99, value))
        return self.floor

    def finish(self, success):
        if not success:
            return None
        self.durations[self.stage] = max(.01, self.clock() - self.stage_started)
        if any(x is None for x in self.durations):
            return None
        return {'durations': [round(x, 3) for x in self.durations], 'counts': self.counts}

def profile_key(command):
    import hashlib
    # Separate histories for source, target and build options, never across projects.
    options = []
    for flag in ('--source', '--github', '--package-format', '--entry', '--recipe'):
        if flag in command and command.index(flag) + 1 < len(command):
            options.extend([flag, str(command[command.index(flag) + 1])])
    return hashlib.sha256('\0'.join(options).encode('utf-8')).hexdigest()


def plan_workload(command):
    """Bounded read-only inventory. Does not import tests, run tools or extract archives."""
    import os
    import re
    import zipfile
    from pathlib import Path
    result = {'file_count_scanned': 0, 'source_bytes': 0, 'tests': 0,
              'technologies': [], 'partial': False}
    if (not isinstance(command, (list, tuple)) or '--source' not in command
            or command.index('--source') + 1 >= len(command)):
        result['partial'] = True
        return result
    raw_source = command[command.index('--source') + 1]
    if not isinstance(raw_source, (str, os.PathLike)) or not str(raw_source).strip():
        result['partial'] = True
        return result
    source = Path(raw_source).expanduser()
    technologies = set()
    text_budget = 8 * 1024 * 1024
    def record(name, size, text=''):
        result['file_count_scanned'] += 1
        result['source_bytes'] += size
        leaf = name.replace('\\', '/').rsplit('/', 1)[-1]
        if leaf.endswith('.py'):
            technologies.add('python')
        for suffix, tech in (
            ('.csproj', 'dotnet'), ('.fsproj', 'dotnet'), ('.vbproj', 'dotnet'),
            ('.java', 'java'), ('.kt', 'java'), ('.cpp', 'cpp'), ('.c', 'cpp'),
            ('.go', 'go'), ('.rs', 'rust'), ('.dart', 'flutter'),
            ('.zig', 'zig'), ('.nim', 'nim'), ('.nimble', 'nim'),
            ('.lpi', 'lazarus'), ('.dproj', 'delphi'), ('.cabal', 'haskell'),
            ('.rockspec', 'lua'),
        ):
            if leaf.endswith(suffix): technologies.add(tech)
        for marker, tech in (
            ('CMakeLists.txt', 'cpp'), ('meson.build', 'cpp'), ('build.ninja', 'cpp'),
            ('Cargo.toml', 'rust'), ('go.mod', 'go'), ('pubspec.yaml', 'flutter'),
            ('build.zig', 'zig'), ('composer.json', 'php'), ('Gemfile', 'ruby'),
            ('mix.exs', 'elixir'), ('project.godot', 'godot'), ('manifest.json', 'browser-extension'),
        ):
            if leaf == marker: technologies.add(tech)
        if leaf == 'package.json':
            technologies.add('node')
            if '"electron"' in text: technologies.add('electron')
        if leaf.startswith('test_') or leaf.endswith('_test.py'):
            result['tests'] += len(re.findall(r'(?m)^\s*(?:async\s+)?def\s+test_\w+\s*\(', text))
        elif leaf.endswith('_test.go'):
            result['tests'] += max(1, len(re.findall(r'(?m)^\s*func\s+Test\w+\s*\(', text)))
        elif leaf.endswith('_test.dart'):
            result['tests'] += 1
    try:
        # A missing/unsupported input must never turn into a scan of its parent.
        # A file path is only a supported workload source when it is a ZIP.
        if (not source.exists() or source.is_symlink()
                or (hasattr(source, 'is_junction') and source.is_junction())
                or (source.is_file() and not zipfile.is_zipfile(source))
                or not (source.is_file() or source.is_dir())):
            result['partial'] = True
            return result
        if source.is_file():
            with zipfile.ZipFile(source) as archive:
                for item in archive.infolist()[:20000]:
                    if item.is_dir(): continue
                    text = ''
                    if item.file_size <= min(1024 * 1024, text_budget) and (item.filename.endswith('.py') or item.filename.endswith('package.json')):
                        text = archive.read(item).decode('utf-8', errors='replace')
                        text_budget -= item.file_size
                    record(item.filename, item.file_size, text)
                result['partial'] = len(archive.infolist()) > 20000
        else:
            root = source if source.is_dir() else source.parent
            excluded = {'.git', '.venv', 'venv', 'node_modules', '__pycache__', '.next', 'dist', 'build'}
            for directory, dirs, files in os.walk(root, followlinks=False):
                dirs[:] = [name for name in dirs if name not in excluded and not name.startswith('.validation')
                           and not Path(directory, name).is_symlink() and not Path(directory, name).is_junction()]
                for name in files:
                    path = Path(directory, name)
                    if path.is_symlink() or (hasattr(path, 'is_junction') and path.is_junction()): continue
                    size = path.stat().st_size
                    text = path.read_text(encoding='utf-8', errors='replace') if size <= min(1024 * 1024, text_budget) and (name.startswith('test_') or name.endswith('_test.py') or name.endswith('_test.go') or name == 'package.json') else ''
                    if text: text_budget -= size
                    record(name, size, text)
                    if result['file_count_scanned'] >= 20000:
                        result['partial'] = True
                        break
                if result['partial']: break
    except (OSError, ValueError, zipfile.BadZipFile):
        result['partial'] = True
    result['technologies'] = sorted(technologies)
    return result
