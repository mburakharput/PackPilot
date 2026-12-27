import hashlib
import zipfile
from pathlib import Path
import pytest
from runner_bundle import verify_runner_bundle, RunnerBundleError


def make_zip(tmp_path, entries):
    p = tmp_path / 'actions-runner-win-x64.zip'
    with zipfile.ZipFile(p, 'w') as z:
        for name in entries:
            z.writestr(name, 'mock')
    return p, hashlib.sha256(p.read_bytes()).hexdigest()


def test_valid_runner_bundle(tmp_path):
    p, sha = make_zip(tmp_path, ['config.cmd', 'run.cmd', 'bin/Runner.Listener.exe'])
    assert verify_runner_bundle(p, sha)['verified'] is True


def test_digest_mismatch(tmp_path):
    p, sha = make_zip(tmp_path, ['config.cmd', 'run.cmd'])
    with pytest.raises(RunnerBundleError, match='SHA-256'):
        verify_runner_bundle(p, '0' * 64 if sha != '0' * 64 else '1' * 64)


def test_missing_required_file(tmp_path):
    p, sha = make_zip(tmp_path, ['config.cmd'])
    with pytest.raises(RunnerBundleError, match='Eksik'):
        verify_runner_bundle(p, sha)


def test_zip_path_traversal(tmp_path):
    p, sha = make_zip(tmp_path, ['config.cmd', 'run.cmd', '../bad'])
    with pytest.raises(RunnerBundleError, match='güvensiz'):
        verify_runner_bundle(p, sha)


def test_zip_absolute_path(tmp_path):
    p, sha = make_zip(tmp_path, ['config.cmd', 'run.cmd', '/bad'])
    with pytest.raises(RunnerBundleError, match='güvensiz'):
        verify_runner_bundle(p, sha)


def test_invalid_digest_format(tmp_path):
    p, _ = make_zip(tmp_path, ['config.cmd', 'run.cmd'])
    with pytest.raises(RunnerBundleError, match='geçerli SHA'):
        verify_runner_bundle(p, 'xxx')
