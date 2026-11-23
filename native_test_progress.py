"""Read-only normalization of a project's own file-by-file test runner output.

Never starts tests, infers a pass, or estimates completion from wall clock time.
The existing runner remains the authority for success and exit codes.
"""
import json
import re
from pathlib import PurePath

_START = re.compile(r'^\[(\d+)/(\d+)\]\s+%?\d{0,3}\s+([^\s]+\.py)\s*$')
_RESULT = re.compile(r'^\s*(GEÇTİ|GECTI|PASSED|BAŞARISIZ|BASARISIZ|FAILED|HATA|ERROR)\s*:\s*([^|]+\.py)\s*(?:\||$)', re.IGNORECASE)
_TEST_COUNT = re.compile(r'(?:^|\|)\s*test\s*=\s*(\d+)\b', re.IGNORECASE)
_LAST_TEST = re.compile(r'(?:^|\|)\s*son_test\s*=\s*(.+?)(?:\s*\||$)', re.IGNORECASE)


class NativeFileTestProgress:
    def __init__(self):
        self.total = None
        self.active_index = None
        self.active_file = None
        self.finished = set()
        self.passed = set()
        self.failed = set()
        self.executed_tests = 0
        self.last_test = ''

    def accept(self, line):
        text = str(line).strip()
        start = _START.fullmatch(text)
        if start:
            index, total, filename = int(start[1]), int(start[2]), start[3]
            if not (0 < index <= total <= 100000):
                return None
            if self.total is not None and self.total != total:
                return None
            self.total = total
            self.active_index = index
            self.active_file = filename
            return self._event()
        match = _RESULT.match(text)
        if not match or self.total is None or self.active_index is None:
            return None
        status, filename = match[1].replace('İ', 'I').casefold(), match[2].strip()
        if filename != self.active_file:
            return None
        index = self.active_index
        if index in self.finished:
            return None
        self.finished.add(index)
        if status in ('geçti', 'gecti', 'passed'):
            self.passed.add(index)
        else:
            self.failed.add(index)
        test_match = _TEST_COUNT.search(text)
        if test_match:
            self.executed_tests += int(test_match[1])
        last_match = _LAST_TEST.search(text)
        if last_match:
            self.last_test = last_match[1][:240]
        return self._event()

    def _event(self):
        return {
            'phase': 'project-tests', 'completed': len(self.finished),
            'total': self.total, 'unit': 'files',
            'work_offset': .15, 'work_share': .70,
            'passed_files': len(self.passed), 'failed_files': len(self.failed),
            'executed_tests': self.executed_tests,
            'current_file': self.active_file,
            'last_test': self.last_test,
        }


def progress_line(event):
    return 'PACKAGING_PROGRESS=' + json.dumps(event, ensure_ascii=True)
