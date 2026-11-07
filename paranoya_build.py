"""Local ParaNoya candidate builder. Never publishes or signs."""
import re
import sys
import subprocess
import tempfile
from pathlib import Path

VERSION = re.compile(r'#define\s+AppVersion\s+"(\d+\.\d+\.\d+(?:\.\d+)?)"')
REQUIRED = ('requirements-build.txt', 'ailefinans.py', 'ParaNoya.spec', 'installer/ParaNoya.iss', 'verify_windows_icons.py')


def plan(source, expected_version=None, *, windows=None, compiler=None, setup_script="installer/ParaNoya.iss"):
    source = Path(source).resolve()
    if windows is None:
        windows = sys.platform == 'win32'
    if not windows:
        raise RuntimeError('ParaNoya paketlemesi Windows gerektirir')
    for name in REQUIRED:
        file = source / name
        if not file.is_file() or not file.resolve().is_relative_to(source):
            raise ValueError('Eksik/güvensiz kaynak dosyası: ' + name)
    raw = (source/'installer/ParaNoya.iss').read_text(encoding='utf-8-sig')
    match = VERSION.search(raw)
    if not match:
        raise ValueError('ParaNoya sürümü Inno Setup dosyasında bulunamadı')
    version = match.group(1)
    if expected_version and expected_version != version:
        raise ValueError('Sürüm uyuşmazlığı')
    if not compiler or not Path(compiler).is_file():
        raise ValueError('Inno Setup ISCC.exe yolu hazır değil')
    py = sys.executable
    return version, [
        ([py, '-m', 'unittest', 'discover', '-v'], 'Birim testleri'),
        ([py, '-m', 'PyInstaller', '--noconfirm', '--clean', 'ParaNoya.spec'], 'PyInstaller'),
        ([str(compiler), '/DAppVersion='+version, setup_script], 'Inno Setup'),
    ]


def run(source, expected_version=None, *, runner=None, compiler=None, emit=print, windows=None):
    source = Path(source).resolve()
    runner = runner or subprocess.run
    if compiler is None:
        import os
        possibilities = [Path(os.environ.get(k, 'C:/missing'))/'Inno Setup 6'/'ISCC.exe'
                         for k in ('ProgramFiles(x86)', 'ProgramFiles')]
        compiler = next((p for p in possibilities if p.is_file()), None)
    from setup_standard_overlay import apply_standard
    import uuid
    overlay_file = source / 'installer' / ('pm-standard-' + uuid.uuid4().hex + '.iss')
    try:
        apply_standard(source / 'installer' / 'ParaNoya.iss', overlay_file)
        version, steps = plan(source, expected_version, compiler=compiler,
                              setup_script=str(overlay_file.relative_to(source)), windows=windows)
        _execute_steps(source, steps, runner, emit)
    finally:
        overlay_file.unlink(missing_ok=True)
    emit('ParaNoya aday kurulum üretildi; kurulum/upgrade/imza/yayın ayrıca doğrulanmalı.')


def _execute_steps(source, steps, runner, emit):
    # Run startup smoke with a temporary output, not user data.
    with tempfile.TemporaryDirectory(prefix='paranoya-smoke-') as tmp:
        report = Path(tmp)/'smoke.json'
        steps.insert(1, ([sys.executable, 'ailefinans.py', '--smoke-test', str(report)], 'Açılış testi'))
        for cmd, label in steps:
            emit(label)
            result = runner(cmd, cwd=str(source), check=False)
            if result.returncode:
                raise RuntimeError(label + ' başarısız: ' + str(result.returncode))
            if label == 'Açılış testi' and not report.is_file():
                raise RuntimeError('Açılış testi raporu oluşturulmadı')

