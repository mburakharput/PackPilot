"""Contracts for compact, icon-backed identity facts and plain PR section headings."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_release_sources
from pathlib import Path
import ast
ROOT = Path(__file__).resolve().parents[2]


def test_source_facts_have_three_vector_icons_and_preserve_existing_metadata():
    content = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
    assert "for glyph in ('tag', 'package', 'key'):" in content
    assert "identity_fact_icon(glyph, '#94B8DF').pixmap(14, 14)" in content
    assert "technical_lines=getattr(page, '_source_fact_labels', None)" in content
    assert "metadata.setText(identity_card_facts(" in content
    assert "metadata.setToolTip(technical_summary(" in content
    assert "fact_label.setToolTip(fact_text)" in content
    ast.parse(content)


def test_source_section_headings_are_plain_text_not_fake_action_cards():
    content = read_release_sources(contract_anchor(__file__))
    assert "def _source_instruction(self, title, description=''):" in content
    assert "source_card_layout.addWidget(QLabel('Kaynak Seçimi'))" in content
    assert "self.source_folder.setReadOnly(True)" in content
    assert "self.source_folder.sourceDropped.connect(self._accept_source_upload_path)" in content
    assert "layout.addWidget(self._source_instruction('Değişiklikleri incele ve onayla'," in content
    assert "wrapper.setObjectName('releaseSourceInstruction')" in content
    assert "self.source_folder_choose_button.clicked.connect(self._choose_source_upload_path)" in content
    assert "inspect.clicked.connect(lambda: self._source_action(False))" in content
    assert "upload.clicked.connect(lambda: self._source_action(True))" in content
    ast.parse(content)
