"""Windows TEST builds using each project's existing entrypoint. No publishing."""
import json
import re
import subprocess
import sys
from pathlib import Path

SUPPORTED = {'mediasist', 'playlist-studio', 'kanalizasyon', 'mizansen'}
VERSION = re.compile(r'\d+\.\d+\.\d+(?:\.\d+)?\Z')


def plan(source: Path, app: str, expected_version=None):
    source = Path(source).resolve()
    if app not in SUPPORTED:
        raise ValueError('Desteklenmeyen Windows paketleme tarifi')
    if sys.platform != 'win32':
        raise RuntimeError('Windows derlemesi Windows bilgisayarda çalıştırılmalıdır')
    build = source / 'packaging' / 'build_windows.py'
    release = source / 'release-config.json'
    if not build.is_file() or not release.is_file():
        raise ValueError('Windows derleme tarifi veya sürüm yapılandırması eksik')
    if not build.resolve().is_relative_to(source) or not release.resolve().is_relative_to(source):
        raise ValueError('Kaynak klasörü dışındaki betik çalıştırılamaz')
    config = json.loads(release.read_text(encoding='utf-8-sig'))
    version = config.get('version')
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        raise ValueError('Geçersiz yayın sürümü')
    if expected_version and version != expected_version:
        raise ValueError(f'Sürüm uyuşmazlığı: {version} != {expected_version}')
    candidates = [source / 'tests', source / 'update_tests']
    suites = [x.name for x in candidates if x.is_dir() and x.resolve().is_relative_to(source)]
    if not suites:
        raise ValueError('Otomatik test klasörü bulunamadı. Test olmadan paketleme engellendi.')
    # The existing build script remains the sole canonical build entrypoint.
    return version, [([sys.executable, '-m', 'pytest', '-q', '--maxfail=1', *suites], 'Testler'),
                     ([sys.executable, str(build)], 'Mevcut Windows paketleyicisi')]


def build_test(source, app, expected_version=None, runner=None, emit=print):
    runner = runner or subprocess.run
    version, commands = plan(source, app, expected_version)
    for command, label in commands:
        emit(f'{app} {version}: {label}')
        result = runner(command, cwd=str(Path(source).resolve()), check=False)
        if result.returncode:
            raise RuntimeError(f'{label} başarısız; devam edilmiyor (kod {result.returncode})')
    emit('Yerel derleme tamamlandı. İmzalama, kurulum yükseltme testi ve yayın ayrıca gereklidir.')
