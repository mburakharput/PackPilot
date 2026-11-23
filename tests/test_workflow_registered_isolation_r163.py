"""The historical workflow must never select app-name-specific recipes for saved apps."""
from pathlib import Path
import inspect
from types import SimpleNamespace

import pytest

import workflow
from project_registry import save_project
from common_local_build import _registered_generic_plan


def _registered(tmp_path, slug='izrota'):
    registry = tmp_path / 'projects.json'
    save_project(registry, {
        'id': slug,
        'name': 'Example ' + slug,
        'repository': 'example/' + slug,
        'kind': 'windows',
    })
    return registry


def test_registered_app_is_rejected_by_old_route_even_if_legacy_catalog_matches(tmp_path, monkeypatch):
    registry = _registered(tmp_path)
    monkeypatch.setattr(workflow, 'registry_path', lambda: registry)
    with pytest.raises(ValueError, match='genel teknoloji tabanlı'):
        workflow.commands('izrota', tmp_path / 'build')


def test_registered_app_execution_refused_before_runner(tmp_path, monkeypatch):
    registry = _registered(tmp_path)
    monkeypatch.setattr(workflow, 'registry_path', lambda: registry)
    calls = []
    def runner(*args, **kwargs):
        calls.append(args)
        return SimpleNamespace(returncode=0, stdout='', stderr='')
    with pytest.raises(ValueError, match='genel teknoloji tabanlı'):
        workflow.execute('izrota', tmp_path / 'build', runner=runner)
    assert not calls


def test_unregistered_legacy_not_accidentally_treated_as_registered(tmp_path):
    workflow._reject_registered_legacy_route('izrota', registry=tmp_path / 'missing.json')


def test_generic_registered_candidate_uses_technology_not_legacy_name(tmp_path, monkeypatch):
    registry = _registered(tmp_path)
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'pyproject.toml').write_text('[project]\nname="demo"\n', encoding='utf-8')
    (source / 'demo.spec').write_text('# example only\n', encoding='utf-8')
    monkeypatch.setattr(workflow, 'registry_path', lambda: registry)
    # The generic workflow entry delegates to the same checked plan API.
    command = workflow.registered_candidate_command(source, 'izrota', '1.0.0', tmp_path / 'out')
    assert command == _registered_generic_plan(source, 'izrota', '1.0.0', tmp_path / 'out', registry=registry)
    assert command[1].endswith('generic_exe.py')
    assert '--authorized' in command
    assert not any('paketleyici.py' in part or 'playlist_standard_build.py' in part for part in command)


def test_unknown_and_unregistered_apps_cannot_get_generic_candidate(tmp_path, monkeypatch):
    monkeypatch.setattr(workflow, 'registry_path', lambda: tmp_path / 'local-state' / 'projects.json')
    source = tmp_path / 'source'; source.mkdir()
    with pytest.raises(ValueError, match='Uygulama kaydı bulunamadı'):
        workflow.registered_candidate_command(source, 'izrota', '1.0.0', tmp_path / 'out')


def test_legacy_artifact_helper_is_blocked_for_registered_app(tmp_path, monkeypatch):
    registry = _registered(tmp_path)
    monkeypatch.setattr(workflow, 'registry_path', lambda: registry)
    with pytest.raises(ValueError, match='genel teknoloji tabanlı'):
        workflow.eligible_test_artifact('izrota', tmp_path / 'src', tmp_path / 'out')


@pytest.mark.parametrize('app', ['izrota', 'rundows'])
def test_registered_legacy_execution_never_invokes_runner_or_writes_workspace(tmp_path, monkeypatch, app):
    registry = _registered(tmp_path, app)
    monkeypatch.setattr(workflow, 'registry_path', lambda: registry)
    workspace = tmp_path / 'managed'
    calls = []
    with pytest.raises(ValueError, match='genel teknoloji tabanlı'):
        workflow.execute(app, workspace, runner=lambda *a, **kw: calls.append(a),
                         emit=lambda _: None)
    assert not calls
    assert not workspace.exists()

def test_unknown_legacy_name_cannot_get_implicit_recipe(tmp_path, monkeypatch):
    monkeypatch.setattr(workflow, 'registry_path', lambda: tmp_path / 'empty.json')
    with pytest.raises(ValueError):
        workflow.commands('unknown-product', tmp_path / 'source', package=True)
