"""Structured 10-category Test Center orchestration and reporting service.

Never relaxes security assertions, never deletes failing tests, and never
synthesizes passing results for skipped or unexecuted suites.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from packpilot_core.storage import atomic_write_bytes, atomic_write_json

TEST_CATEGORIES: tuple[tuple[str, str], ...] = (
    ('smoke', 'Hızlı sağlık testleri'),
    ('unit', 'Birim testleri'),
    ('integration', 'Entegrasyon testleri'),
    ('security', 'Güvenlik testleri'),
    ('adapter', 'Teknoloji adaptörü testleri'),
    ('qt-ui', 'PySide6 arayüz testleri'),
    ('performance', 'Performans testleri'),
    ('recovery', 'Kurtarma testleri'),
    ('e2e-packaging', 'Uçtan uca paketleme testleri'),
    ('clean-windows-acceptance', 'Temiz Windows kabul testleri'),
)

ACCEPTANCE_CHAIN: tuple[str, ...] = (
    'Kaynak', 'Analiz', 'Test', 'Derleme', 'Paketleme',
    'İmza', 'Kurulum', 'Çalıştırma', 'Güncelleme', 'Kaldırma',
)


def classify_test_file(name: str) -> str:
    low = name.casefold()
    if any(k in low for k in ('security', 'signing', 'signature', 'hygiene', 'guard', 'permit', 'quarantine', 'secret')):
        return 'security'
    if any(k in low for k in ('recovery', 'resume', 'lock', 'lease', 'interrupt')):
        return 'recovery'
    if any(k in low for k in ('rust', 'electron', 'python', 'dotnet', 'portable', 'adapter', 'recipe', 'build_plan')):
        return 'adapter'
    if any(k in low for k in ('ui', 'gui', 'button', 'visual', 'chrome', 'navigation', 'panel', 'dialog', 'theme')):
        return 'qt-ui'
    if any(k in low for k in ('perf', 'responsiveness', 'freeze', 'stall')):
        return 'performance'
    if any(k in low for k in ('acceptance', 'install_test', 'windows_test')):
        return 'clean-windows-acceptance'
    if any(k in low for k in ('pipeline', 'e2e', 'delivery', 'workflow', 'release')):
        return 'e2e-packaging'
    if any(k in low for k in ('smoke', 'health', 'tool_check')):
        return 'smoke'
    if any(k in low for k in ('integration', 'contract', 'router', 'queue')):
        return 'integration'
    return 'unit'


def discover_categorized_tests(root: str | Path) -> dict[str, list[str]]:
    """Dynamically discover and categorize all pytest files under root/tests."""
    base = Path(root).expanduser().absolute()
    grouped: dict[str, list[str]] = {code: [] for code, _ in TEST_CATEGORIES}
    tests_dir = base / 'tests'
    if not tests_dir.is_dir() or tests_dir.is_symlink() or tests_dir.is_junction():
        return grouped
    for folder, dirs, files in tests_dir.walk():
        dirs[:] = sorted(d for d in dirs if not (folder / d).is_symlink()
                         and not (folder / d).is_junction())
        for filename in sorted(files):
            path = folder / filename
            if path.match('test_*.py') and not path.is_symlink() and path.is_file():
                grouped[classify_test_file(path.name)].append(path.relative_to(base).as_posix())
    return grouped


def build_rerun_failed_command(failed_nodeids: list[str], *, python_exe: str = 'python') -> list[str]:
    if not failed_nodeids:
        return []
    return [python_exe, '-m', 'pytest', '-q', *failed_nodeids]


def export_test_report(
    output_path: str | Path,
    *,
    passed: int,
    failed: int,
    skipped: int,
    duration_seconds: float,
    failed_details: list[dict[str, str]] = (),
    acceptance_status: dict[str, str] | None = None,
    fmt: str = 'json',
) -> Path:
    """Export test summary as JSON or Markdown report."""
    payload = {
        'schema': 1,
        'generated_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'total': int(passed) + int(failed) + int(skipped),
        'passed': int(passed),
        'failed': int(failed),
        'skipped': int(skipped),
        'duration_seconds': round(float(duration_seconds), 2),
        'failed_details': list(failed_details),
        'acceptance_chain': {
            step: (acceptance_status or {}).get(step, 'not_run')
            for step in ACCEPTANCE_CHAIN
        },
    }
    if fmt == 'markdown':
        lines = [
            '# PackPilot Test Merkezi Raporu',
            '',
            f'- Toplam: **{payload["total"]}**',
            f'- Geçen: **{payload["passed"]}**',
            f'- Başarısız: **{payload["failed"]}**',
            f'- Atlanan: **{payload["skipped"]}**',
            f'- Süre: **{payload["duration_seconds"]} sn**',
            '',
            '## Kabul Zinciri',
        ]
        for step, state in payload['acceptance_chain'].items():
            lines.append(f'- {step}: `{state}`')
        return atomic_write_bytes(output_path, ('\n'.join(lines) + '\n').encode('utf-8'))
    return atomic_write_json(output_path, payload)
