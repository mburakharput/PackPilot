from pathlib import Path

from expert_project_profile import validation_problems


def test_missing_fields_and_source_are_not_accepted():
    problems = validation_problems(('', 'computer', ''), {})
    assert len(problems) == 3


def test_only_locked_recipe_requires_an_inspected_source_version():
    context = ('', 'computer', 'C:/example')
    values = {'name': 'Example', 'entry': 'main.py'}
    assert not validation_problems(context, values)
    assert validation_problems(context, values, source_version_locked=True)
    assert not validation_problems(context, dict(values, version='1.2.3'),
                                   source_version_locked=True)


def test_filled_configuration_does_not_need_build_to_validate():
    values = {'name': 'MediaSist', 'entry': 'main.py', 'version': '1.0.0'}
    assert validation_problems(('mediasist', 'computer', 'C:/MediaSist'), values) == []
    assert validation_problems(('mediasist', 'computer', 'C:/MediaSist'), values, local_exists=False)


def test_existing_recipe_is_valid_alternative_to_entry():
    values = {'name': 'MediaSist', 'recipe': 'pyinstaller.spec', 'version': '1.0.0'}
    assert validation_problems(('mediasist', 'github', 'owner/repo'), values) == []


def test_github_project_without_declared_source_version_can_continue():
    from source_identity_version import display_version

    values = {'name': 'App', 'recipe': 'pyinstaller.spec', 'version': '', '_release_version': 'v2.3.0'}
    assert validation_problems(('app', 'github', 'owner/repo'), values) == []
    assert display_version(values) == 'v2.3.0 (son GitHub yayını)'


def test_config_button_is_stage_primary_and_legacy_action_advanced():
    root = Path(__file__).resolve().parents[1]
    stages = (root / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
    main = (root / 'packpilot_core/ui/expert_source_mixin.py').read_text(encoding='utf-8')
    assert "QPushButton('Yapılandırmayı doğrula')" in stages
    assert 'validate_button.clicked.connect(host._validate_expert_configuration)' in stages
    assert "section['advanced'].addWidget(legacy)" in stages
    assert 'def _validate_expert_configuration(self):' in main
