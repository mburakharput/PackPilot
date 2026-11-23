"""Local-only diagnostics for GitHub source PR preview stalls.

No network upload; logs are written under the user's local application data.
The watchdog never calls QWidget methods from its background thread.
"""
from __future__ import annotations

import faulthandler
import os
from pathlib import Path
import threading
import time


def diagnostic_folder():
    local = os.environ.get('LOCALAPPDATA')
    root = Path(local) if local else Path.home() / '.package-pilotage'
    folder = root / 'PackPilot' / 'diagnostics'
    folder.mkdir(parents=True, exist_ok=True)
    return folder


class StallMonitor:
    """Monotonic heartbeat checked by a daemon; dumps Python stacks on delay."""

    def __init__(self, name, *, threshold=4.0, interval=0.3, cooldown=20.0):
        self.name = name
        self.threshold = threshold
        self.interval = interval
        self.cooldown = cooldown
        self._heartbeat = time.monotonic()
        self._activity = ''
        self._stop = threading.Event()
        self._thread = None
        self._last_dump = 0.0
        self.path = None

    def beat(self, activity=None):
        self._heartbeat = time.monotonic()
        if activity is not None:
            self._activity = str(activity)

    def start(self):
        if self._thread is not None:
            return self
        self.path = diagnostic_folder() / (self.name + '-' + time.strftime('%Y%m%d-%H%M%S') + '-' + str(os.getpid()) + '.log')
        self._stop.clear()
        self._thread = threading.Thread(target=self._watch, name='packpilot-' + self.name, daemon=True)
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()

    def _watch(self):
        while not self._stop.wait(self.interval):
            now = time.monotonic()
            age = now - self._heartbeat
            if age < self.threshold or now - self._last_dump < self.cooldown:
                continue
            self._last_dump = now
            try:
                # Open only for a stall. No growing file or background writes on normal runs.
                with self.path.open('a', encoding='utf-8') as stream:
                    stream.write('\n=== ' + self.name + ' STALL ' + time.strftime('%Y-%m-%d %H:%M:%S') +
                                 ' age=' + format(age, '.2f') + 's activity=' + self._activity + ' ===\n')
                    stream.flush()
                    faulthandler.dump_traceback(file=stream, all_threads=True)
            except OSError:
                # Diagnostics must never cause an operation failure.
                pass
