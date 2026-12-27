"""Child command for the GUI: print the next stable version for one application."""
import sys as _pp_sys
from pathlib import Path as _pp_Path

_root = str(_pp_Path(__file__).resolve().parents[2])
if _root not in _pp_sys.path:
    _pp_sys.path.insert(0, _root)
from src._paths import ensure_paths
ensure_paths()

from version_suggestion import suggest


def main(argv):
    if len(argv) not in (2, 3) or argv[1] not in {'patch', 'minor', 'major'}:
        print('Kullanım: version_suggestion_cli.py <uygulama-kimliği> <patch|minor|major> [kaynak-sürümü]', file=_pp_sys.stderr)
        return 2
    fallback = argv[2] if len(argv) == 3 else None
    try:
        suggested = suggest(argv[0], increment=argv[1], fallback=fallback)
    except ValueError as exc:
        print(f'SÜRÜM_ÖNERİSİ_BİLGİ: {exc}', file=_pp_sys.stderr)
        return 1
    print('VERSION_SUGGESTION=' + suggested)
    return 0


if __name__ == '__main__':
    raise SystemExit(main(_pp_sys.argv[1:]))
