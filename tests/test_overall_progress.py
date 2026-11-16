from overall_progress import OverallProgress, profile_key
from common_setup_template import generate_setup


def test_five_stages_weighted_by_planned_work_not_elapsed_time():
    now = [0.]
    model = OverallProgress(clock=lambda: now[0], weights=[5, 5, 80, 5, 5])
    model.enter(3)
    assert model.percent() == 10
    now[0] = 9000
    assert model.percent() == 10  # Waiting does not earn work.
    model.observe({'phase': 'project-tests', 'unit': 'tests', 'completed': 50, 'total': 100})
    assert model.percent() == 48  # 10 + 80 * .95 * .5
    model.observe({'phase': 'project-tests', 'unit': 'tests', 'completed': 100, 'total': 100})
    assert model.percent() == 86  # 5% of the stage reserved for finalization
    model.enter(4)
    assert model.percent() == 90
    model.enter(5)
    assert model.percent() == 95
    assert model.percent() < 100


def test_repeated_subphase_counters_never_reset_total():
    model = OverallProgress(clock=lambda: 0)
    model.observe({'percent': 100})
    before = model.percent()
    model.observe({'percent': 0})
    assert model.percent() == before
    assert model.finish(False) is None


def test_workload_and_technology_change_weights():
    small = OverallProgress()
    large = OverallProgress()
    small.workload({'technologies': ['python'], 'file_count_scanned': 10})
    large.workload({'technologies': ['electron'], 'file_count_scanned': 1000})
    assert small.weights[3] < large.weights[3]
    small = OverallProgress(plan={'file_count_scanned': 10, 'source_bytes': 100})
    large = OverallProgress(plan={'file_count_scanned': 1000, 'source_bytes': 1024**3})
    assert small.weights[0] < large.weights[0]


def test_history_separates_projects_and_formats():
    assert profile_key(['--source', 'a']) != profile_key(['--source', 'b'])
    assert profile_key(['--source', 'a', '--package-format', 'setup']) != profile_key(['--source', 'a', '--package-format', 'portable'])


def test_only_successful_complete_runs_calibrate():
    now = [0.]
    model = OverallProgress(clock=lambda: now[0])
    for stage in range(2, 6):
        now[0] += 10
        model.enter(stage)
    now[0] += 10
    assert len(model.finish(True)['durations']) == 5


def test_project_size_changes_work_budget_but_not_live_denominator():
    small = OverallProgress(plan={'file_count_scanned': 10, 'source_bytes': 100})
    large = OverallProgress(plan={'file_count_scanned': 500, 'source_bytes': 1024**3})
    assert small.weights[0] < large.weights[0]
    old = small.weights[:]
    small.observe({'unit': 'bytes', 'total': 200, 'completed': 0, 'phase': 'source-preparation'})
    assert small.weights == old


def test_stage_markers_confirm_completed_work_and_ignore_replanning():
    model = OverallProgress(clock=lambda: 0., weights=[5, 5, 80, 5, 5])
    model.enter(3)
    assert model.percent() == 10
    model.workload({'technologies': ['python'], 'file_count_scanned': 2000})
    assert model.percent() == 10
    model.observe({'phase': 'tests', 'completed': 20, 'total': 100, 'unit': 'tests'})
    assert model.percent() == 25
    model.observe({'phase': 'tests', 'completed': 2, 'total': 100, 'unit': 'tests'})
    assert model.percent() == 25


def test_distinct_suboperations_do_not_double_count_work():
    model = OverallProgress(weights=[5, 5, 80, 5, 5])
    model.enter(3)
    model.observe({'phase': 'unit-tests', 'completed': 100, 'total': 100, 'unit': 'tests'})
    before = model.percent()
    model.observe({'phase': 'integration-tests', 'completed': 1, 'total': 10, 'unit': 'tests'})
    assert model.percent() == before


def test_invalid_measurements_cannot_move_progress():
    model = OverallProgress(weights=[5, 5, 80, 5, 5])
    for event in ({'completed': 10, 'total': 1, 'unit': 'tests'},
                  {'completed': 1, 'total': 0, 'unit': 'tests'},
                  {'completed': 1.5, 'total': 10, 'unit': 'tests'}):
        model.observe(event)
    assert model.percent() == 0


def test_plan_counts_source_and_static_tests_without_importing_project(tmp_path):
    from overall_progress import plan_workload
    (tmp_path / 'app.py').write_text('raise RuntimeError("must not execute")')
    (tmp_path / 'test_app.py').write_text('def test_one(): pass\nasync def test_two(): pass\n')
    ignored = tmp_path / 'node_modules'
    ignored.mkdir()
    (ignored / 'ignored.js').write_text('large dependency')
    plan = plan_workload(['--source', str(tmp_path)])
    assert plan['file_count_scanned'] == 2
    assert plan['tests'] == 2
    assert plan['source_bytes'] > 0
    assert plan['technologies'] == ['python']


def test_standard_installer_has_admin_program_files_without_scope_dialog():
    text = generate_setup('App', '1.3.3', 'App.exe')
    assert 'PrivilegesRequired=admin' in text
    assert 'DefaultDirName={autopf}\\{#AppName}' in text
    assert 'PrivilegesRequiredOverridesAllowed' not in text
    assert 'AppVersion={#AppVersion}' in text
    assert 'AppPublisher=' in text and 'AppPublisherURL=' in text
    assert 'UninstallDisplayName={#AppName}' in text
    assert 'UninstallDisplayIcon={app}\\{#AppExe}' in text

def test_failure_cleanup_does_not_credit_unrun_build_or_verification():
    model = OverallProgress(weights=[1, 1, 10, 85, 3])
    model.enter(3)
    model.observe({'phase': 'project-test-commands', 'completed': 9, 'total': 13, 'unit': 'tests',
                   'work_offset': .75, 'work_share': .24})
    before = model.percent()
    for completed in (0, 1):
        model.observe({'phase': 'cleanup', 'completed': completed, 'total': 1, 'unit': 'workspaces'})
    assert model.stage == 2
    assert model.percent() == before < 12


def test_workload_missing_source_never_scans_parent(tmp_path):
    from overall_progress import plan_workload
    (tmp_path / 'test_neighbor.py').write_text('def test_sentinel(): pass\n')
    result = plan_workload(['--source', str(tmp_path / 'missing')])
    assert result['partial'] is True
    assert result['file_count_scanned'] == result['tests'] == result['source_bytes'] == 0


def test_workload_rejects_incomplete_and_nonzip_file_inputs(tmp_path):
    from overall_progress import plan_workload
    (tmp_path / 'test_neighbor.py').write_text('def test_sentinel(): pass\n')
    raw = tmp_path / 'input.txt'
    raw.write_text('sample')
    for args in (['--source'], ['--source', ''], ['--source', str(raw)],
                 ['--other', str(tmp_path)], 'not a command'):
        result = plan_workload(args)
        assert result['partial'] is True
        assert result['file_count_scanned'] == 0
