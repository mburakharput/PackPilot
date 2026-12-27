"""Regression: one local-source selector, shared 44-pixel source geometry."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
MAIN=("\n".join((
    read_window_sources(contract_anchor(__file__)),
    (ROOT/'src/ui/main_page_builders.py').read_text(encoding='utf-8'),
    (ROOT/'src/ui/main_workflow_actions.py').read_text(encoding='utf-8'),
)))


def test_single_action_uses_non_native_qt_dialog_for_file_or_folder():
    source=MAIN.split('    def _choose_unified_local_source(self,',1)[1].split('    def _show_automatic_source_menu(self):',1)[0]
    assert 'QFileDialog.DontUseNativeDialog' in source
    assert 'QFileDialog.ExistingFile' in source
    assert "QPushButton('Bu klasörü seç')" in source
    assert 'dialog.directory().absolutePath()' in source
    assert 'dialog.selectedFiles()' in source
    assert 'self._accept_automatic_local_source(selected, independent=independent)' in source
    assert 'menu.exec' not in source
    assert 'menu.addAction' not in source
    assert 'self.automatic_source_browse.clicked.connect(self._choose_unified_local_source)' in MAIN
    assert 'lambda: self._choose_unified_local_source(independent=True)' in MAIN


def test_git_and_local_source_share_exact_same_container():
    assert 'source_area_layout = QStackedLayout(source_area)' in MAIN
    assert 'source_area_layout.setStackingMode(QStackedLayout.StackOne)' in MAIN
    assert 'self.expert_source_area_stack.setCurrentWidget(' in MAIN
    assert 'self.expert_source_local_group.setVisible(not github)' not in MAIN
    assert 'self.expert_source_repository.setVisible(github)' not in MAIN
    assert 'source_area.setFixedWidth(source_control_width)' in MAIN
    assert 'source_area.setFixedHeight(44)' in MAIN
    assert 'self.expert_app_selection.setFixedHeight(44)' in MAIN
    assert 'self.expert_app_selection.setFixedWidth(source_control_width)' in MAIN
    assert 'self.expert_source_repository.setFixedHeight(44)' in MAIN
    assert 'self.expert_source_repository.setFixedWidth(source_control_width)' in MAIN


def test_source_only_styles_do_not_add_vertical_padding():
    assert 'QComboBox#expertSourceApplicationChoice {{ padding: 0px 10px; }}' in (ROOT/'src/ui/theme_stylesheet.py').read_text(encoding='utf-8')
    assert 'QLineEdit#expertSourceRepository, QLineEdit#expertSourceDropField {{ padding-top: 0px; padding-bottom: 0px;' in (ROOT/'src/ui/theme_stylesheet.py').read_text(encoding='utf-8')
