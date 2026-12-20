"""All user-registered apps share one guarded packaging command."""
import sys
import pytest
from common_local_build import _registered_generic_plan
from project_registry import save_project


def project(app, name):
    return {'id': app, 'name': name, 'repository': 'owner/' + app, 'kind': 'windows'}


def test_any_registered_python_app_uses_generic_builder(tmp_path):
    registry = tmp_path / 'projects.json'
    src = tmp_path / 'src'
    src.mkdir()
    (src / 'pyproject.toml').write_text('[project]\nname="demo"\n', encoding='utf-8')
    (src / 'main.spec').write_text('# build recipe', encoding='utf-8')
    for app, name in [('paranoya', 'ParaNoya'), ('other-app', 'Any App')]:
        save_project(registry, project(app, name))
        command = _registered_generic_plan(src, app, '1.2.3', tmp_path / 'out', registry=registry)
        assert command[0] == sys.executable
        assert command[1].endswith('generic_exe.py')
        assert '--authorized' in command and '--name' in command
        assert 'paketleyici.py' not in ' '.join(command)
        assert 'paranoya_build.py' not in ' '.join(command)


def test_registered_ambiguous_recipe_fails_closed(tmp_path):
    registry = tmp_path / 'projects.json'
    save_project(registry, project('sample-app', 'Sample'))
    (tmp_path / 'pyproject.toml').write_text('[project]', encoding='utf-8')
    (tmp_path / 'one.spec').write_text('', encoding='utf-8')
    (tmp_path / 'two.spec').write_text('', encoding='utf-8')
    with pytest.raises(ValueError, match='Genel derleme tarifi'):
        _registered_generic_plan(tmp_path, 'sample-app', '1.0.0', tmp_path / 'out', registry=registry)


def test_unregistered_app_has_no_generic_plan(tmp_path):
    assert _registered_generic_plan(tmp_path, 'not-registered', '1.0.0', tmp_path / 'out', registry=tmp_path / 'missing.json') is None


def test_public_plan_uses_registered_source_not_app_name(tmp_path, monkeypatch):
    from common_local_build import plan
    (tmp_path / 'pyproject.toml').write_text('[project]', encoding='utf-8')
    (tmp_path / 'main.spec').write_text('', encoding='utf-8')
    monkeypatch.setattr('project_registry.load', lambda _: [
        {**project('paranoya', 'Any Registered Project'), 'enabled': True}])
    command = plan(tmp_path, 'paranoya', '2.0.0', tmp_path / 'out')
    assert command[1].endswith('generic_exe.py')
    assert command[command.index('--name') + 1] == 'Any Registered Project'


def test_generic_local_execute_requires_explicit_authorization(tmp_path, monkeypatch):
    from common_local_build import execute
    called = []
    monkeypatch.setattr('project_registry.load', lambda _: [
        {**project('paranoya', 'Example'), 'enabled': True}])
    with pytest.raises(ValueError, match='yetkisi'):
        execute(tmp_path, 'paranoya', '1.0.0', tmp_path / 'out', runner=lambda *a, **k: called.append(a))
    assert called == []


def test_registered_recipe_precedes_legacy_recipe_with_same_id(tmp_path, monkeypatch):
    from common_build_adapter import _inspect_recipe
    (tmp_path / 'entry.py').write_text('print("ok")', encoding='utf-8')
    monkeypatch.setattr('project_registry.load', lambda _: [
        {**project('paranoya', 'Generic App'), 'enabled': True,
         'recipe': {'engine': 'python', 'entry': 'entry.py'}}])
    found, missing = _inspect_recipe(tmp_path, 'paranoya')
    assert found == ['entry.py'] and missing == []


def test_registered_legacy_name_does_not_inherit_legacy_build_permission(tmp_path, monkeypatch):
    from common_build_adapter import inspect
    monkeypatch.setattr('project_registry.load', lambda _: [
        {**project('e-okul-yardimcisi', 'Registered Extension'), 'enabled': True, 'recipe': {}}])
    (tmp_path / 'manifest.json').write_text('{"manifest_version":3,"name":"Demo","version":"1.0.0"}', encoding='utf-8')
    result = inspect(tmp_path, 'e-okul-yardimcisi')
    assert result['build_enabled'] is False


