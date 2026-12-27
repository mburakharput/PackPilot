"""Lossless-log presentation and bounded, evidence-based build error extraction.

Raw logs are kept by the caller. This module only filters the *view* and
identifies diagnostics actually present in process output.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from pathlib import Path

# TypeScript/ESLint, MSBuild, Python traceback, GCC/Clang, Java javac.
_TS = re.compile(r'^(?P<path>[^\r\n]+?\.(?:tsx?|jsx?))\((?P<line>\d+),(?P<column>\d+)\):\s*error\s+(?P<code>TS\d+):\s*(?P<message>.+)$', re.I)
_MSBUILD = re.compile(r'^(?P<path>[^\r\n]+?)\((?P<line>\d+)(?:,(?P<column>\d+))?\):\s*(?:fatal\s+)?error\s+(?P<code>[A-Z]+\d+):\s*(?P<message>.+)$', re.I)
_UNIX = re.compile(r'^(?P<path>(?:[A-Za-z]:)?[^\r\n]+?):(?P<line>\d+)(?::(?P<column>\d+))?:\s*(?:fatal\s+)?error:\s*(?P<message>.+)$', re.I)
_PYTHON = re.compile(r'^\s*File\s+"(?P<path>[^"]+)",\s+line\s+(?P<line>\d+)(?:,.*)?$')
_JAVA = re.compile(r'^(?P<path>[^\r\n]+?\.java):(?P<line>\d+):\s*error:\s*(?P<message>.+)$', re.I)
_ERROR_CODE = re.compile(r'\b(?:WinError\s*\d+|(?:TS|CS|MSB|NU|NETSDK|C)\d{3,6}|E[A-Z]{2,}\d*)\b', re.I)
_FAILURE = re.compile(r'\b(?:error|failed|failure|fatal|traceback|exception|başarısız|hata|bulunamadı|doğrulanamadı)\b', re.I)
_UNHELPFUL = ('PACKAGING_PROGRESS=', 'SOURCE_RESOURCE_AUDIT=', 'PROJECT_IDENTITY=',
              'PROJECT_TOOL_CHECK=', 'SOURCE_MANIFEST=', 'SOURCE_FILE_PROGRESS=')
_HIGHLIGHT = ('[', 'Başlatılıyor:', 'Algılanan teknoloji:', 'Test komutu ',
              'Kaynak dosyaları', 'Çalışma kopyası', 'Paket dosyası:',
              'WORKSPACE_CLEANUP=', 'FINAL_OUTPUT_VERIFIED=', 'PROJECT_TESTS_',
              'PROJECT_TECHNOLOGY=', 'PACKAGING_TECHNOLOGY=',
              'SOURCE_PR_PLAN=', 'SOURCE_PR_PREVIEW=',
              'TASLAK PR OLUŞTURULDU:', 'BİRLEŞTİRME TAMAMLANDI:', 'PR_İŞLEM_SONUCU=',
              'İşlem sonucu:', 'Hata (kod', 'Sonraki adım:', 'PAKET_HATASI=',
              'İşlemin durma nedeni:', 'GitHub commit doğrulandı:')


@dataclass(frozen=True)
class Diagnostic:
    path: str
    line: int | None
    column: int | None
    code: str
    message: str


def _parse_line(text: str) -> Diagnostic | None:
    for pattern in (_TS, _MSBUILD, _JAVA, _UNIX):
        match = pattern.match(text.strip())
        if match:
            data = match.groupdict()
            return Diagnostic(data['path'].strip(), int(data['line']),
                              int(data['column']) if data.get('column') else None,
                              data.get('code') or 'Derleme hatası', data['message'].strip())
    return None


def build_diagnostic(lines: list[str] | tuple[str, ...]) -> Diagnostic | None:
    """Prefer the first precise compile error; avoid generic wrapper tracebacks."""
    history = list(lines)
    for item in history:
        diagnostic = _parse_line(str(item))
        if diagnostic:
            return diagnostic
    # Python: traceback names the failing source just before exception detail.
    trace_start = next((i for i, item in enumerate(history)
                        if 'Traceback (most recent call last)' in item), None)
    if trace_start is not None:
        frame = None
        for item in history[trace_start + 1:]:
            match = _PYTHON.match(item)
            if match:
                frame = match
            elif frame and re.match(r'^\w+(?:\.\w+)*(?:Error|Exception):\s*', item):
                code, _, message = item.partition(':')
                return Diagnostic(frame['path'], int(frame['line']), None, code, message.strip())
    return None


def diagnostic_summary(lines: list[str] | tuple[str, ...]) -> str | None:
    item = build_diagnostic(lines)
    if item is None:
        return None
    filename = item.path.replace('\\', '/').split('/')[-1]
    position = f'{filename}:{item.line}' if item.line else filename
    if item.column:
        position += f':{item.column}'
    # Keep full path too, so same-named files are not ambiguous.
    detail = f'Hata konumu: {item.path} · Satır {item.line}'
    if item.column:
        detail += f', sütun {item.column}'
    detail += f'\nHata kodu: {item.code}\nHata açıklaması: {item.message}'
    if item.code.upper().startswith('TS'):
        detail += '\nAçıklama: TypeScript, kaynak kod ile tanımlı türlerin uyuşmadığını bildiriyor.'
    return detail


def journal_visible(line: str, view: str = 'important') -> bool:
    """Filter visual noise only. Never modify raw evidence or invent events."""
    if view == 'all':
        return True
    value = str(line).strip()
    if not value:
        return False
    if view == 'errors':
        return bool(_parse_line(value) or _FAILURE.search(value) or
                    value.startswith(('PAKET_HATASI=', 'WORKSPACE_CLEANUP_DETAIL=')))
    if value.startswith(_UNHELPFUL):
        return False
    if value.startswith('PACKAGING_PROGRESS='):
        return False
    if _parse_line(value) or _FAILURE.search(value):
        return True
    if value.startswith(_HIGHLIGHT):
        return True
    if value.startswith(('npm warn', 'npm notice', '  File "', '  at ')):
        return False
    # Keep low-volume human-readable milestones, hide numeric per-file updates.
    if re.search(r'\b(?:files_completed|files_total|completed.*total)\b', value):
        return False
    return True


def visible_log(lines, view: str = 'important') -> str:
    displayed = [str(line) for line in lines if journal_visible(str(line), view)]
    if displayed:
        return '\n'.join(displayed)
    return ('Henüz hata kaydı yok.' if view == 'errors' else
            'Henüz görüntülenecek önemli olay yok.')
