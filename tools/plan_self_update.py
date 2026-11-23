"""Read-only PackPilot self-update decision preview (no build or install)."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from self_update_planner import plan_self_update


def main(argv=None):
    parser = argparse.ArgumentParser(description='PackPilot eski/yeni kurulum karşılaştırması')
    parser.add_argument('--installed', type=Path, required=True, help='Önceki sürüm dosyalarının bağımsız kopyası')
    parser.add_argument('--target', type=Path, required=True, help='Yeni sürüm dosyalarının bağımsız kopyası')
    parser.add_argument('--output', type=Path, help='Salt okunur karar raporunu JSON olarak kaydet')
    args = parser.parse_args(argv)
    try:
        report = plan_self_update(args.installed, args.target)
        payload = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + '\n'
        if args.output:
            # Not signing evidence; no publication or installation authority.
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(payload, encoding='utf-8')
        print(payload, end='')
        return 0
    except (ValueError, OSError) as exc:
        print('Güvenli sürüm karşılaştırması başarısız: ' + str(exc), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
