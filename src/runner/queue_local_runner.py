"""Allowlisted non-publishing queue execution and real workflow milestone capture."""
from project_registry import registry_path
from pathlib import Path
import json
import re
import subprocess
import sys

from output_paths import default_output

ROOT = Path(__file__).resolve().parents[2]
OPERATIONS = {'source-check': ('source-and-version-check',),
              'local-test-package': ('source-check-and-local-package',)}
_MILESTONE = re.compile(r'^\[(\d+)\] (.+)$')
_STAGE_TITLES = {'Kaynakları GitHub’dan al / güncelle': (1, 3),
                 'Kaynakları ve sürümü doğrula': (2, 3),
                 'Yerel test paketini oluştur': (3, 4),
                 'Kaynak dosyaları hazırlanıyor': (1, 3),
                 'Proje türünü ve yapılandırmayı kontrol et': (2, 3)}


def progress_event(line, package):
    """Recognize only workflow's known, ordered stage-start and evidence lines."""
    match = _MILESTONE.match(line.strip())
    if match:
        index, title = int(match.group(1)), match.group(2)
        if package and index == 3 and title == 'Proje hazırlığı ve testler':
            return 60, title
        if package and index == 4:
            return 75, title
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



def _registered_project(app):
    """Look up the enabled user project at execution time, never a built-in slug."""
    from project_registry import load
    projects = load(registry_path())
    return next((item for item in projects if item['id'] == app and item['enabled']), None)


def _generic_command(project, package, *, output_folder=None):
    """Use the shared source detector and test runner, not legacy workflow.py."""
    if project['source_type'] == 'github':
        source_args = ['--github', project['repository']]
    else:
        from path_safety import resolve_existing
        source = resolve_existing(Path(project['source_path']).expanduser())
        if not (source.is_file() or source.is_dir()):
            raise ValueError('Kayıtlı yerel kaynak bulunamadı')
        source_args = ['--source', str(source)]
    command = [sys.executable, str(ROOT / 'src' / 'packaging' / 'generic_exe.py'),
               *source_args, '--authorized']
    if not package:
        return command + ['--inspect-only']
    # Queue packaging requires explicit, persistent user-supplied identity.
    # Deriving a version/publisher from the repository name is unsafe.
    version = project.get('version')
    publisher = project.get('publisher')
    if not isinstance(version, str) or not re.fullmatch(r'\d+\.\d+\.\d+(?:\.\d+)?', version):
        raise ValueError('Kuyruktan paketleme için kayıtlı geçerli sürüm gerekli; Uzman Modunu kullanın')
    if not isinstance(publisher, str) or not publisher.strip():
        raise ValueError('Kuyruktan paketleme için kayıtlı yayıncı gerekli; Uzman Modunu kullanın')
    return command + ['--name', project['name'], '--version', version,
                      '--publisher', publisher, '--output', str(output_folder if output_folder is not None else default_output(project['id'])),
                      '--require-test-evidence', '--use-suite-source-identity']


