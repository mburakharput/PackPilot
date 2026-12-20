"""Cross-technology confirmed-work progress events; no elapsed-time fabrication."""
from pathlib import Path

from overall_progress import OverallProgress
from packaging_contract import validate_progress

ROOT = Path(__file__).resolve().parents[1]


def test_verified_build_work_emits_bounded_completion(capsys):
    from generic_exe import verified_build_work
    event = verified_build_work('real-command-finished', .20, .25, 'Komut tamamlandı')
    assert event['completed'] == event['total'] == 1
    assert event['unit'] == 'steps'
    assert event['work_offset'] == .20
    assert event['work_share'] == .25
    assert 'BUILD_WORK_STEP=' in capsys.readouterr().out


def test_other_technology_segments_accumulate_without_faking_active_command():
    model = OverallProgress(weights=[5, 5, 15, 70, 5])
    model.enter(4)
    baseline = model.percent()
    # A command has started, but provided no measured progress.
    model.observe(validate_progress({'phase': 'technology-build', 'completed': None,
                                     'total': None, 'unit': None}))
    assert model.percent() == baseline
    for stage, offset, share in [('recipe-command-1', 0, .39),
                                 ('recipe-command-2', .39, .39),
                                 ('recipe-output-found', .78, .07),
                                 ('recipe-output-verified', .85, .10)]:
        model.observe(validate_progress({'phase': stage, 'completed': 1, 'total': 1,
                                         'unit': 'steps', 'work_offset': offset,
                                         'work_share': share}))
    assert baseline < model.percent() < 100
    before = model.percent()
    model.observe(validate_progress({'phase': 'recipe-command-1', 'completed': 1,
                                     'total': 1, 'unit': 'steps',
                                     'work_offset': 0, 'work_share': .39}))
    assert model.percent() == before


def test_python_progress_is_only_after_real_checks():
    source = (ROOT / 'packpilot_core/adapters/python_builder.py').read_text(encoding='utf-8')
    assert source.index('verify_windows_pe(result)') < source.index("verified_build_work('python-exe-created'")
    assert source.index('digest = sha256(result)') < source.index("verified_build_work('python-exe-metadata'")
    assert source.index("if sha256(result) != digest:") < source.index("verified_build_work('python-validation-passed'")
    assert "verified_build_work('python-startup-verified'" in source


def test_extension_progress_uses_real_archive_file_count():
    source = (ROOT / 'packpilot_core/adapters/python_builder.py').read_text(encoding='utf-8')
    assert "emit_progress('extension-files-archived', index, len(names), 'files'" in source
    assert source.index('verified.testzip()') < source.index("verified_build_work('extension-archive-verified'")


def test_all_generic_recipe_families_use_the_same_command_and_integrity_gates():
    source = (ROOT / 'packpilot_core/adapters/planned_builder.py').read_text(encoding='utf-8')
    for family in ('dotnet-publish-directory-candidate', 'cpp-build-directory-candidate',
                   'electron-installer-candidate', 'web-build-candidate',
                   'java-package-candidate'):
        assert family in source
    assert "emit_progress('recipe-command-' + str(step_index)" in source
    assert "verified_build_work('recipe-output-verified'" in source