def test_public_plan_rejects_unregistered_legacy_names(tmp_path, monkeypatch):
    from common_local_build import plan
    monkeypatch.setattr('project_registry.load', lambda _: [])
    for old_app in ('ogretmen-asistani', 'paranoya', 'playlist-studio'):
        with pytest.raises(ValueError, match='Uygulama kaydı bulunamadı'):
            plan(tmp_path, old_app, '1.0.0', tmp_path / 'out')

def test_shared_builder_has_no_legacy_name_dispatch():
    import inspect
    from common_local_build import plan
    code = inspect.getsource(plan)
    assert 'paketleyici.py' not in code
    assert 'build_command' not in code
    assert 'ogretmen-asistani' not in code
    assert 'izrota' not in code


def test_registered_python_without_spec_generates_guarded_temporary_plan(tmp_path):
    registry = tmp_path / 'projects.json'
    save_project(registry, project('example-app', 'Example'))
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'pyproject.toml').write_text('[project]\nname="demo"\n')
    (source / 'main.py').write_text('print("ready")\n')
    command = _registered_generic_plan(source, 'example-app', '1.2.3', tmp_path / 'out', registry=registry)
    assert command[command.index('--entry') + 1] == 'main.py'
    assert '--require-test-evidence' in command and '--authorized' in command
    assert not list(source.glob('*.spec'))  # Preview must not write into source.


def test_registered_python_without_spec_obeys_explicit_entry_selection(tmp_path):
    registry = tmp_path / 'projects.json'
    save_project(registry, {**project('example-app', 'Example'),
                  'recipe': {'engine': 'python', 'entry': 'gui.py'}})
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'pyproject.toml').write_text('[project]\nname="demo"\n')
    (source / 'gui.py').write_text('print("gui")\n')
    (source / 'worker.py').write_text('print("worker")\n')
    command = _registered_generic_plan(source, 'example-app', '1.2.3', tmp_path / 'out', registry=registry)
    assert command[command.index('--entry') + 1] == 'gui.py'


def test_registered_python_without_spec_refuses_ambiguous_or_unsafe_entries(tmp_path):
    registry = tmp_path / 'projects.json'
    save_project(registry, project('example-app', 'Example'))
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'pyproject.toml').write_text('[project]\nname="demo"\n')
    (source / 'gui.py').write_text('print(1)\n')
    (source / 'worker.py').write_text('print(2)\n')
    with pytest.raises(ValueError, match='Tek Python başlangıç'):
        _registered_generic_plan(source, 'example-app', '1.2.3', tmp_path / 'out', registry=registry)
    try:
        (source / 'main.py').symlink_to(source / 'gui.py')
    except OSError as exc:
        if getattr(exc, "winerror", None) != 1314:
            raise
        import pytest as test_api
        test_api.skip("Windows symlink privilege unavailable")
    with pytest.raises(ValueError, match='Dosya proje klasörünün içinde'):
        _registered_generic_plan(source, 'example-app', '1.2.3', tmp_path / 'out', registry=registry)


def test_registered_python_without_spec_preview_is_not_release_authorization(tmp_path, monkeypatch):
    from common_build_adapter import inspect
    import common_build_adapter
    registry = tmp_path / 'projects.json'
    save_project(registry, project('example-app', 'Example'))
    monkeypatch.setattr(common_build_adapter, 'registry_path', lambda: registry)
    monkeypatch.setattr('common_local_build.registry_path', lambda: registry)
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'pyproject.toml').write_text('[project]\nname="demo"\n')
    (source / 'main.py').write_text('print(1)\n')
    result = inspect(source, 'example-app')
    assert result['generic_candidate_available'] is True
    assert result['build_enabled'] is False
    assert result['profile']['release_enabled'] is False
