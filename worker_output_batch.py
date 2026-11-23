"""Batch only cross-thread presentation delivery, never test execution or evidence.

A batch preserves every line and ordering. A line is never discarded to improve
performance. The worker drains before it emits the completion signal.
"""
import time


class LineBatcher:
    def __init__(self, emit, *, max_lines=64, max_delay=0.075, clock=time.monotonic):
        if max_lines < 1 or max_delay <= 0:
            raise ValueError('Invalid output batching limits')
        self.emit = emit
        self.max_lines = max_lines
        self.max_delay = max_delay
        self.clock = clock
        self.pending = []
        self.started = None

    def add(self, line):
        if not self.pending:
            self.started = self.clock()
        self.pending.append(str(line))
        if len(self.pending) >= self.max_lines or self.clock() - self.started >= self.max_delay:
            self.flush()

    def flush(self):
        if self.pending:
            batch, self.pending = self.pending, []
            self.started = None
            self.emit(batch)
