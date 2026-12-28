"""Build a read-only technology/architecture acceptance status matrix."""
import json
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root), str(root / 'packpilot_core' / 'modules')]

from packpilot_core.services.acceptance_registry import build_capability_matrix


def main():
    info_path = root / 'metadata' / 'PACKAGE_INFO.json'
    if not info_path.is_file():
        info_path = root / 'PACKAGE_INFO.json'
    info = json.loads(info_path.read_text(encoding='utf-8-sig'))
    report = build_capability_matrix(root, source_revision=info['development_revision'])
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
