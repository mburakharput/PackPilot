"""Automatic local evidence must be attributable to a newly generated package."""
from pathlib import Path
from types import SimpleNamespace
import queue_local_runner as local
from common_operation_queue import OperationQueue
from operation_history import OperationHistory


def test_new_package_automatically_attaches_to_completed_job(monkeypatch, tmp_path):
    out = tmp_path / 'output'
    out.mkdir()
    (out / 'existing.exe').write_bytes(b'old')
    monkeypatch.setattr(local, 'default_output', lambda app: out)
    def runner(command, **kwargs):
        (out / 'new.exe').write_bytes(b'new installer')
        return SimpleNamespace(returncode=0, stdout='')
    paths = {}
    q = OperationQueue(tmp_path / 'jobs.json')
    jid = q.submit('rundows', 'local-test-package', ['source-check-and-local-package'])
    callbacks = {'local-test-package': lambda job, stage: local.local_callback(
        job, stage, runner=runner, on_artifacts=lambda j, files: paths.update({j: files}))}
    q.run_next(callbacks)
    assert q.list()[0]['status'] == 'completed'
    assert [p.name for p in paths[jid]] == ['new.exe']
    history = OperationHistory(q.path)
    for path in paths[jid]:
        history.record_file(jid, path)
    assert history.evidence(jid)[0]['scope'] == 'sha256-only-not-signature-or-publication'


def test_failed_package_has_no_automatic_evidence(monkeypatch, tmp_path):
    out = tmp_path / 'output'
    out.mkdir()
    monkeypatch.setattr(local, 'default_output', lambda app: out)
    observed = []
    def fail(command, **kw):
        (out / 'incomplete.exe').write_bytes(b'bad')
        return SimpleNamespace(returncode=2, stdout='')
    try:
        local.local_callback({'id': 'job', 'app': 'rundows', 'operation': 'local-test-package'},
                             'source-check-and-local-package', runner=fail,
                             on_artifacts=lambda *x: observed.append(x))
    except RuntimeError:
        pass
    else:
        assert False, 'Nonzero process result must fail'
    assert observed == []


def test_unchanged_and_symlink_outputs_are_not_evidence(tmp_path):
    out = tmp_path / 'out'
    out.mkdir()
    (out / 'old.zip').write_bytes(b'old')
    before = local._package_snapshot(out)
    (out / 'not-an-installer.txt').write_bytes(b'new')
    assert local._new_package_files(out, before) == []
    try:
        (out / 'new.zip').symlink_to(out / 'old.zip')
    except OSError as exc:
        if getattr(exc, 'winerror', None) == 1314:
            import pytest
            pytest.skip('Windows link privilege unavailable; link rejection requires a supported host')
        raise
    assert local._new_package_files(out, before) == []
