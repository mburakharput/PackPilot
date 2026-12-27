"""Local private wheels/sdists must survive the verified source copy."""
import hashlib
import io
import json
import tarfile
import zipfile
from pathlib import Path

from local_source_prepare import copy_project, _file_manifest


def test_verified_local_archive_in_dist_survives_copy(tmp_path):
    source = tmp_path / 'source'
    (source / 'dist').mkdir(parents=True)
    (source / 'requirements.txt').write_text('demo-private==1.0+custom.1\n')
    archive = source / 'dist' / 'demo-private-1.0+custom.1.tar.gz'
    with tarfile.open(archive, 'w:gz') as tar:
        body = b'[build-system]\nrequires=["setuptools"]\n'
        info = tarfile.TarInfo('demo-private/pyproject.toml')
        info.size = len(body)
        tar.addfile(info, io.BytesIO(body))
    (source / 'dist' / 'unrelated-build.exe').write_bytes(b'excluded')
    (source / 'packpilot-test-wheels.json').write_text(json.dumps({
        'schema': 1, 'packages': [{'name': 'demo-private', 'version': '1.0+custom.1',
                                   'source': 'dist/' + archive.name,
                                   'sha256': hashlib.sha256(archive.read_bytes()).hexdigest()}]
    }))
    target = tmp_path / 'target'
    copy_project(source, target)
    assert (target / 'dist' / archive.name).read_bytes() == archive.read_bytes()
    assert not (target / 'dist' / 'unrelated-build.exe').exists()
    assert _file_manifest(source)[0] == _file_manifest(target)[0]


def test_unrelated_dist_is_not_copied(tmp_path):
    src = tmp_path / 'src'
    (src / 'dist').mkdir(parents=True)
    (src / 'dist' / 'unrelated.txt').write_text('not a project input')
    (src / 'requirements.txt').write_text('pytest\n')
    target = tmp_path / 'out'
    copy_project(src, target)
    assert not (target / 'dist').exists()


def test_required_wheel_in_dist_survives_copy(tmp_path):
    src = tmp_path / 'src'
    (src / 'dist').mkdir(parents=True)
    (src / 'requirements.txt').write_text('testpkg==1.2+private.1\n')
    wheel = src / 'dist' / 'testpkg-1.2+private.1-py3-none-any.whl'
    with zipfile.ZipFile(wheel, 'w') as zipf:
        zipf.writestr('testpkg-1.2+private.1.dist-info/METADATA',
                      'Metadata-Version: 2.1\nName: testpkg\nVersion: 1.2+private.1\n')
        zipf.writestr('testpkg-1.2+private.1.dist-info/WHEEL', 'Wheel-Version: 1.0\nTag: py3-none-any\n')
        zipf.writestr('testpkg-1.2+private.1.dist-info/RECORD','')
    target = tmp_path / 'target'
    copy_project(src, target)
    assert (target / 'dist' / wheel.name).read_bytes() == wheel.read_bytes()
