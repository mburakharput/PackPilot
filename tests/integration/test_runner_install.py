import hashlib
import zipfile
from pathlib import Path

import pytest
from runner_install import install_verified_runner
from runner_bundle import RunnerBundleError


def bundle(tmp_path, extra=None):
    path = tmp_path / 'runner.zip'
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('config.cmd', '@echo off')
        z.writestr('run.cmd', '@echo off')
        z.writestr('bin/runner.txt', 'test')
        if extra:
            z.writestr(extra, 'wrong')
    return path, hashlib.sha256(path.read_bytes()).hexdigest()


def test_installs_to_new_directory_without_registering(tmp_path):
    archive, sha = bundle(tmp_path)
    target = tmp_path / 'installed-runner'
    result = install_verified_runner(archive, sha, target)
    assert (target / 'config.cmd').is_file()
    assert (target / 'bin/runner.txt').read_text() == 'test'
    assert result['registered'] is False
    assert result['executed'] is False
    assert not list(tmp_path.glob('.paketleme-runner-*'))


def test_existing_directory_never_overwritten(tmp_path):
    archive, sha = bundle(tmp_path)
    target = tmp_path / 'runner'
    target.mkdir()
    (target / 'keep.txt').write_text('original')
    with pytest.raises(RunnerBundleError):
        install_verified_runner(archive, sha, target)
    assert (target / 'keep.txt').read_text() == 'original'


def test_wrong_checksum_never_installs(tmp_path):
    archive, sha = bundle(tmp_path)
    target = tmp_path / 'runner'
    with pytest.raises(RunnerBundleError):
        install_verified_runner(archive, '0'*64, target)
    assert not target.exists()


def test_path_traversal_never_installs(tmp_path):
    archive, sha = bundle(tmp_path, '../outside.txt')
    target = tmp_path / 'runner'
    with pytest.raises(RunnerBundleError):
        install_verified_runner(archive, sha, target)
    assert not target.exists()
    assert not (tmp_path / 'outside.txt').exists()


def test_parent_missing_fails(tmp_path):
    archive, sha = bundle(tmp_path)
    with pytest.raises(RunnerBundleError):
        install_verified_runner(archive, sha, tmp_path/'missing'/'runner')
