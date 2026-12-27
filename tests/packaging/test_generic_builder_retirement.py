"""Regression checks for removal of ParaNoya-specific build execution."""
import inspect
from pathlib import Path
import pytest
import paketleyici
import generic_exe
from common_local_build import _registered_generic_plan
from project_registry import save_project


def test_removed_paranoya_builder_is_not_shipped():
    assert not Path(paketleyici.__file__).with_name('paranoya_build.py').exists()
    assert 'paranoya_build' not in inspect.getsource(paketleyici)


def test_legacy_paranoya_command_fails_before_build():
    with pytest.raises(ValueError, match='özel derlemesi kaldırıldı'):
        paketleyici.paranoya(Path('.'), package=True)


def test_extension_builder_has_no_dependency_on_special_builder():
    source = inspect.getsource(generic_exe.extension_build)
    assert 'from paketleyici' not in source
    assert 'version_pattern.fullmatch(version)' in source


def test_registered_paranoya_uses_same_generic_builder_as_other_app(tmp_path):
    registry = tmp_path / 'projects.json'
    src = tmp_path / 'src'; src.mkdir()
    (src / 'pyproject.toml').write_text('[project]\nname="demo"\n', encoding='utf-8')
    (src / 'one.spec').write_text('spec', encoding='utf-8')
    commands = []
    for app in ('paranoya', 'other'):
        save_project(registry, {'id':app, 'name':app, 'repository':'owner/'+app, 'kind':'windows'})
        commands.append(_registered_generic_plan(src, app, '1.0.0', tmp_path / 'output', registry=registry))
    for command in commands:
        assert command[1].endswith('generic_exe.py')
        assert '--authorized' in command
        assert 'paketleyici.py' not in command
