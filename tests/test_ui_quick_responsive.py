"""Balanced navigation without duplicate quick action rows."""
from pathlib import Path
SOURCE=(Path(__file__).resolve().parents[1]/'main.py').read_text(encoding='utf-8')

def test_balanced_panels():
    assert 'content_layout.addWidget(sidebar)' in SOURCE
    assert 'workspace.addWidget(content_frame, 7)' in SOURCE
    assert 'sidebar.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)' in SOURCE

def test_compact_status():
    assert 'progress_heading.addWidget(self.operation_progress, 0, Qt.AlignRight)' in SOURCE
    assert 'self.statusBar().addWidget(self.progress_stage_count)' in SOURCE
    assert 'self._reflow_quick_navigation()' not in SOURCE
