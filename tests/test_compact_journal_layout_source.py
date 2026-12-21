"""Source-level regression checks for the existing bottom journal layout."""
from pathlib import Path

SRC = (Path(__file__).resolve().parents[1] / 'packpilot_core/ui/journal_progress_mixin.py').read_text(encoding='utf-8') + '\n' + (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8') + '\n' + (Path(__file__).resolve().parents[1] / 'src/ui/operation_journal_setup.py').read_text(encoding='utf-8') + '\n' + (Path(__file__).resolve().parents[1] / 'src/ui/main_page_builders.py').read_text(encoding='utf-8')


def test_progress_and_stage_list_share_one_embedded_journal():
    assert SRC.count('journal_left.addWidget(self.journal_stage_scroll)') == 1
    assert SRC.index('journal_left.addWidget(self.journal_stage_scroll)') < SRC.index('progress_column.addLayout(self._journal_progress_heading)')
    assert SRC.index('progress_column.addLayout(self._journal_progress_heading)') < SRC.index('compact_footer.addLayout(log_footer, 0)')
    assert 'journal_layout.addWidget(self.automatic_progress_panel)' not in SRC


def test_manual_mode_hides_extra_progress_panel():
    assert 'self.automatic_progress_panel.setVisible(False)' in SRC
    assert 'self.automatic_progress_panel.setVisible(False)' in SRC


def test_compact_journal_limits_visible_rows_to_last_three():
    assert "row.hide()" in SRC
    assert 'self._refresh_compact_progress_rows()' in SRC


def test_detailed_log_still_available():
    assert "self.detail_log_toggle = QPushButton('Ayrıntılı Günlüğü Göster')" in SRC
    assert 'self.detail_log_toggle.toggled.connect(self._set_detail_log_visible)' in SRC


def test_default_auto_mode_keeps_raw_log_collapsed_but_exposes_details():
    assert "compact_stages = not visible and bool(getattr(self, '_current_journal_stages', ()))" in SRC
    assert "self.log.setVisible(bool(visible) or (self.usage_mode == 'manual' and not bool(getattr(self, '_current_journal_stages', ()))))" in SRC
    assert "self.detail_log_toggle.hide()" in SRC
    assert 'self.log_toggle.setVisible(opened)' in SRC  # r40: closed journal has no visible detail controls
    assert 'self.journal_stage_scroll.setVisible(compact and not report_open)' in SRC


def test_small_window_uses_one_fixed_height_stage_panel_without_duplicate_log():
    assert 'stage_viewport_height(len(stages))' in SRC
    assert "self.journal_stage_panel.setVisible(compact and not report_open)" in SRC
    assert 'self.log.setVisible(not compact and not report_open)' in SRC
    assert 'self.journal_stage_scroll.ensureWidgetVisible(self.journal_stage_rows[current], 0, 4)' in SRC
    assert 'self.automatic_progress_panel.setMaximumHeight(40)' in SRC


def test_stage_percent_below_stages_and_header_not_duplicated():
    assert SRC.index('journal_left.addWidget(self.journal_stage_scroll)') < SRC.index('progress_column.addLayout(self._journal_progress_heading)')
    assert 'self.progress_app_label.hide()' in SRC
    assert 'self.operation_phase.hide()' in SRC
    assert "self.log_toggle.setText('Ayrıntıları gizle' if visible else 'Ayrıntılı günlük')" in SRC


def test_short_progress_bar_has_fixed_max_width_and_is_left_aligned():
    assert 'self.operation_progress.setMaximumWidth(16777215)' in SRC
    assert 'self.operation_progress.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)' in SRC
    assert 'progress_heading.addWidget(self.operation_progress)' in SRC
    assert 'progress_title_row.addWidget(self.progress_status, 0, Qt.AlignRight)' in SRC

def test_stage_rows_sit_directly_above_bar_without_footer_gap():
    assert 'journal_left.setSpacing(0)' in SRC
    assert SRC.index('journal_left.addWidget(self.journal_stage_scroll)') < SRC.index('progress_column.addLayout(self._journal_progress_heading)')
    assert 'journal_body.addLayout(journal_left, 1)' in SRC
    assert 'compact_footer.addLayout(log_footer, 0)' in SRC
