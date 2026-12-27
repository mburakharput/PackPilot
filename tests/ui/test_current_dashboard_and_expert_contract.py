"""Current dashboard and expert-stage contract, replacing five obsolete snapshots.

This is a source-only smoke contract. Detailed Qt geometry and interaction are
covered by test_button_visual_contract_1324 and test_r225_navigation_dashboard.
"""
from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[2]
def source(name):
    return (ROOT / name).read_text(encoding='utf-8-sig')


def test_dashboard_uses_real_data_and_hidden_legacy_form():
    home = source('src/ui/home_dashboard.py')
    assert 'OperationHistory(self.host._queue_dialog.queue.path)' in home
    assert "item.get('status') == 'completed'" in home
    assert "self.metric_values['tests'].setText('—')" in home
    assert 'source_group.hide()' in home
    assert "'Kayıtlı proje'" in home


def test_dashboard_routes_are_current_and_not_duplicated():
    home = source('src/ui/home_dashboard.py')
    assert "host._set_usage_mode(value)" in home
    assert "host._open_recovery()" in home
    assert "('Test Merkezi', 'test-center', lambda: host._navigation_activate_route('tests-home'))" in home
    assert "('Yayın Merkezi', 'release-center', host._open_release_center)" in home
    assert "host._open_history_page" in home
    assert "('Yeni proje', lambda: host._set_usage_mode('automatic'))" not in home
    assert "('Paket oluştur', lambda: host._set_usage_mode('automatic'))" not in home


def test_dashboard_responsive_current_columns():
    home = source('src/ui/home_dashboard.py')
    assert 'def resizeEvent(self, event):' in home
    assert 'mode_cols = 1 if width < 390 else (2 if width < 540 else 3)' in home
    assert 'quick_cols = 2 if width < 610 else 4' in home
    assert 'self._move_widgets(self.metrics_grid' in home
    assert 'class HomeDashboard(QScrollArea)' in home
    assert 'card.setMinimumHeight(70)' in home


def test_dashboard_return_restores_header():
    main = source('main.py')
    start = main.index('    def _open_dashboard(')
    end = main.index('    def ', start + 5)
    assert 'self.section_navigation.show()' in main[start:end]
    assert 'self.section_settings_button.hide()' in source('src/ui/main_navigation_workspace.py')


def test_dashboard_has_valid_section_appearance():
    home = source('src/ui/home_dashboard.py')
    theme = source('src/ui/theme_stylesheet.py')
    for heading in ('Çalışma özeti', 'Otomatik Mod', 'Uzman Modu',
                    'Hızlı İşlemler', 'Son Çalışmalar', 'Son İşlem Özeti',
                    'Oluşturulan Paketler'):
        assert heading in home
    assert "section.setObjectName('dashboardSection')" in home
    assert 'QGroupBox#dashboardSection::title' in theme


def test_expert_layout_retains_fixed_form_and_live_handlers():
    code = source('src/ui/expert_stage_layout.py')
    ast.parse(code)
    for token in ('context_form = QFormLayout(context_form_widget)',
                  'caption.setFixedWidth(240)', 'value.setFixedSize(520, 44)',
                  'context_form.setHorizontalSpacing(12)',
                  'context_form.setVerticalSpacing(12)',
                  'context_form.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)',
                  'context_form.setContentsMargins(0, 0, 0, 0)',
                  'host._navigation_activate_route(r)', 'host._open_expert_overview()',
                  "3: ('build',)", "4: ('import-package',)", "5: ('sign',)",
                  'host.local_package_review', 'host.release_inspect_button'):
        assert token in code
    assert 'expertStageContextCard' not in code
    assert 'content.addWidget(primary_widget)' in code
    # Main stages may pin primary actions below scroll; old r48 rejected this.
    assert 'outer.addWidget(primary_widget)' in code


def test_history_and_settings_keep_operational_handlers():
    queue = source('src/ui/operation_queue_dialog.py')
    history = source('src/ui/operation_history_dialog.py')
    theme = source('src/ui/theme_stylesheet.py')
    for code, name in ((queue, 'operationQueueTable'), (history, 'operationHistoryTable')):
        assert f"self.table.setObjectName('{name}')" in code
        assert 'self.table.setAlternatingRowColors(True)' in code
    assert 'alternate-background-color: {surface}' in theme
    assert 'selection-background-color: {accent}' in theme
    assert 'QTableWidget#operationQueueTable::item:selected' in theme
    assert 'self._reflow_queue_groups()' in queue
    main = source('main.py') + source('src/ui/main_page_builders.py') + source('packpilot_core/ui/settings_github_mixin.py')
    for text in ("self.config['journal_start_visible'] = bool(self.settings_journal_visibility.currentData())",
                 "self.config['default_start_category'] = self.settings_start_category.currentData()",
                 'self.app_update_panel = AppUpdatePanel(ROOT, updates_body)',
                 'publisher_buttons.addWidget(repo_button, 1)',
                 'save.setMinimumHeight(44)',
                 'self._settings_snapshot = self._settings_form_values()'):
        assert text in main


def test_compact_journal_contract_is_retained():
    main = source('main.py') + source('src/ui/operation_journal_setup.py') + source('packpilot_core/ui/journal_progress_mixin.py')
    row = source('src/ui/stage_status_label.py')
    metrics = source('src/ui/journal_responsive_metrics.py')
    assert 'stage_viewport_height(len(stages))' in main
    assert 'journal_height(' in main
    assert 'min(count, 5)' in metrics
    assert 'detail_view_height(' in metrics
    assert 'line.setFixedHeight(22)' in main
    assert "row.setProperty('stageNumber', stage['number'])" in main
    assert "row.setProperty('stageTitle', title)" in main
    for token in ('name_x = 68', 'icon_x = 47', 'status_width = 114',
                  'metrics.elidedText', 'stageNumber', 'stageTitle'):
        assert token in row


def test_test_center_routes_stay_separate_from_expert_project_tests():
    # Consolidated unique route checks from obsolete r225 source snapshot.
    navigation = source('src/packaging/navigation_controller.py')
    workspace = source('src/ui/main_navigation_workspace.py')
    expert = source('packpilot_core/ui/stage_chrome.py')
    assert "(2, 'expert-test', 'Proje Testleri'" in expert
    for token in ("if group == 'test-center':",
                  'open_test_center_overview(self)',
                  'open_test_center_route(self, route)',
                  "self._navigation_activate_route('tests-home')",
                  "group not in ('home', 'release-center', 'test-center')"):
        assert token in navigation
    assert "'test-center': lambda: self._navigation_activate_route('tests-home')" in workspace
    home = source('src/ui/home_dashboard.py')
    assert "('Test Merkezi', 'manual', lambda:" not in home
    assert 'layout.setSpacing(6)' in home
