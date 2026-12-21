"""Protect the stage-13 extraction without depending on an installed Qt runtime."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _body(name):
    module = ast.parse((ROOT / 'src/ui/main_window_chrome.py').read_text(encoding='utf-8'))
    return next(n for n in module.body if isinstance(n, ast.FunctionDef) and n.name == name)


def _statements(name):
    return [ast.unparse(node) for node in _body(name).body]


def _order(statements, *fragments):
    positions = []
    for fragment in fragments:
        matches = [i for i, statement in enumerate(statements) if fragment in statement]
        assert len(matches) == 1, f'Expected exactly one {fragment!r}, found {len(matches)}'
        positions.append(matches[0])
    assert positions == sorted(positions), f'Statement order changed: {fragments!r}'


def test_heading_builder_keeps_original_widget_connections_and_order():
    statements = _statements('initialize_window_heading')
    _order(statements,
           'heading_row = QHBoxLayout()',
           'brand_logo = QLabel()',
           'heading_row.addWidget(brand_logo)',
           'title = QLabel(APP_NAME)',
           'subtitle = QLabel(TAGLINE)',
           'heading_subrow = QHBoxLayout()',
           'heading_row.addLayout(heading_copy, 1)',
           'self.automatic_mode_button = QPushButton',
           'self.manual_mode_button = QPushButton',
           'self.github_status_button = QPushButton',
           'self.system_status_button = QPushButton',
           'self.settings_button = QPushButton',
           'self.operation_queue_button = QPushButton',
           'self.windows_test_button = QPushButton',
           'self.theme_toggle = QPushButton',
           'layout.addLayout(heading_row)',
           'return (heading_row, heading_subrow)')
    source = '\n'.join(statements)
    for connection in (
        "self.automatic_mode_button.clicked.connect(lambda: self._set_usage_mode('automatic'))",
        "self.manual_mode_button.clicked.connect(lambda: self._set_usage_mode('manual'))",
        'self.github_status_button.clicked.connect(self._refresh_topbar)',
        'self.settings_button.clicked.connect(self._open_settings)',
        'self.operation_queue_button.clicked.connect(self._open_operation_queue)',
        'self.windows_test_button.clicked.connect(self._open_windows_test_center)',
        'self.theme_toggle.clicked.connect(self._toggle_theme)',
        'self.system_status_button.setMenu(self.system_status_menu)',
    ):
        assert connection in source
    for hidden in ('usage_mode_frame', 'self.settings_button',
                   'self.operation_queue_button', 'self.windows_test_button'):
        assert f'{hidden}.hide()' in statements
    assert statements[-1] == 'return (heading_row, heading_subrow)'


def test_selectors_and_result_builder_keep_original_statement_order():
    statements = _statements('initialize_window_selectors_and_result')
    _order(statements,
           'top = QHBoxLayout()',
           'self.category_choice = QComboBox()',
           'self.app_choice = QComboBox()',
           'self.tools_check_button = QPushButton',
           'self.theme = QComboBox()',
           'layout.addLayout(top)',
           'self.quick_status = QLabel',
           'self.operation_progress = QProgressBar()',
           'self.cancel_button = QPushButton',
           'self.pause_button = QPushButton',
           'self._control_timer = QTimer(self)',
           'self.result_panel = QFrame()',
           'self.result_description = QPlainTextEdit()',
           'self.result_actions = QGridLayout()',
           'self.result_folder_button = QPushButton',
           'self.result_copy_button = QPushButton',
           'self.result_input_button = QPushButton',
           'self.result_ready_package_button = QPushButton',
           'self.result_release_preparation = QPushButton',
           'self.result_windows_test = QPushButton',
           'self.result_support_button = QPushButton',
           'self.result_home_button = QPushButton',
           'self.recovery_button = QPushButton')
    source = '\n'.join(statements)
    for connection in (
        'self.category_choice.currentTextChanged.connect(self._changed_category)',
        'self.app_choice.currentTextChanged.connect(self._changed_app)',
        'self.tools_check_button.clicked.connect(self._check_tools)',
        'self.theme.currentIndexChanged.connect(self._apply_theme)',
        'self.cancel_button.clicked.connect(self._cancel_safe_operation)',
        'self.pause_button.clicked.connect(self._toggle_operation_pause)',
        'self._control_timer.timeout.connect(self._refresh_operation_control)',
        'self.result_input_button.clicked.connect(self._retry_with_project_input)',
        'self.result_ready_package_button.clicked.connect(self._resume_ready_package)',
        'self.result_release_preparation.clicked.connect(self._open_release_preparation)',
        'self.result_windows_test.clicked.connect(self._open_result_windows_test)',
        'self.result_support_button.clicked.connect(self._save_support_report)',
        'self.result_home_button.clicked.connect(self._open_dashboard)',
        'self.recovery_button.clicked.connect(self._open_recovery)',
    ):
        assert connection in source
    assert 'self.result_description.setReadOnly(True)' in statements
    assert 'self.cancel_button.setVisible(False)' in statements
    assert 'self.result_panel.setVisible(False)' in statements


def test_init_calls_builders_before_stage_setup_and_keeps_navigation_heading():
    source = (ROOT / 'main.py').read_text(encoding='utf-8')
    tree = ast.parse(source)
    init = next(n for cls in tree.body if isinstance(cls, ast.ClassDef) and cls.name == 'MainWindow'
                for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == '__init__')
    statements = [ast.unparse(node) for node in init.body]
    heading = statements.index('heading_row, heading_subrow = initialize_window_heading(self, layout)')
    controls = statements.index('initialize_window_selectors_and_result(self, layout, heading_subrow)')
    assert heading < controls
    navigation = statements.index('initialize_navigation_workspace(self, layout, heading_row)')
    assert controls < navigation
    navigation_tree = ast.parse((ROOT / 'src/ui/main_navigation_workspace.py').read_text(encoding='utf-8'))
    navigation_func = next(n for n in navigation_tree.body if isinstance(n, ast.FunctionDef) and n.name == 'initialize_navigation_workspace')
    assert any(ast.unparse(n) == 'heading_row.insertWidget(1, self.compact_navigation_button)' for n in navigation_func.body)
    assert source.count('initialize_window_heading(self, layout)') == 1
    assert source.count('initialize_window_selectors_and_result(self, layout, heading_subrow)') == 1


def test_new_module_does_not_import_main_or_create_github_side_effects():
    tree = ast.parse((ROOT / 'src/ui/main_window_chrome.py').read_text(encoding='utf-8'))
    imports = [alias.name for node in tree.body if isinstance(node, ast.Import) for alias in node.names]
    imports += [node.module for node in tree.body if isinstance(node, ast.ImportFrom)]
    assert 'main' not in imports
    assert not any(isinstance(node, ast.Call) for node in tree.body)
