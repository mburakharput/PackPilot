"""Current UI/security contracts; no Qt install or network access required."""
from tests.helpers.paths import contract_anchor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def source(name):
    return (ROOT / name).read_text(encoding='utf-8')


def test_source_drop_area_grows_while_picker_is_compact():
    from ui_contract_sources import read_release_sources
    code = read_release_sources(contract_anchor(__file__))
    assert 'source_folder_row.addWidget(self.source_folder, 1)' in code
    assert 'self.source_folder.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)' in code
    assert 'self.source_folder.setFixedHeight(44)' in code
    assert "self.source_folder_choose_button.setProperty('skipButtonStandardization', True)" in code
    assert 'self.source_folder_choose_button.setFixedSize(124, 44)' in code
    assert 'source_folder_row.addWidget(self.source_folder_choose_button, 0)' in code
    assert 'self.source_folder.sourceDropped.connect(self._accept_source_upload_path)' in code
    assert 'self.source_folder_choose_button.clicked.connect(self._choose_source_upload_path)' in code


def test_registered_app_filters_and_selected_card_icons_survive_refresh():
    code = source('src/ui/visual_identity.py')
    assert "if button.objectName() == 'registeredApplicationFilter':" in code
    assert "'windows': 'windows-logo'" in code
    assert "'extension': 'extension-puzzle'" in code
    assert "if button.objectName() == 'registeredClearSelectionButton':" in code
    assert "button.setIcon(QIcon())" in code
    assert "button.setText('×')" in code
    nav = source('src/ui/navigation_icons.py')
    assert "'extension-puzzle' if 'Eklenti' in name else 'windows-logo'" in nav


def test_version_is_outlined_translucent_not_solid():
    css = source('src/ui/theme_stylesheet.py')
    assert 'background-color: rgba(42, 170, 111, 0.10)' in css
    assert 'border: 1px solid #3bb987' in css
    assert 'border-radius: 11px' in css
    assert 'background: #166534' not in css


def test_optional_ci_never_weakens_publishing_gate():
    from github_pr_gate import assess_pr
    assert assess_pr(dict(state='OPEN', isDraft=False, mergeable='MERGEABLE',
                          statusCheckRollup=[{'name': 'build', 'status': 'IN_PROGRESS'}])) == (True, [])
    assert not assess_pr(dict(state='OPEN', isDraft=True, mergeable='MERGEABLE'))[0]
    assert 'def require_windows_test' in source('src/release/common_release_final.py')
    assert 'def review(' in source('src/runner/windows_install_test_gate.py')
