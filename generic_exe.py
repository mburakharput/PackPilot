"""Compatibility entry point for the modular Windows builder."""
import sys
from src._paths import ensure_paths

ensure_paths()
from src.packaging import generic_exe as _builder

if __name__ == '__main__':
    raise SystemExit(_builder.main())
sys.modules[__name__] = _builder
