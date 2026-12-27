"""User-facing description of the last *observed* active work item.

All labels are derived from actual worker events, never timers or guessed steps.
The full raw evidence stays in the detailed operation journal.
"""
import json
import re
from pathlib import PurePath

_NATIVE = re.compile(r'^\[\d+/\d+\]\s*(?:%\d+\s*)?(?P<file>test_[^\s]+\.py)\s*$', re.I)
_STAGE = re.compile(r'^\[(?P<index>\d+)(?:/\d+)?\]\s+(?P<title>.+)$')



def _pytest_case(line):
    """Parse pytest node ids in linear time, even for arbitrary Git diff output.

    PR previews can contain very long, unmatched ``test_`` fragments.  The
    previous unanchored regex retried a greedy path expression at each offset,
    starving the Qt GUI thread.  Only parse short lines with a node-id marker.
    """
    if '::' not in line or 'test_' not in line or len(line) > 8192:
        return None
    before, _, after = line.partition('::')
    if not after:
        return None
    candidate = before.split()[-1] if before.split() else ''
    filename = candidate.rsplit('/', 1)[-1].rsplit('\\', 1)[-1]
    if not (filename.lower().startswith('test_') and filename.lower().endswith('.py')):
        return None
    case = after.split()[0] if after.split() else ''
    if not case:
        return None
    return filename, case

def _short(text, limit=115):
    value = ' '.join(str(text).split())
    return value[:limit - 1] + '…' if len(value) > limit else value


def observed_work(message):
    """Return a useful, safe short status or None for unrelated/raw lines."""
    line = str(message).strip()
    native = _NATIVE.match(line)
    if native:
        return 'Test dosyası çalışıyor: ' + _short(native.group('file'), 75)
    match = _STAGE.match(line)
    if match:
        return _short(match.group('title'))
    if line.startswith('PROJECT_TEST_CONTEXT='):
        try:
            payload = json.loads(line.partition('=')[2])
            index, total = int(payload['command_index']), int(payload['command_count'])
            if 1 <= index <= total:
                return f'Test komutu {index}/{total} çalışıyor'
        except (KeyError, TypeError, ValueError, OverflowError):
            pass
    if line.startswith('Test komutu ') or line.startswith('Etkin test aşaması:'):
        return _short(line)
    native = _NATIVE.match(line)
    if native:
        return 'Test dosyası çalışıyor: ' + _short(native.group('file'), 75)
    case = _pytest_case(line)
    if case:
        return _short(f'Test çalışıyor: {case[0]} · {case[1]}', 115)
    if line.startswith('PACKAGING_PROGRESS='):
        try:
            payload = json.loads(line.partition('=')[2])
            phase, done, total = payload.get('phase'), payload.get('completed'), payload.get('total')
            if phase == 'source-copy' and isinstance(done, int) and isinstance(total, int) and total > 0:
                files, count = payload.get('files_completed'), payload.get('files_total')
                if isinstance(files, int) and isinstance(count, int) and count > 0:
                    return f'Kaynak kopyalanıyor: {files}/{count} dosya'
                return f'Kaynak kopyalanıyor: {done}/{total} bayt'
            if phase == 'project-tests':
                current = payload.get('current_file') or payload.get('last_test')
                if isinstance(current, str) and current.strip():
                    return 'Test ilerlemesi: ' + _short(current, 90)
            if phase == 'cleanup':
                return 'Geçici çalışma alanı temizleniyor'
        except (TypeError, ValueError):
            pass
    status_lines = {
        'Kaynak dosyalarının SHA-256 değerleri hesaplanıyor.': 'Kaynak dosyalarının SHA-256 özeti hesaplanıyor',
        'Kopyalama sırasında özgün kaynağın değişmediği kontrol ediliyor.': 'Kaynağın değişmediği doğrulanıyor',
        'Çalışma kopyasının SHA-256 değerleri doğrulanıyor.': 'Çalışma kopyasının SHA-256 özeti doğrulanıyor',
    }
    return status_lines.get(line)


def source_test_stage(message):
    """Return an explicitly observed stage for the two-stage test-only flow."""
    match = _STAGE.match(str(message).strip())
    if match:
        number = int(match.group('index'))
        return number if number in (1, 2) else None
    return None


def is_test_execution_event(message):
    """Recognize actual test runner activity without treating source work as tests."""
    line = str(message).strip()
    return (line.startswith(('PROJECT_TESTS_STARTED=', 'PROJECT_TEST_CONTEXT=',
                             'Test komutu ', 'Etkin test aşaması:'))
            or _NATIVE.match(line) is not None or _pytest_case(line) is not None
            or ('PACKAGING_PROGRESS=' in line and '"phase": "project-tests"' in line))
