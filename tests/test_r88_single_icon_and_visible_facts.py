"""Prevent recurring duplicate row icons and zero-width expert metadata."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_project_row_renders_one_icon_and_retains_all_three_columns():
    code = (ROOT / 'src/ui/recovery_panel.py').read_text(encoding='utf-8')
    assert "item = QListWidgetItem()" in code
    assert "item.setData(Qt.UserRole, p['id'])" in code
    assert "item.setToolTip('\\n'.join(summary))" in code
    assert 'QListWidgetItem(icon,' not in code
    assert "app_icon.setPixmap(icon.pixmap(19, 19))" in code
    assert "self.projects.setItemWidget(item, self._project_row(p, icon))" in code
    assert "('Uygulama Adı', 4), ('Türü', 2), ('Teknoloji', 3), ('Kaynak', 3)" in code


def test_expert_fact_column_is_visible_and_wraps_without_clipping():
    code = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
    assert 'facts_panel.setMinimumWidth(270)' in code
    assert 'facts_panel.setMaximumWidth(430)' in code
    assert 'facts_panel.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)' in code
    assert 'identity_row.addWidget(facts_panel, 2)' in code
    assert "for glyph in ('tag', 'package', 'key'):" in code
    assert 'metadata.setText(identity_card_facts(' in code
    assert 'fact_label.setToolTip(fact_text)' in code
    assert 'fact_label.setText(readable)' in code
    assert 'value.setWordWrap(True)' in code
