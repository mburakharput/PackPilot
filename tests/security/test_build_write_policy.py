"""One common output policy across recognized build technologies."""
import pytest
from pathlib import Path
from local_source_prepare import _file_manifest
from generic_job_evidence import recheck_inputs
from build_write_policy import declared_output_roots, is_declared_output

@pytest.mark.parametrize('technology,marker,root', [
    ('python', 'pyproject.toml', 'dist'),
    ('node', 'package.json', 'dist'),
    ('electron', 'package.json', 'out'),
    ('dotnet', 'Demo.csproj', 'bin'),
    ('java', 'pom.xml', 'target'),
    ('cpp', 'CMakeLists.txt', 'build'),
    ('source-windows-setup', 'desktop/Kapcatch.spec', 'desktop/dist'),
])
def test_declared_generated_outputs_only(tmp_path, technology, marker, root):
    source = tmp_path / 'app'
    source.mkdir()
    manifest = source / marker
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text('source')
    (source / 'src').mkdir(exist_ok=True)
    (source / 'src' / 'main.py').write_text('original')
    files, _ = _file_manifest(source)
    context = {'source': source, 'files': files, 'technology': technology}
    output = source / root / 'result.bin'
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(b'generated')
    recheck_inputs(context)
    (source / 'src' / 'new_build_output').mkdir(exist_ok=True)
    (source / 'src' / 'new_build_output' / 'evil.py').write_text('unexpected')
    with pytest.raises(ValueError, match='beklenmeyen'):
        recheck_inputs(context)

@pytest.mark.parametrize('technology', ['python', 'node', 'dotnet', 'java', 'cpp', 'source-windows-setup'])
def test_existing_inputs_immutable_even_in_output_roots(tmp_path, technology):
    source = tmp_path / 'app'
    (source / 'assets').mkdir(parents=True)
    (source / 'assets' / 'retained.txt').write_text('old')
    (source / 'main.py').write_text('old')
    files, _ = _file_manifest(source)
    context = {'source': source, 'files': files, 'technology': technology}
    (source / 'assets' / 'retained.txt').write_text('modified')
    with pytest.raises(ValueError, match='retained.txt'):
        recheck_inputs(context)

def test_unrecognized_subproject_does_not_gain_output_rights(tmp_path):
    src = tmp_path / 'project'; (src / 'src').mkdir(parents=True)
    (src / 'package.json').write_text('{}')
    files, _ = _file_manifest(src)
    roots = declared_output_roots(files, 'node')
    assert is_declared_output('dist/main.js', roots)
    assert not is_declared_output('src/dist/main.js', roots)
    assert not is_declared_output('../dist/evil', roots)
    assert not is_declared_output('src\\dist\\evil', roots)


def test_nested_build_directory_without_manifest_is_denied(tmp_path):
    source = tmp_path / 'app'; (source / 'src' / 'build').mkdir(parents=True)
    (source / 'package.json').write_text('{}')
    (source / 'src' / 'build' / 'evil.txt').write_text('unexpected')
    files, _ = _file_manifest(source)
    with pytest.raises(ValueError, match='Tanımsız derleme çıktı dizini'):
        recheck_inputs({'source':source,'files':files,'technology':'node'})


def test_python_release_package_is_immutable_input_and_not_an_output_root(tmp_path):
    from local_source_prepare import copy_project
    source = tmp_path / 'project'
    package = source / 'src' / 'release'
    package.mkdir(parents=True)
    (package.parent / '__init__.py').write_text('')
    (package / '__init__.py').write_text('')
    (package / 'actions.py').write_text('VALUE = 1')
    (package.parent / 'setup.py').write_text('# source marker')
    (package / '.env').write_text('PRIVATE=fixture')
    (source / 'release').mkdir()
    (source / 'release' / 'old.exe').write_bytes(b'generated')
    destination = tmp_path / 'snapshot'
    copy_project(source, destination)
    files, _ = _file_manifest(destination)
    assert files == _file_manifest(source)[0]
    assert 'src/release/actions.py' in files
    assert not (destination / 'src/release/.env').exists()
    assert not (destination / 'release').exists()
    context = {'source': destination, 'files': files, 'technology': 'source-windows-setup'}
    roots = declared_output_roots(files, context['technology'])
    assert not is_declared_output('src/release/new.py', roots)
    recheck_inputs(context)
    (destination / 'src/release/new.py').write_text('VALUE = 3')
    with pytest.raises(ValueError, match='beklenmeyen'):
        recheck_inputs(context)
    (destination / 'src/release/new.py').unlink()
    (destination / 'src/release/actions.py').write_text('VALUE = 2')
    with pytest.raises(ValueError, match='src/release/actions.py'):
        recheck_inputs(context)


def test_unmarked_nested_release_remains_excluded(tmp_path):
    from local_source_prepare import copy_project
    source = tmp_path / 'project'
    output = source / 'src' / 'release'
    output.mkdir(parents=True)
    (source / 'src/__init__.py').write_text('')
    (output / 'build.exe').write_bytes(b'generated')
    (source / 'main.py').write_text('print(1)')
    dest = tmp_path / 'snapshot'
    copy_project(source, dest)
    assert not (dest / 'src/release').exists()
