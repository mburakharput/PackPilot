"""Allowlisted non-publishing queue execution and real workflow milestone capture."""
from pathlib import Path
import hashlib
import re
import subprocess
import sys

from catalog import VERIFIED_BUILD
from github_sync import REPOSITORIES
from output_paths import default_output

ROOT = Path(__file__).resolve().parent
OPERATIONS = {'source-check': ('source-and-version-check',),
              'local-test-package': ('source-check-and-local-package',)}
_MILESTONE = re.compile(r'^\[(\d+)\] (.+)$')
_STAGE_TITLES = {'Kaynakları GitHub’dan al / güncelle': (1, 3),
                 'Kaynakları ve sürümü doğrula': (2, 3),
                 'Yerel test paketini oluştur': (3, 4)}


def progress_event(line, package):
    """Recognize only workflow's known, ordered stage-start and evidence lines."""
    match = _MILESTONE.match(line.strip())
    if match:
        index, title = int(match.group(1)), match.group(2)
        expected = _STAGE_TITLES.get(title)
        if expected and index == expected[0] and (package or index <= 2):
            return ({1: 5, 2: 30, 3: 55}[index], title)
    if package and line.startswith('Yeni Windows kurulum adayı doğrulandı:'):
        return 90, 'Kurulum adayı ve bütünlük doğrulandı'
    if package and line.startswith('SHA-256: '):
        return 95, 'SHA-256 doğrulandı'
    if package and line.startswith('PAKET KONUMU: '):
        return 95, 'Eklenti test paketi kayıtları hazır'
    return None



def _package_snapshot(folder):
    """Fingerprint regular installer archives; ignore links and receipt sidecars."""
    folder = Path(folder)
    if not folder.is_dir():
        return {}
    result = {}
    for path in folder.iterdir():
        if path.is_symlink() or not path.is_file() or path.suffix.lower() not in {'.exe', '.zip', '.msi'}:
            continue
        stat = path.stat()
        result[path.name] = (stat.st_size, stat.st_mtime_ns, stat.st_ino)
    return result


def _new_package_files(folder, before):
    after = _package_snapshot(folder)
    return [Path(folder) / name for name, signature in after.items()
            if before.get(name) != signature]


def local_callback(job, stage, *, runner=None, progress=None, on_artifacts=None):
    app, operation = job['app'], job['operation']
    if app not in REPOSITORIES or operation not in OPERATIONS:
        raise ValueError('Tanımsız uygulama veya işlem')
    if stage not in OPERATIONS[operation]:
        raise ValueError('Tanımsız işlem aşaması')
    if operation == 'local-test-package' and app not in VERIFIED_BUILD:
        raise ValueError('Paketleme tarifi doğrulanmamış')
    command = [sys.executable, '-u', str(ROOT / 'workflow.py'), '--app', app,
               '--destination', app, '--fresh-workspace']
    package = operation == 'local-test-package'
    if not package:
        command.append('--check-only')
    else:
        command += ['--output', str(default_output(app))]
    output_folder = default_output(app) if package else None
    before = _package_snapshot(output_folder) if package else {}
    if runner is not None or progress is None:
        result = (runner or subprocess.run)(command, cwd=str(ROOT), capture_output=True,
                        text=True, encoding='utf-8', errors='replace')
        for line in (getattr(result, 'stdout', '') or '').splitlines():
            milestone = progress_event(line, package)
            if milestone and progress:
                progress(*milestone)
        code = result.returncode
    else:
        # Stream the existing workflow output; never execute its stages twice.
        with subprocess.Popen(command, cwd=str(ROOT), stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, encoding='utf-8',
                              errors='replace', bufsize=1) as proc:
            for line in proc.stdout:
                milestone = progress_event(line, package)
                if milestone and progress:
                    progress(*milestone)
            code = proc.wait()
    if code != 0:
        raise RuntimeError(f'Yerel iş akışı başarısız (çıkış kodu {code})')
    if package and on_artifacts is not None:
        on_artifacts(job['id'], _new_package_files(output_folder, before))
    return True


def registered_operations(progress=None, on_artifacts=None):
    return {name: (lambda job, stage: local_callback(
        job, stage,
        progress=(lambda percent, detail: progress(job['id'], percent, detail)) if progress else None,
        on_artifacts=on_artifacts)) for name in OPERATIONS}
