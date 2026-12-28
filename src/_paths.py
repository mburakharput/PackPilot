"""Centralized sys.path registration for PackPilot modular subpackages."""
from pathlib import Path
import os
import sys

ROOT = Path(__file__).resolve().parents[1]
SUBPACKAGES = ("ui", "runner", "release", "github", "signing", "packaging")


def ensure_paths() -> list[str]:
    paths = [
        str(ROOT),
        str(ROOT / "packpilot_core"),
        str(ROOT / "packpilot_core" / "modules"),
        *(str(ROOT / "src" / g) for g in SUBPACKAGES),
    ]
    for p in reversed(paths):
        if p not in sys.path:
            sys.path.insert(0, p)
    existing = [p for p in os.environ.get("PYTHONPATH", "").split(os.pathsep) if p]
    os.environ["PYTHONPATH"] = os.pathsep.join(dict.fromkeys([*paths, *existing]))
    return paths
