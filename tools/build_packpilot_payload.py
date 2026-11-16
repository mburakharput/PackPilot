"""Build PackPilot's application payload for the common Windows installer."""

import argparse
from pathlib import Path
import shutil
from subprocess import CalledProcessError
import sys
import tempfile
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from generic_exe import python_build
from generic_windows_setup import valid_version
from local_source_prepare import _path_has_link_component
from packaging_contract import identity


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version', required=True)
    args = parser.parse_args(argv)
    if sys.platform != 'win32' or not valid_version(args.version):
        parser.error('Windows ve geçerli bir hedef sürüm gerekli.')
    dist = ROOT / 'dist'
    if dist.exists() or _path_has_link_component(dist):
        parser.error('Derleme için yeni bir dist klasörü gerekli.')
    metadata = identity(ROOT, 'PackPilot', args.version)
    options = SimpleNamespace(name=metadata['name'], version=args.version,
                              publisher=metadata['publisher'], delivery_identity=metadata,
                              icon=None, window=True, cancel_file=None, use_installed_dependencies=True)
    with tempfile.TemporaryDirectory(prefix='.packpilot-build-', dir=ROOT.parent) as directory:
        try:
            executable, _ = python_build(options, Path(directory), ROOT, ROOT / 'main.py', payload_only=True)
        except CalledProcessError as error:
            raise SystemExit(f'PackPilot derlemesi başarısız (kod {error.returncode}). '
                             f'Python: {sys.executable}. İlk hatayı yukarıdaki günlükte kontrol edin.') from None
        dist.mkdir()
        with executable.open('rb') as source, (dist / 'PackPilot.exe').open('xb') as target:
            shutil.copyfileobj(source, target)
    print(f'PackPilot {args.version}: {dist / "PackPilot.exe"}')


if __name__ == '__main__':
    main()
