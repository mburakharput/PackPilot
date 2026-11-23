"""Registered applications share a source-bound test -> candidate build gate."""
from types import SimpleNamespace
import pytest
import common_local_build


def configured(tmp_path, monkeypatch, app='kapcatch', name='Kapcatch'):
    source = tmp_path / 'project'
    source.mkdir()
    (source / 'pyproject.toml').write_text('[project]\nname="sample"\n', encoding='utf-8')
    (source / 'main.spec').write_text('# source-owned recipe', encoding='utf-8')
    monkeypatch.setattr('project_registry.load', lambda _: [
        {'id': app, 'name': name, 'kind': 'windows', 'enabled': True}])
    return source


@pytest.mark.parametrize('app,name', [
    ('kapcatch', 'Kapcatch'), ('paranoya', 'ParaNoya'), ('neutral', 'Unrelated')])
def test_registered_pipeline_runs_tests_before_build(tmp_path, monkeypatch, app, name):
    source = configured(tmp_path, monkeypatch, app, name)
    output = tmp_path / 'out'
    calls = []

    def fake_runner(command, **kwargs):
        calls.append((list(command), kwargs))
        return SimpleNamespace(returncode=0)

    common_local_build.execute(source, app, '2.3.4', output,
                               authorized=True, runner=fake_runner)
    assert len(calls) == 2
    assert '--test-only' in calls[0][0]
    assert '--test-only' not in calls[1][0]
    assert '--require-test-evidence' in calls[1][0]
    assert '--managed-jobs' in calls[1][0]
    assert '--authorized' in calls[0][0] and '--authorized' in calls[1][0]
    assert calls[0][1]['check'] is False and calls[1][1]['check'] is False
    assert 'paketleyici.py' not in str(calls)
    assert 'paranoya_build.py' not in str(calls)


def test_failed_tests_do_not_run_build_or_create_output(tmp_path, monkeypatch):
    source = configured(tmp_path, monkeypatch)
    output = tmp_path / 'out'
    calls = []
    def failed(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(returncode=1)
    with pytest.raises(RuntimeError, match='testleri başarısız'):
        common_local_build.execute(source, 'kapcatch', '2.3.4', output,
                                   authorized=True, runner=failed)
    assert len(calls) == 1
    assert not output.exists()


def test_build_failure_does_not_claim_success(tmp_path, monkeypatch):
    source = configured(tmp_path, monkeypatch)
    calls = []
    def fail_build(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(returncode=0 if len(calls) == 1 else 2)
    with pytest.raises(RuntimeError, match='derleme başarısız'):
        common_local_build.execute(source, 'kapcatch', '2.3.4', tmp_path / 'out',
                                   authorized=True, runner=fail_build)
    assert len(calls) == 2


def test_unauthorized_pipeline_never_starts_tests(tmp_path, monkeypatch):
    source = configured(tmp_path, monkeypatch)
    calls = []
    with pytest.raises(ValueError, match='yetkisi'):
        common_local_build.execute(source, 'kapcatch', '2.3.4', tmp_path / 'out',
                                   runner=lambda *args, **kwargs: calls.append(args))
    assert not calls
