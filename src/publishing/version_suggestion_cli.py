"""Child command for the GUI: print the next stable version for one application."""
import sys as _pp_sys
from pathlib import Path as _pp_Path

_pp_root = str(_pp_Path(__file__).resolve().parents[2])
if _pp_root not in _pp_sys.path:
    _pp_sys.path.insert(0, _pp_root)
from src._paths import ensure_paths as _ensure_pp_paths
_ensure_pp_paths()
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path:
    _pp_sys.path.insert(0, _pp_mod)

from version_suggestion import suggest


def main(argv):
    if len(argv) != 2 or argv[1] not in {'patch', 'minor', 'major'}:
        print('Kullanım: version_suggestion_cli.py <uygulama-kimliği> <patch|minor|major>', file=_pp_sys.stderr)
        return 2
    print('VERSION_SUGGESTION=' + suggest(argv[0], increment=argv[1]))
    return 0


if __name__ == '__main__':
    raise SystemExit(main(_pp_sys.argv[1:]))
