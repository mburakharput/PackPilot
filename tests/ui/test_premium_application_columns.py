"""Three aligned project columns and light-weight metadata UI contracts."""
from tests.helpers.paths import contract_anchor
from pathlib import Path
from ui_contract_sources import read_contract_module
import ast

ROOT = Path(__file__).resolve().parents[2]

def source(name):
    return read_contract_module(contract_anchor(__file__), name)

def test_project_list_has_separate_real_column_labels_and_preserves_selection():
    code = source("recovery_panel.py")
    ast.parse(code)
    assert "('Uygulama Adı', 4), ('Türü', 2), ('Teknoloji', 3), ('Kaynak', 3)" in code
    assert "self.projects.setItemWidget(item, self._project_row(p, icon))" in code
    assert "self.projects.currentItemChanged.connect(self._project_selection_changed)" in code
    assert "self.projects.setCurrentRow(index)" in code
    assert "item.setData(Qt.UserRole, p['id'])" in code
    assert "self._project_row(p, icon)" in code
    assert "self.remove_project_button.clicked.connect(self.remove)" in code

def test_identity_facts_share_card_background_and_wrap_without_clipping():
    code = source("expert_stage_layout.py")
    style = source("theme_stylesheet.py")
    # The current approved layout uses a responsive facts column, not the old
    # 180px fixed column and one-line elision that cut off repository data.
    assert "facts_panel.setAutoFillBackground(False)" in code
    assert "facts_panel.setMinimumWidth(270)" in code
    assert "facts_panel.setMaximumWidth(430)" in code
    assert "facts_panel.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)" in code
    assert "identity_row.addWidget(facts_panel, 2)" in code
    assert "value.setWordWrap(True)" in code
    assert "fact_label.setToolTip(fact_text)" in code
    assert "fact_label.setText(readable)" in code
    assert "QFontMetrics(fact_label.font()).elidedText" not in code
    assert "QWidget#expertSourceFactPanel {{ background: transparent" in style
    assert "QLabel#expertSourceFactValue {{ background: transparent" in style

def test_source_page_avoids_duplicate_pr_box():
    source_code = source("release_center_panel.py")
    page = source_code.split("    def _make_source_tab(self):", 1)[1].split("    def _sync_source_application_selector", 1)[0]
    assert "_release_section('Kaynak Gönderimi · Taslak PR'" not in page
    assert "source_intro = QLabel(" in page
    assert "self.source_repo_verify_button.clicked.connect(self._verify_private_source_repository)" in page
