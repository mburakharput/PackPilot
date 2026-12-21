"""Module boundaries and navigation rules after the r88 extraction."""
import ast
from pathlib import Path

from workflow_label_rules import workflow_stage_labels
from navigation_structure import NAVIGATION_GROUPS

ROOT = Path(__file__).resolve().parents[1]


def test_navigation_controller_owns_all_eight_live_methods():
    tree = ast.parse((ROOT / 'src/packaging/navigation_controller.py').read_text(encoding='utf-8'))
    cls = next(x for x in tree.body if isinstance(x, ast.ClassDef) and x.name == 'NavigationControllerMixin')
    names = {x.name for x in cls.body if isinstance(x, ast.FunctionDef)}
    required = {'_open_nested_navigation', '_navigation_can_leave', '_navigation_activate_primary',
                '_navigation_activate_route', '_navigation_go_home', '_navigation_go_back',
                '_refresh_section_navigation', '_mark_primary_navigation'}
    assert required <= names
    main = ast.parse((ROOT / 'main.py').read_text(encoding='utf-8'))
    window = next(x for x in main.body if isinstance(x, ast.ClassDef) and x.name == 'MainWindow')
    assert any(isinstance(base, ast.Name) and base.id == 'NavigationControllerMixin' for base in window.bases)
    assert not (required & {x.name for x in window.body if isinstance(x, ast.FunctionDef)})


def test_settings_and_history_guards_remain_in_controller():
    code = (ROOT / 'src/packaging/navigation_controller.py').read_text(encoding='utf-8')
    for guard in ('_settings_form_values()', '_navigation_can_leave(previous[0])',
                  "_navigation_can_leave('home')", "target_group != 'settings'",
                  'self._navigation_history[-50:]', '_navigation_restoring = True'):
        assert guard in code
    assert [item[0] for item in NAVIGATION_GROUPS] == [
        'home', 'automatic', 'manual', 'test-center', 'release-center', 'history', 'settings']


def test_workflow_captions_are_pure_and_mode_dependent():
    assert workflow_stage_labels(False, 'actions')[2] == 'GitHub Actions / Runner'
    assert workflow_stage_labels(False, 'local')[3] == 'Yerel EXE / Setup derleme ve test'
    assert workflow_stage_labels(True, 'actions')[3] == 'Eklenti ZIP oluşturma'
    assert workflow_stage_labels(True, 'local') == workflow_stage_labels(True, 'actions')


def test_new_modules_are_project_root_python_files_for_bundling():
    for name in ('src/packaging/navigation_controller.py', 'src/publishing/workflow_label_rules.py', 'src/ui/theme_tokens.py',
                 'src/packaging/config_persistence.py', 'src/ui/journal_presentation.py', 'src/ui/responsive_layout_rules.py'):
        assert (ROOT / name).is_file()
    source = (ROOT / 'main.py').read_text(encoding='utf-8')
    assert 'from navigation_controller import NavigationControllerMixin' in source
    assert 'from workflow_label_rules import workflow_stage_labels' in source


def test_stylesheet_builder_retains_both_palettes_and_journal_size():
    from theme_tokens import colors_for_theme
    from theme_stylesheet import build_main_stylesheet
    from inspect import signature
    for dark in (True, False):
        colors = colors_for_theme(dark)
        values = dict(zip(('bg', 'surface', 'foreground', 'muted', 'accent', 'border',
                           'sidebar', 'hover', 'button_hover', 'button_press'), colors))
        css = build_main_stylesheet(dark=dark, **values,
                                    check_icon='assets/checkbox_checked.png',
                                    combo_arrow='assets/combo-chevron.png')
        assert 'QFrame#operationJournal' in css
        assert 'QLabel#journalStageRow' in css
        assert 'QPushButton#primaryNavigationButton:checked' in css
        assert '#245FA8' in css
        assert '{accent}' not in css
        assert 'max-height: 8px' in css
    assert 'dark' in signature(build_main_stylesheet).parameters
