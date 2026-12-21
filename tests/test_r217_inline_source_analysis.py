"""r217 approved in-page analysis UI contracts (PySide6-independent)."""
from pathlib import Path
from source_intelligence_detail import GROUPS, presentation, compact_preview, format_details

ROOT = Path(__file__).resolve().parents[1]


def test_all_twelve_groups_are_in_the_same_page_two_column_grid():
    source = (ROOT / 'src/packaging/source_intelligence_detail.py').read_text(encoding='utf-8')
    stage = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
    assert len(GROUPS) == 12
    assert 'grid.addWidget(button, i % 6, i // 6)' in source
    assert 'self.body.setVisible(False)' in source
    assert 'self.toggle.toggled.connect(self._toggle)' in source
    assert 'outer.addWidget(analysis_panel.frame)' in stage
    assert 'outer.addWidget(primary_widget)' in stage
    assert 'outer.addLayout(footer)' in stage
    assert 'show_analysis(' not in stage
    assert 'QDialog' not in source
    assert 'dialog.exec()' not in source


def test_group_detail_is_inline_scrollable_and_reuses_static_evidence():
    source = (ROOT / 'src/packaging/source_intelligence_detail.py').read_text(encoding='utf-8')
    assert 'self.evidence = QTextEdit(self.group_container)' in source
    assert 'group_layout.addWidget(self.evidence)' in source
    assert 'body_layout.addWidget(self.evidence)' not in source
    assert 'self.evidence.setReadOnly(True)' in source
    assert 'self.evidence.setAcceptRichText(False)' in source
    assert 'self._select_group(index)' in source
    assert 'self.group_scroll.setWidget(self.group_container)' in source
    assert 'self.group_scroll.setFixedHeight(230)' in source
    assert 'page.height() - 330' in source
    assert 'parent.installEventFilter(self._resize_watcher)' in source


def test_evidence_detail_redacts_sensitive_content():
    snapshot = {'execution_authorized': False,
                'evidence': [{'field': 'password', 'value': 'secret-password', 'source': '.env'}],
                'capabilities': {'groups': {'build': [{'field': 'target', 'value': 'PackPilot.exe', 'source': 'build.spec'}]},
                                 'routing': {'detected_families': ['python']}}}
    model = presentation(snapshot)
    detail = format_details(model['groups'][0])
    assert 'secret-password' not in detail
    assert '[gizli değer gösterilmez]' in detail
    assert 'build.spec' in format_details(model['groups'][6])
    assert 'PackPilot.exe' in compact_preview(model['groups'][6])


def test_no_other_project_provenance_and_no_release_authorization():
    assert not presentation({'execution_authorized': True, 'capabilities': {'groups': {}}})['ready']
    source = (ROOT / 'src/packaging/source_intelligence_detail.py').read_text(encoding='utf-8')
    assert 'derleme, imza veya yayın onayı değildir' in source
    assert 'eval(' not in source and 'subprocess.' not in source
