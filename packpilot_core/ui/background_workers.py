"""Background Qt workers and signal carriers extracted from main.py.

Keeps long-running packaging, GitHub login/status, repository listing, and
source inspection off the PySide6 GUI event loop.
"""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import threading

from PySide6.QtCore import QObject, QThread, Signal, Slot

from github_device_login import (
    DeviceLoginError,
    await_device_login,
    begin_device_login,
    register_with_cli,
)
from github_account import connection_status

ROOT = Path(__file__).resolve().parents[2]


class _ExternalSignCancelled(Exception):
    """User dismissed a preflight dialog; no signature was attempted."""


class _ExternalSignPreflightFailed(Exception):
    """User-visible input or evidence check failed before signing."""


class CallableTaskWorker(QThread):
    """Run a callable away from Qt's GUI thread and return its result safely."""
    completed = Signal(object, object, object)  # caller context, result, error

    def __init__(self, task, *, context=None, parent=None):
        super().__init__(parent)
        self.task = task
        self.context = context

    @Slot()
    def run(self):
        try:
            result = self.task()
            self.completed.emit(self.context, result, None)
        except Exception as exc:
            self.completed.emit(self.context, None, exc)


class PackageWorker(QObject):
    line = Signal(str)
    lines = Signal(object)  # Batched output: one Qt event for many verified raw lines.
    completed = Signal(int)

    def __init__(self, command):
        super().__init__()
        self.command = command
        self.cancel_requested = threading.Event()
        self.force_requested = threading.Event()
        self._process = None
        self.cancel_file = None
        self.extra_env = {}
        self.control = None
        self.measure_workload = False
        self.batch_output = False  # Opt in from the real GUI; keep worker API compatible.
        from worker_output_batch import BoundedLineQueue
        self.output_queue = BoundedLineQueue(self.lines.emit, capacity=2048)

    def request_cancel(self):
        """Cooperative request; never kill a running build automatically."""
        self.cancel_requested.set()
        if self.control is not None:
            try:
                self.control.request('cancel')
            except (OSError, ValueError) as exc:
                self.line.emit('İşlem kontrol iptali yazılamadı; mevcut iptal yolu kullanılacak: ' + str(exc))
        if self.cancel_file is not None:
            self.cancel_file.parent.mkdir(parents=True, exist_ok=True)
            self.cancel_file.touch(exist_ok=True)
        # Read-only tools do not have a cooperative cancel-file protocol.
        if self.cancel_file is None:
            # Never block Qt's event loop while taskkill waits for descendants.
            threading.Thread(target=self.force_stop, daemon=True).start()

    def force_stop(self):
        """Explicitly approved termination of OUR child process tree only."""
        self.force_requested.set()
        self.cancel_requested.set()
        process = self._process
        if process is None or process.poll() is not None:
            return
        from process_tree import force_stop_owned_tree
        force_stop_owned_tree(process)

    @Slot()
    def run(self):
        try:
            if self.cancel_requested.is_set():
                self.completed.emit(130)
                return
            if self.measure_workload:
                from overall_progress import plan_workload
                self.line.emit('PACKAGING_WORKLOAD=' + json.dumps(plan_workload(self.command)))
            if self.cancel_requested.is_set():
                self.completed.emit(130)
                return
            from worker_launch_plan import prepare_worker_launch
            child_command, child_env, options = prepare_worker_launch(
                self.command, self.extra_env, root=ROOT,
                frozen=getattr(sys, 'frozen', False), executable=sys.executable)
            process = subprocess.Popen(
                child_command, cwd=str(ROOT), env=child_env,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding='utf-8', errors='replace', bufsize=1, **options)
            self._process = process
            # A force request may have happened before Popen returned.
            if self.force_requested.is_set():
                self.force_stop()
            if self.batch_output:
                for message in process.stdout:
                    self.output_queue.put(message.rstrip('\n'))
            else:
                for message in process.stdout:
                    self.line.emit(message.rstrip('\n'))
            result = process.wait()
            self.completed.emit(130 if self.cancel_requested.is_set() else result)
        except Exception as exc:
            message = f'HATA: {exc}'
            if self.batch_output:
                self.output_queue.put(message)
            else:
                self.line.emit(message)
            self.completed.emit(1)


class GitHubLoginWorker(QObject):
    code_ready = Signal(str, str)
    finished = Signal(bool, str)

    def __init__(self, client_id):
        super().__init__()
        self.client_id = client_id
        self.cancel_event = threading.Event()

    @Slot()
    def run(self):
        try:
            session = begin_device_login(self.client_id)
            self.code_ready.emit(session['code'], session['uri'])
            token = await_device_login(session, cancelled=self.cancel_event.is_set)
            register_with_cli(token)
            self.finished.emit(True, 'GitHub bağlantısı tamamlandı.')
        except DeviceLoginError as exc:
            self.finished.emit(False, str(exc))
        except Exception:
            self.finished.emit(False, 'GitHub giriş işlemi tamamlanamadı.')


class GitHubCheckWorker(QObject):
    """Perform gh authentication/network checks off Qt's GUI event loop."""
    finished = Signal(dict)

    @Slot()
    def run(self):
        try:
            self.finished.emit(connection_status())
        except Exception:
            # Do not disclose tokens or GitHub CLI stderr in UI/logs.
            self.finished.emit({'connected': False, 'account': None,
                                'message': 'GitHub bağlantısı kontrol edilemedi.'})


class ReleaseRepositoryListWorker(QThread):
    """List authorized GitHub repositories without blocking the Qt GUI."""
    completed = Signal(object, str)

    def run(self):
        from github_project_catalog import available_repositories
        try:
            self.completed.emit(available_repositories(), '')
        except (ValueError, OSError) as exc:
            self.completed.emit([], str(exc))
        except Exception:
            self.completed.emit([], 'GitHub depo listesi okunamadı')


class _ProjectInspectionSignals(QObject):
    catalog_completed = Signal(object, str)
    """Deliver read-only source inspection to the Qt GUI thread."""
    completed = Signal(int, object, object, object)
    version_hint = Signal(int, str, object, str)
