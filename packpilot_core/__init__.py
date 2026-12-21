"""PackPilot core: Qt-independent policies and domain contracts."""
import sys as _sys
from pathlib import Path as _Path

_root = str(_Path(__file__).resolve().parents[1])
if _root not in _sys.path:
    _sys.path.insert(0, _root)
try:
    from src._paths import ensure_paths as _ensure_paths
    _ensure_paths()
except ImportError:
    pass
