"""Measure real pytest collection and terminal outcomes in streamed verbose output.

No elapsed-time estimates, no acceptance authority: exit status belongs to runner.
"""
import re

COLLECTED = re.compile(r'(?:collected\s+(\d+)\s+items?|=+\s*collected\s+(\d+)\s+items?)', re.I)
RESULT = re.compile(r'^(?P<node>\S+::\S+|\S+\.py)\s+(?P<result>PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS)\b', re.I)

class PytestStreamProgress:
    def __init__(self):
        self.total = None
        self.outcomes = {}
        self.native_seen = False

    def accept(self, line):
        text = str(line).strip()
        if text.startswith('PACKAGING_PROGRESS='):
            self.native_seen = True
            return None
        if self.native_seen:
            return None
        found = COLLECTED.search(text)
        if found:
            self.total = int(found.group(1) or found.group(2))
            self.outcomes.clear()
        else:
            found = RESULT.match(text)
            if not found or self.total is None:
                return None
            node = found['node']
            self.outcomes.setdefault(node, found['result'].lower())
        if self.total is None or len(self.outcomes) > self.total:
            return None
        values = self.outcomes.values()
        return {'phase': 'project-tests', 'completed': len(self.outcomes),
                'total': self.total, 'unit': 'tests',
                'passed': sum(v == 'passed' for v in values),
                'failed': sum(v in ('failed', 'error') for v in values),
                'skipped': sum(v in ('skipped', 'xfail') for v in values),
                'last_test': next(reversed(self.outcomes), '')}