def local_callback(job, stage, *, runner=None, progress=None, on_artifacts=None,
                   on_source=None, cancel_file=None):
    app, operation = job['app'], job['operation']
    if operation not in OPERATIONS or stage not in OPERATIONS[operation]:
        raise ValueError('Tanımsız işlem veya işlem aşaması')
    project = _registered_project(app)
    if project is None:
        raise ValueError('Uygulamalarım içinde etkin kayıt bulunamadı')
    from registered_project_sync import project_source
    mode, location = project_source(project)
    if job.get('source') is not None and job['source'] != {'kind': mode, 'location': location}:
        raise ValueError('Kuyruğa alınan kaynak değişti. Yeni bir iş ekleyin.')
    if job.get('package_identity') is not None:
        identity = job['package_identity']
        project = {**project, 'version': identity['version'], 'publisher': identity['publisher']}
    package = operation == 'local-test-package'
    expected_commit = None
    output_folder = default_output(app) if package else None
    command = _generic_command(project, package, output_folder=output_folder)
    cancel_args = ['--cancel-file', str(cancel_file)] if cancel_file else []
    if package:
        from local_source_prepare import _path_has_link_component
        if _path_has_link_component(output_folder):
            raise ValueError('Kuyruk çıktı yolu bağlantı içeremez')
        test_command = _generic_command(project, False)
        test_command[-1] = '--test-only'
        test_progress = (lambda percent, text: progress(percent // 2, text)) if progress else None
        lines = _execute(test_command + ['--preflight-build', *cancel_args], runner, test_progress, False)
        if cancel_file and cancel_file.exists():
            raise InterruptedError('Kuyruk işlemi iptal edildi')
        if project['source_type'] == 'github':
            match = next((match for line in lines if (match := re.fullmatch(
                r'GitHub commit doğrulandı: ([0-9a-fA-F]{40})', line.strip()))), None)
            if match is None:
                raise RuntimeError('Kuyruk testinde GitHub kaynak commit’i doğrulanamadı')
            expected_commit = match[1].lower()
            command += ['--expected-commit', expected_commit]
        output_folder.mkdir(parents=True, exist_ok=True)
    build_progress = (lambda percent, text: progress(20 + percent * 4 // 5, text)) if package and progress else progress
    lines = _execute(command + cancel_args, runner, build_progress, package)
    if not package and on_source is not None:
        line = next((line for line in reversed(lines) if line.startswith('SOURCE_INSPECTED=')), None)
        if not line:
            raise ValueError('Kuyruk kaynak inceleme sonucu bulunamadı')
        on_source(job['id'], json.loads(line.split('=', 1)[1]))
    if package:
        artifact, receipt = _verified_output(lines, output_folder)
        if expected_commit and receipt.get('github_commit') != expected_commit:
            raise ValueError('Kuyruk paketinin kaynak commit’i test edilen commit ile eşleşmiyor')
        if on_source is not None:
            on_source(job['id'], {'technology': receipt.get('technology'),
                                  'sha256': receipt.get('source_sha256'),
                                  'commit': receipt.get('github_commit')})
        if on_artifacts is not None:
            on_artifacts(job['id'], [artifact])
    return True


def _verified_output(lines, folder):
    from generic_exe import verified_result_receipt
    from local_source_prepare import _path_has_link_component

    # The common builder emits its final verified output after its subprocesses.
    line = next((line for line in reversed(lines) if line.startswith('FINAL_OUTPUT_VERIFIED=')), None)
    if not line:
        raise ValueError('Kuyruk paketinin doğrulanmış teslim kaydı bulunamadı')
    result = json.loads(line.split('=', 1)[1])
    path = Path(result['artifact'])
    if _path_has_link_component(path) or not path.resolve().is_relative_to(folder.resolve()):
        raise ValueError('Kuyruk paketi seçilen çıktı klasörünün dışında')
    artifact, receipt = verified_result_receipt(result)
    if receipt.get('tests_passed') is not True:
        raise ValueError('Kuyruk paketinin başarılı test kanıtı bulunamadı')
    return artifact, receipt


def _execute(command, runner, progress, package):
    from frozen_cli import adapt_child_command

    if getattr(sys, 'frozen', False):
        command = adapt_child_command(command, frozen=True, executable=sys.executable, root=ROOT)
    else:
        command = [command[0], '-u', *command[1:]]
    options = dict(cwd=str(ROOT), text=True, encoding='utf-8', errors='replace',
                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    lines = []

    def consume(stream):
        for line in stream:
            if line.startswith(('GitHub commit doğrulandı: ', 'FINAL_OUTPUT_VERIFIED=', 'SOURCE_INSPECTED=')):
                lines.append(line.rstrip())
            milestone = progress_event(line, package)
            if milestone and progress:
                progress(*milestone)

    if runner is not None or progress is None:
        result = (runner or subprocess.run)(command, capture_output=True, **options)
        consume((getattr(result, 'stdout', '') or '').splitlines())
        code = result.returncode
    else:
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              bufsize=1, **options) as proc:
            consume(proc.stdout)
            code = proc.wait()
    if code == 130:
        raise InterruptedError('Kuyruk işlemi iptal edildi')
    if code != 0:
        raise RuntimeError(f'Genel işlem hattı başarısız (çıkış kodu {code})')
    return lines

def registered_operations(progress=None, on_artifacts=None, *, cancellation=None, on_source=None):
    return {name: (lambda job, stage: local_callback(
        job, stage,
        progress=(lambda percent, detail: progress(job['id'], percent, detail)) if progress else None,
        on_artifacts=on_artifacts, on_source=on_source,
        cancel_file=cancellation(job['id']) if cancellation else None)) for name in OPERATIONS}
