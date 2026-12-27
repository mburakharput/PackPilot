"""Fail-safe, local PR stall diagnostics and comparison trace coverage."""
import threading
import time
from pathlib import Path

from github_source_sync import plan
from local_github_pr import changes, _reject_linked_path
from pr_freeze_diagnostics import StallMonitor


def test_monitor_captures_python_stacks_after_real_stall(tmp_path, monkeypatch):
    monkeypatch.setattr('pr_freeze_diagnostics.diagnostic_folder', lambda: tmp_path)
    monitor = StallMonitor('test-gui', threshold=.05, interval=.01, cooldown=.1).start()
    monitor.beat('test-operation')
    deadline = time.monotonic() + 2
    try:
        while time.monotonic() < deadline and not monitor.path.exists():
            time.sleep(.015)
    finally:
        monitor.stop()
    assert monitor.path.exists()
    content = monitor.path.read_text(encoding='utf-8')
    assert 'test-operation' in content
    assert 'test_monitor_captures_python_stacks_after_real_stall' in content


def test_monitor_heartbeat_suppresses_false_alarms(tmp_path, monkeypatch):
    monkeypatch.setattr('pr_freeze_diagnostics.diagnostic_folder', lambda: tmp_path)
    monitor = StallMonitor('test-healthy', threshold=.1, interval=.01).start()
    try:
        for _ in range(5):
            monitor.beat('healthy')
            time.sleep(.014)
    finally:
        monitor.stop()
    assert not monitor.path.exists()


def test_changes_trace_reports_real_filename_and_keeps_results(tmp_path):
    snapshot = tmp_path / 'local'; clone = tmp_path / 'remote'
    snapshot.mkdir(); clone.mkdir()
    (snapshot / 'a.txt').write_text('changed')
    (clone / 'a.txt').write_text('original')
    (snapshot / 'b.txt').write_text('same')
    (clone / 'b.txt').write_text('same')
    traced = []
    result = changes(snapshot, clone, trace=lambda i,n,f: traced.append((i,n,f)))
    assert [x.as_posix() for x in result] == ['a.txt']
    assert traced == [(1,2,'a.txt'),(2,2,'b.txt')]


def test_sync_trace_reports_real_filename_without_changing_plan(tmp_path):
    snapshot = tmp_path / 'local'; clone = tmp_path / 'remote'
    snapshot.mkdir(); clone.mkdir()
    (snapshot / 'a.txt').write_text('new')
    traced = []
    result = plan(snapshot, clone, [], reject_link=_reject_linked_path,
                  trace=lambda i,n,f: traced.append((i,n,f)))
    assert result['added'] == ['a.txt']
    assert traced == [(1,1,'a.txt')]
