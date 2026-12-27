from pathlib import Path
import pytest
from output_paths import create_output_directory


def test_create_new_output_directory(tmp_path):
    target = create_output_directory(tmp_path, 'Yeni-Ciktilar')
    assert target.is_dir()
    assert target == (tmp_path / 'Yeni-Ciktilar').resolve()


def test_existing_target_not_reused(tmp_path):
    (tmp_path / 'Mevcut').mkdir()
    with pytest.raises(FileExistsError):
        create_output_directory(tmp_path, 'Mevcut')


@pytest.mark.parametrize('name', ['..', '.', '', 'a/b', 'a\\b', 'CON', 'nul.txt', 'foo.', 'foo ', 'a:b', 'a?b'])
def test_bad_names_not_created(tmp_path, name):
    with pytest.raises(ValueError):
        create_output_directory(tmp_path, name)


def test_symbolic_parent_refused(tmp_path):
    parent = tmp_path / 'real'
    parent.mkdir()
    link = tmp_path / 'link'
    try:
        link.symlink_to(parent, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip('Symbolic links unavailable')
    with pytest.raises(ValueError):
        create_output_directory(link, 'new')
    assert not (parent / 'new').exists()
