"""Build PackPilot's application payload for the common Windows installer."""

import argparse
from pathlib import Path
import shutil
from subprocess import CalledProcessError
import sys
import tempfile
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
import sys as _pp_boot_sys
from pathlib import Path as _pp_boot_Path
_pp_boot_root = str(_pp_boot_Path(__file__).resolve().parents[1])
if _pp_boot_root not in _pp_boot_sys.path:
    _pp_boot_sys.path.insert(0, _pp_boot_root)
from src._paths import ensure_paths as _ensure_pp_paths
_ensure_pp_paths()

sys.path.insert(0, str(ROOT))
if (ROOT / 'packpilot_core' / 'modules').is_dir():
    sys.path.insert(0, str(ROOT / 'packpilot_core' / 'modules'))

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
    from packpilot_core.adapters.self_source import is_packpilot_runtime_source
    if not is_packpilot_runtime_source(ROOT):
        parser.error('PackPilot runtime source layout is incomplete.')
    metadata = identity(ROOT, 'PackPilot', args.version)
    options = SimpleNamespace(name=metadata['name'], version=args.version,
                              publisher=metadata['publisher'], delivery_identity=metadata,
                              icon=None, window=True, cancel_file=None, use_installed_dependencies=True)
    with tempfile.TemporaryDirectory(prefix='.packpilot-build-', dir=ROOT.parent) as directory:
        try:
            executable, _ = python_build(options, Path(directory), ROOT, ROOT / 'src' / 'packaging' / 'frozen_bootstrap.py', payload_only=True)
        except CalledProcessError as error:
            raise SystemExit(f'PackPilot derlemesi başarısız (kod {error.returncode}). '
                             f'Python: {sys.executable}. İlk hatayı yukarıdaki günlükte kontrol edin.') from None
        if executable.name != 'PackPilot.exe' or not (executable.parent / '_internal').is_dir():
            raise SystemExit('PackPilot klasör derlemesinin EXE veya _internal içeriği eksik.')
        # Preserve PyInstaller's one-folder layout. Copying just PackPilot.exe
        # loses Qt DLLs, Python libraries and bundled resources.
        shutil.copytree(executable.parent, dist)
        if not (dist / 'PackPilot.exe').is_file():
            raise SystemExit('PackPilot.exe derleme çıktısında bulunamadı.')
    print(f'PackPilot {args.version}: {dist} (tüm çalışma zamanı klasörü)')


if __name__ == '__main__':
    main()
