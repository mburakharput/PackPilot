"""Cross-technology output recovery never elevates a failed build to success."""
import json
import zipfile
from pathlib import Path

import pytest

from artifact_recovery import recover_directory, recover_planned_outputs


def test_node_candidate_directory_recovery(tmp_path):
    job = tmp_path/'job'; job.mkdir()
    output = tmp_path/'dist'; output.mkdir()
    (output/'index.html').write_text('<html>ok</html>', encoding='utf-8')
    saved = recover_directory(output, job, technology='node',
                              output_kind='web-build-candidate')
    with zipfile.ZipFile(saved) as archive:
        assert archive.read('index.html') == b'<html>ok</html>'
    evidence = json.loads((saved.parent/'recovery.json').read_text(encoding='utf-8'))
    assert evidence['technology'] == 'node'
    assert evidence['release_eligible'] is False and evidence['published'] is False
    with pytest.raises(ValueError):
        recover_directory(output, job, technology='node')


def test_invalid_candidate_does_not_create_evidence(tmp_path):
    job = tmp_path/'job'; job.mkdir()
    output = tmp_path/'dist'; output.mkdir()
    (output/'random.txt').write_text('not a node build')
    with pytest.raises(ValueError):
        recover_directory(output, job, technology='node')
    assert not (job/'failed-build-evidence').exists()


def test_generic_planned_node_output_is_preserved(tmp_path):
    job = tmp_path/'job'; job.mkdir()
    work = tmp_path/'work'; (work/'source'/'dist').mkdir(parents=True)
    (work/'source'/'dist'/'app.js').write_text('console.log(1)')
    saved = recover_planned_outputs(work, job, engine='npm',
                                    output_kind='web-build-candidate')
    assert saved.is_file()


def test_ambiguous_candidate_fails_closed(tmp_path):
    job = tmp_path/'job'; job.mkdir()
    work = tmp_path/'work'
    for name in ('out','dist'):
        folder = work/'source'/name; folder.mkdir(parents=True)
        (folder/'app.js').write_text('console.log(1)')
    with pytest.raises(ValueError, match='Tek ve doğrulanmış'):
        recover_planned_outputs(work, job, engine='npm',
                                output_kind='web-build-candidate')
    assert not (job/'failed-build-evidence').exists()


def test_symlink_is_rejected(tmp_path):
    job = tmp_path/'job'; job.mkdir()
    folder = tmp_path/'dist'; folder.mkdir()
    (folder/'app.js').write_text('console.log(1)')
    linked = tmp_path/'linked'; linked.symlink_to(folder, target_is_directory=True)
    with pytest.raises(ValueError):
        recover_directory(linked, job, technology='node')


def test_python_recovery_requires_real_pe_and_single_exe(tmp_path):
    job = tmp_path/'job'; job.mkdir()
    work = tmp_path/'work'; dist = work/'dist'; dist.mkdir(parents=True)
    (dist/'fake.exe').write_bytes(b'MZ')
    with pytest.raises((ValueError, OSError)):
        recover_planned_outputs(work, job, engine='PyInstaller',
                                output_kind='python-executable-candidate')
    assert not (job/'failed-build-evidence').exists()


def test_java_candidate_archive_folder_recovery(tmp_path):
    job = tmp_path/'job'; job.mkdir()
    work = tmp_path/'work'; out = work/'source'/'target'; out.mkdir(parents=True)
    with zipfile.ZipFile(out/'example.jar','w') as archive:
        archive.writestr('app/Main.class', b'\xca\xfe\xba\xbe')
    saved = recover_planned_outputs(work, job, engine='Maven',
                                    output_kind='java-package-candidate')
    with zipfile.ZipFile(saved) as archive:
        assert 'example.jar' in archive.namelist()


def test_nextjs_candidate_recovery_requires_build_id(tmp_path):
    job = tmp_path/'job'; job.mkdir()
    work = tmp_path/'work'; out = work/'source'/'.next'; out.mkdir(parents=True)
    (out/'BUILD_ID').write_text('next-build-id')
    saved = recover_planned_outputs(work, job, engine='npm',
                                    output_kind='web-build-candidate')
    with zipfile.ZipFile(saved) as archive:
        assert archive.read('BUILD_ID') == b'next-build-id'


def test_corrupted_java_archive_does_not_get_recovery(tmp_path):
    job = tmp_path/'job'; job.mkdir()
    work = tmp_path/'work'; out = work/'source'/'target'; out.mkdir(parents=True)
    (out/'example.jar').write_bytes(b'not jar')
    with pytest.raises(ValueError):
        recover_planned_outputs(work, job, engine='Maven',
                                output_kind='java-package-candidate')
    assert not (job/'failed-build-evidence').exists()
