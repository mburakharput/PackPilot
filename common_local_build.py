"""Local reviewed build commands. No signing, Actions or publication."""
import subprocess
import sys
from pathlib import Path
from common_build_adapter import inspect


def plan(source, app, version, output):
    from common_release_layout import layout
    layout(app, version)
    if not inspect(source, app)['build_enabled']:
        raise ValueError('Derleme tarifi eksik veya doğrulanmamış')
    if app == 'ogretmen-asistani':
        from application_profiles import build_command
        return build_command(app, source, version)
    command = [sys.executable, str(Path(__file__).with_name('paketleyici.py')), '--app', app,
               '--source', str(source), '--expected-version', version, '--package']
    if app in ('izrota', 'e-okul-yardimcisi'):
        command += ['--output', str(output)]
    return command


def execute(source, app, version, output, *, authorized=False, runner=None):
    if not authorized:
        raise ValueError('Yerel derleme yetkisi gerekli')
    command = plan(source, app, version, output)
    result = (runner or subprocess.run)(command, cwd=str(source), check=False)
    if result.returncode:
        raise RuntimeError('Yerel derleme başarısız')
    return result
