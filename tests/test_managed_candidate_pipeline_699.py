import importlib
from pathlib import Path
from unittest.mock import patch
import pytest

import managed_candidate_pipeline as pipeline


def test_requires_explicit_authorization():
    with pytest.raises(SystemExit):
        pipeline.main(['--app', 'mizansen', '--version', '1.2.3'])


def test_pipeline_runs_in_order_without_publish(tmp_path):
    path = tmp_path / 'Jobs' / 'job-demo'
    calls = []
    fake_modules = {
        'common_job_source': {'prepare': lambda jobs, app, version: (calls.append('source') or path)},
        'common_recipe_audit': {'inspect_job': lambda p: (calls.append('audit') or {'ready_for_build': True})},
        'common_job_test': {'execute': lambda p, authorized: calls.append('test')},
        'common_job_build': {'execute': lambda p, authorized: calls.append('build')},
        'common_job_workspace': {'validate': lambda *args, **kwargs: calls.append('validate'),
                                 'state': lambda p: {'steps': {'source': {}, 'test': {'tests': 9}, 'build': {'artifact': 'demo.exe'}}}},
    }
    import sys, types
    with patch.dict(sys.modules, {n: types.SimpleNamespace(**v) for n, v in fake_modules.items()}):
        out = pipeline.prepare_candidate(tmp_path / 'Jobs', 'mizansen', '1.2.3')
    assert calls == ['source', 'audit', 'test', 'build', 'validate']
    assert out['artifact'] == 'demo.exe'
    assert 'yayın YOK' in out['next']


def test_failed_tests_stop_build_and_publish(tmp_path):
    import sys, types
    calls=[]
    fake={
        'common_job_source': types.SimpleNamespace(prepare=lambda *a: Path('/tmp/demo')),
        'common_recipe_audit': types.SimpleNamespace(inspect_job=lambda *a: {'ready_for_build': True}),
        'common_job_test': types.SimpleNamespace(execute=lambda *a, **k: (_ for _ in ()).throw(RuntimeError('tests failed'))),
        'common_job_build': types.SimpleNamespace(execute=lambda *a, **k: calls.append('build')),
    }
    with patch.dict(sys.modules, fake):
        with pytest.raises(RuntimeError, match='tests failed'):
            pipeline.prepare_candidate(tmp_path, 'mizansen', '1.2.3')
    assert not calls


def test_gui_has_explicit_nonpublishing_button():
    src = "\n".join(
        (Path(__file__).resolve().parents[1] / filename).read_text(encoding="utf-8-sig")
        for filename in ('main.py', 'src/ui/expert_stage_controls.py', 'src/publishing/release_workflow_actions.py')
    )
    assert 'self.candidate_pipeline_button.clicked.connect(self._prepare_managed_candidate)' in src
    assert '_start_automatic_stages(release=False, target_version=version, setup=True)' in src
    assert 'QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No' in src


@pytest.mark.parametrize('mode, source', [('github', 'owner/project'), ('computer', 'project.zip')])
def test_candidate_confirmation_uses_same_pipeline_for_both_sources(monkeypatch, mode, source):
    from types import SimpleNamespace
    from release_workflow_actions import QMessageBox, ReleaseWorkflowActionsMixin

    calls = []
    host = SimpleNamespace(
        _expert_profile_context=lambda: ('fixture', mode, source),
        version=SimpleNamespace(text=lambda: '1.2.3'),
        _start_automatic_stages=lambda **options: calls.append(options),
    )
    monkeypatch.setattr(QMessageBox, 'question', lambda *args: QMessageBox.No)
    ReleaseWorkflowActionsMixin._prepare_managed_candidate(host)
    assert not calls

    monkeypatch.setattr(QMessageBox, 'question', lambda *args: QMessageBox.Yes)
    ReleaseWorkflowActionsMixin._prepare_managed_candidate(host)
    assert calls == [{'release': False, 'target_version': '1.2.3', 'setup': True}]
