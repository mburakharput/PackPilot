"""Compare direct pytest and PackPilot's owned/streamed test transport.

This is an opt-in diagnostic, not a project test recipe or publishing gate.
It runs three sequential, identical pytest commands and preserves JUnit timings.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

TEST_OPTIONS = {
    '1': (Path('tests/test_dual_studio_1.py'),),
    '2': (Path('tests/test_dual_studio_2.py'),),
    'both': (Path('tests/test_dual_studio_1.py'), Path('tests/test_dual_studio_2.py')),
}

IGNORE_DIRS = {'.git', '.venv', 'venv', 'node_modules', '__pycache__',
               '.pytest_cache', '.mypy_cache', '.ruff_cache', 'build', 'dist'}


def validate_source(value: str, files: tuple[Path, ...]) -> Path:
    # Windows Explorer's Copy as path wraps paths in double quotes.
    cleaned = value.strip().strip('\"').strip("'").strip()
    source = Path(cleaned).expanduser().resolve(strict=True)
    if not source.is_dir():
        raise ValueError(f'MediaSist kaynak klasörü bulunamadı: {source}')
    for test_file in files:
        if not (source / test_file).is_file():
            raise ValueError(f'MediaSist kaynak klasöründe {test_file} bulunamadı: {source}')
        if (source / test_file).is_symlink():
            raise ValueError(f'Test dosyası sembolik bağlantı olamaz: {test_file}')
    return source


def controlled_env(source: Path, original: dict[str, str]) -> dict[str, str]:
    # All three runs receive the same import strategy, adjusted to each root.
    # Do not silently force headless Qt: preserve normal user's Windows settings.
    env = dict(original)
    env.pop('PILOTAGE_CONTROL_FILE', None)
    env.pop('PILOTAGE_CONTROL_TOKEN', None)
    env['PYTHONUNBUFFERED'] = '1'
    env['PYTHONPATH'] = os.pathsep.join(
        [str(source), str(source / 'tests'), str(source / 'update_tests')]
        + ([original['PYTHONPATH']] if original.get('PYTHONPATH') else []))
    return env


def junit_cases(report: Path) -> list[dict]:
    if not report.is_file():
        return []
    tree = ET.parse(report)
    results = []
    for case in tree.iter('testcase'):
        outcome = 'passed'
        for kind in ('failure', 'error', 'skipped'):
            if case.find(kind) is not None:
                outcome = kind
                break
        results.append({'name': f"{case.get('classname', '')}::{case.get('name', '')}",
                        'seconds': float(case.get('time', '0')),
                        'outcome': outcome})
    return results


def copy_source(source: Path, target: Path) -> int:
    """Avoid source traversal and copying development environments/build outputs."""
    count = 0
    for current, dirs, files in os.walk(source, followlinks=False):
        curr = Path(current)
        relative = curr.relative_to(source)
        dirs[:] = [d for d in dirs if d not in IGNORE_DIRS]
        for d in dirs:
            if (curr / d).is_symlink():
                raise ValueError(f'Kaynak bağlantılı klasör içeriyor: {relative / d}')
        destination = target / relative
        destination.mkdir(parents=True, exist_ok=True)
        for name in files:
            item = curr / name
            if item.is_symlink():
                raise ValueError(f'Kaynak bağlantılı dosya içeriyor: {relative / name}')
            if item.is_file():
                shutil.copy2(item, destination / name)
                count += 1
    return count


def run_one(label: str, root: Path, out: Path, *, managed: bool,
            packpilot_root: Path, python: str, files: tuple[Path, ...]) -> dict:
    log = out / f'{label}.log'
    xml = out / f'{label}.xml'
    argv = [python, '-m', 'pytest', '-v', '--maxfail=1', '--durations=0',
            f'--junitxml={xml}', *(f.as_posix() for f in files)]
    env = controlled_env(root, os.environ)
    start = time.monotonic()
    print(f'\n[{label}] {"PackPilot süreç yöneticisi" if managed else "Doğrudan pytest"} · {root}', flush=True)
    outcome = None
    with log.open('w', encoding='utf-8') as writer:
        def forward(line):
            line = str(line).rstrip('\r\n')
            writer.write(line + '\n')
            writer.flush()
            if (' PASSED' in line or ' FAILED' in line or ' ERROR' in line
                    or ' SKIPPED' in line or 'short test summary' in line
                    or 'passed in ' in line or 'failed in ' in line):
                print('  ' + line[:180], flush=True)
        if managed:
            # Real project test transport: owned process tree + streamed output.
            # It is deliberately not profile_test_cli.execute(), which would
            # collect and run the whole suite (not just the selected file).
            sys.path.insert(0, str(packpilot_root))
            from shared_test_execution import run_project_test
            result = run_project_test(argv, source=root, child_env=env,
                                      timeout=None, on_line=forward)
            outcome = result.returncode
        else:
            process = subprocess.Popen(argv, cwd=root, env=env, stdout=subprocess.PIPE,
                                       stderr=subprocess.STDOUT, text=True,
                                       encoding='utf-8', errors='replace', bufsize=1)
            try:
                assert process.stdout is not None
                for line in process.stdout:
                    forward(line)
                outcome = process.wait()
            except KeyboardInterrupt:
                process.terminate()
                try:
                    process.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                raise
    seconds = round(time.monotonic() - start, 3)
    cases = junit_cases(xml)
    result = {'label': label, 'method': 'packpilot-managed' if managed else 'direct',
              'source': 'snapshot' if root != Path(sys.argv[0]).parent else str(root),
              'elapsed_seconds': seconds, 'exit_code': outcome,
              'collected_cases': len(cases), 'cases': cases,
              'log_file': log.name, 'junit_file': xml.name}
    print(f'[{label}] {seconds:.1f} sn · {len(cases)} test · çıkış kodu {outcome}', flush=True)
    return result


def make_summary(data: dict, dest: Path):
    experiments = data['experiments']
    names = {'A': 'Orijinal kaynak / doğrudan pytest',
             'B': 'Geçici kopya / doğrudan pytest',
             'C': 'Geçici kopya / PackPilot yönetilen süreç'}
    rows = ['# PackPilot test performansı karşılaştırması', '',
            f"Tarih: {data['date']}", f"Python: {data['python']}",
            f"Test dosyaları: {', '.join('`' + f + '`' for f in data['test_files'])}", '',
            '| Deneme | Süre | Test | Çıkış kodu |',
            '|---|---:|---:|---:|']
    for e in experiments:
        rows.append(f"| {e['label']} — {names[e['label']]} | {e['elapsed_seconds']:.1f} sn | {e['collected_cases']} | {e['exit_code']} |")
    if (len(experiments) == 3 and all(x['exit_code'] == 0 for x in experiments)
            and all({c['name'] for c in x['cases']} == {c['name'] for c in experiments[0]['cases']}
                    for x in experiments)):
        a, b, c = (x['elapsed_seconds'] for x in experiments)
        rows += ['', f'- Geçici kopya / orijinal: **{b / max(a, 0.001):.2f}×**',
                 f'- PackPilot yönetilen süreç / aynı kopyada doğrudan: **{c / max(b, 0.001):.2f}×**']
    else:
        rows += ['', '**Uyarı:** Denemelerden biri başarısız oldu veya tamamlanmadı. Süreler tek başına performans sonucu sayılmamalı.']
    rows += ['', '## Test başına süreler (JUnit)', '',
             '| Test | A (sn) | B (sn) | C (sn) |', '|---|---:|---:|---:|']
    lookup = {e['label']: {c['name']: c for c in e['cases']} for e in experiments}
    all_names = sorted(set().union(*(set(x) for x in lookup.values()))) if lookup else []
    for name in all_names:
        measures = [lookup.get(k, {}).get(name, {}).get('seconds') for k in ('A', 'B', 'C')]
        rows.append('| ' + name.replace('|', '\\|') + ' | ' + ' | '.join(
            '—' if v is None else f'{v:.2f}' for v in measures) + ' |')
    rows += ['', 'Not: C, PackPilot’un gerçek `run_project_test` süreç/çıktı taşıma yolunu ölçer.',
             'Tam masaüstü arayüzünün canlı günlük yeniden çizim maliyeti bu denemeye dahil değildir.',
             'Üç koşul aynı Python yorumlayıcısı ve pytest parametreleriyle sırayla çalıştırılır.',
             'Her denemenin ayrıntılı `.log` ve `.xml` dosyaları saklanır.']
    (dest / 'RAPOR.md').write_text('\n'.join(rows) + '\n', encoding='utf-8')
    (dest / 'sonuc.json').write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description='MediaSist Dual Studio test performansı tanılama')
    parser.add_argument('--source', required=True, help='MediaSist kök kaynak klasörü')
    parser.add_argument('--output', required=True, help='Rapor klasörü')
    parser.add_argument('--packpilot-root', default=str(Path(__file__).resolve().parent))
    parser.add_argument('--selection', choices=tuple(TEST_OPTIONS), default='1',
                        help='1: ilk dosya, 2: ikinci dosya, both: ikisi de')
    args = parser.parse_args()
    files = TEST_OPTIONS[args.selection]
    source = validate_source(args.source, files)
    packpilot_root = Path(args.packpilot_root).resolve(strict=True)
    output = Path(args.output).expanduser().resolve()
    if source == output or output.is_relative_to(source):
        raise ValueError('Rapor klasörü MediaSist kaynak klasörünün içine yazılamaz')
    output.mkdir(parents=True, exist_ok=True)
    result = {'date': dt.datetime.now().astimezone().isoformat(),
              'python': sys.executable, 'original_source': str(source),
              'test_files': [f.as_posix() for f in files], 'selection': args.selection, 'experiments': []}
    with tempfile.TemporaryDirectory(prefix='packpilot-test-diagnose-') as temp:
        snapshot = Path(temp) / 'source'
        count = copy_source(source, snapshot)
        print(f'Geçici kaynak kopyası: {count} dosya · {snapshot}', flush=True)
        for label, root, managed in (('A', source, False), ('B', snapshot, False), ('C', snapshot, True)):
            trial = run_one(label, root, output, managed=managed,
                            packpilot_root=packpilot_root, python=sys.executable, files=files)
            result['experiments'].append(trial)
            make_summary(result, output)
            expected = 10 * len(files)
            if trial['exit_code'] != 0 or trial['collected_cases'] != expected:
                print(f'UYARI: {label} denemesi: beklenen {expected}, çalıştırılan '
                      f"{trial['collected_cases']} test; çıkış kodu {trial['exit_code']}. "
                      'Karşılaştırma durduruldu.', flush=True)
                break
            if label != 'A':
                reference = {c['name'] for c in result['experiments'][0]['cases']}
                observed = {c['name'] for c in trial['cases']}
                if reference != observed:
                    print(f'UYARI: {label} denemesinde test kimlikleri A ile aynı değil.', flush=True)
                    break
    make_summary(result, output)
    print('\nRAPOR: ' + str(output / 'RAPOR.md'), flush=True)
    return 0 if (len(result['experiments']) == 3 and all(
        x['exit_code'] == 0 and x['collected_cases'] == 10 * len(files) for x in result['experiments'])
        and all({c['name'] for c in x['cases']} == {c['name'] for c in result['experiments'][0]['cases']}
                for x in result['experiments'])) else 1


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print('\nTanılama iptal edildi.', file=sys.stderr)
        raise SystemExit(130)
