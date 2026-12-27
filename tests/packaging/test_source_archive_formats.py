import shutil
import subprocess
import tarfile

import pytest

from generic_exe import preview_project_type, unpack_project
from source_candidates import discover_candidates


@pytest.mark.parametrize('format', ['tar.gz', '7z'])
def test_archive_source_is_detected_and_unpacked(tmp_path, format):
    tool = shutil.which('tar')
    if tool is None:
        pytest.skip('Windows archive reader unavailable')
    source = tmp_path / 'source'
    source.mkdir()
    entry = source / 'main.py'
    entry.write_text('print("example")', encoding='utf-8')
    archive = tmp_path / ('project.' + format)
    if format == 'tar.gz':
        with tarfile.open(archive, 'w:gz') as output:
            output.add(entry, arcname='project/main.py')
    else:
        result = subprocess.run([tool, '--format=7zip', '-cf', str(archive),
                                 '-C', str(source), 'main.py'], capture_output=True, text=True)
        if result.returncode and 'Invalid archive format' in result.stderr:
            pytest.skip('Installed tar cannot create 7z test fixtures')
        result.check_returncode()
    assert discover_candidates(archive)['python_entries'] == ['main.py']
    assert preview_project_type(archive) == 'python'
    work = tmp_path / 'work'
    work.mkdir()
    extracted = unpack_project(archive, work)
    assert (extracted / 'main.py').read_bytes() == entry.read_bytes()


def test_archive_link_is_rejected(tmp_path):
    if shutil.which('tar') is None:
        pytest.skip('Windows archive reader unavailable')
    archive = tmp_path / 'linked.tar'
    with tarfile.open(archive, 'w') as output:
        link = tarfile.TarInfo('linked.py')
        link.type = tarfile.SYMTYPE
        link.linkname = '../outside.py'
        output.addfile(link)
    work = tmp_path / 'work'
    work.mkdir()
    with pytest.raises(ValueError, match='bağlantı'):
        unpack_project(archive, work)
