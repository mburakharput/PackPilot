import hashlib
import zipfile
import pytest
from runner_stage import inspect_runner_staging
from runner_bundle import RunnerBundleError


def bundle(tmp_path, names):
    file = tmp_path/'runner.zip'
    with zipfile.ZipFile(file, 'w') as archive:
        for name in names:
            archive.writestr(name, 'test-data')
    return file, hashlib.sha256(file.read_bytes()).hexdigest()


def test_temporary_validation_and_cleanup(tmp_path, monkeypatch):
    file, digest = bundle(tmp_path, ['config.cmd', 'run.cmd', 'bin/helper.dll'])
    monkeypatch.setattr('runner_stage.tempfile.tempdir', str(tmp_path))
    report = inspect_runner_staging(file, digest)
    assert report['temporary_files_cleaned'] is True
    assert report['registered'] is False
    assert not list(tmp_path.glob('paketleme-runner-check-*'))


def test_reject_bad_checksum_without_extract(tmp_path):
    file, _ = bundle(tmp_path, ['config.cmd', 'run.cmd'])
    with pytest.raises(RunnerBundleError, match='SHA-256'):
        inspect_runner_staging(file, 'f' * 64)
    assert not list(tmp_path.glob('paketleme-runner-check-*'))


def test_reject_unsafe_path(tmp_path):
    file, digest = bundle(tmp_path, ['config.cmd', 'run.cmd', '../escape'])
    with pytest.raises(RunnerBundleError, match='güvensiz'):
        inspect_runner_staging(file, digest)
    assert not (tmp_path / 'escape').exists()


def test_reject_missing_runner_components(tmp_path):
    file, digest = bundle(tmp_path, ['run.cmd'])
    with pytest.raises(RunnerBundleError, match='Eksik'):
        inspect_runner_staging(file, digest)
