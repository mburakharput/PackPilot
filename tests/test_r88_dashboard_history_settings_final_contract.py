"""Regression coverage for visual-only dashboard, history and settings refinements."""
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
def src(name): return (ROOT / name).read_text(encoding="utf-8")
def test_dashboard_has_one_brand_heading_and_distinct_shortcuts():
    home = src("home_dashboard.py")
    assert "title = QLabel('Çalışma özeti')" in home
    assert "card.setMinimumHeight(92)" in home
    assert "('Yayın Merkezi', 'release-center', host._open_release_center)" in home
    assert "('Yeni proje', lambda: host._set_usage_mode('automatic'))" not in home
    assert "('Paket oluştur', lambda: host._set_usage_mode('automatic'))" not in home
    assert "self.section_settings_button.hide()" in src("main.py")
def test_history_uses_explicit_dark_and_light_palette():
    queue, history, theme = (src(x) for x in ("operation_queue_dialog.py", "operation_history_dialog.py", "theme_stylesheet.py"))
    assert "self.table.setObjectName('operationQueueTable')" in queue
    assert "self.table.setObjectName('operationHistoryTable')" in history
    assert "self.table.setAlternatingRowColors(True)" in queue and "self.table.setAlternatingRowColors(True)" in history
    assert "alternate-background-color: {surface}" in theme
    assert "selection-background-color: {accent}" in theme
    assert "QTableWidget#operationQueueTable::item:selected" in theme
    assert "self.table.setSortingEnabled(False)" in queue
    assert "self._reflow_queue_groups()" in queue
def test_settings_keep_existing_save_and_update_flow():
    main = src("main.py")
    assert "self.config['journal_start_visible'] = bool(self.settings_journal_visibility.currentData())" in main
    assert "self.config['default_start_category'] = self.settings_start_category.currentData()" in main
    assert "self.app_update_panel = AppUpdatePanel(ROOT, updates_body)" in main
    assert "publisher_buttons.addWidget(owner_button, 1, 0)" in main
    assert "save.setMinimumHeight(44)" in main
    assert "self._settings_snapshot = self._settings_form_values()" in main
