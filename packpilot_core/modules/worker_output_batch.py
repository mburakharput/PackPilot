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


class BoundedLineQueue:
    """Bounded FIFO with lossless producer backpressure and GUI drain metrics."""
    def __init__(self, notify, *, capacity=2048):
        import threading
        from collections import deque
        if capacity < 1:
            raise ValueError('Queue capacity must be positive')
        self.notify = notify
        self.capacity = capacity
        self._items = deque()
        self._condition = threading.Condition()
        self._notified = False
        self.high_watermark = 0
        self.processed = 0

    def put(self, line):
        notify = False
        with self._condition:
            while len(self._items) >= self.capacity:
                self._condition.wait(timeout=0.1)
            was_empty = not self._items
            self._items.append(str(line))
            self.high_watermark = max(self.high_watermark, len(self._items))
            if was_empty and not self._notified:
                self._notified = True
                notify = True
        if notify:
            self.notify(None)

    def drain(self, *, max_items=100, budget_seconds=0.008, clock=time.monotonic):
        started = clock()
        result = []
        with self._condition:
            while self._items and len(result) < max_items:
                result.append(self._items.popleft())
                if result and clock() - started >= budget_seconds:
                    break
            self.processed += len(result)
            if not self._items:
                self._notified = False
            self._condition.notify_all()
        return result

    def __len__(self):
        with self._condition:
            return len(self._items)
