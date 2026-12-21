"""PackPilot main window integrated tool pages — extracted without changing method bodies."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QVBoxLayout, QPushButton, QSizePolicy
from catalog import APPLICATIONS
from operation_queue_dialog import OperationQueueDialog
from windows_test_center_dialog import WindowsTestCenterDialog

class IntegratedToolPagesMixin:
    def _install_integrated_tool_pages(self):
        """Embed the existing tools in the main stage stack, not top-level dialogs.

        Reuse their existing action handlers and workers without changing
        signing, publishing, or Windows execution permissions.
        """
        for label, hint, button, attr in (
            ('İşlem Kuyruğu', 'Kaynak kontrolü ve yerel test paketleri; imza ve yayın yok.',
             self.operation_queue_button, '_queue_page'),
            ('Windows Test Merkezi', 'Kurulum testleri ve bağımsız kanıt doğrulaması.',
             self.windows_test_button, '_windows_test_page'),
        ):
            page = QWidget(self.stage_stack)
            page_layout = QVBoxLayout(page)
            page_layout.setContentsMargins(0, 0, 0, 0)
            back = QPushButton('← Ana Sayfaya dön')
            back.setObjectName('secondaryButton')
            back.setMaximumWidth(220)
            back.clicked.connect(self._open_dashboard)
            page_layout.addWidget(back)
            back.hide()
            if attr == '_queue_page':
                # App list is populated only after the main UI has been constructed.
                # Use a temporary safe ID; the selected project is synced on open.
                initial_app_id = APPLICATIONS.get(self.app_choice.currentText(), '')
                tool = OperationQueueDialog(initial_app_id, page)
                self._queue_dialog = tool
                tool.use_embedded_navigation()
            else:
                tool = WindowsTestCenterDialog(page)
                self._windows_test_dialog = tool
                tool.independent_profile = self.config.get('windows_test_runner_profile', '')
                tool.independent_profile_changed.connect(self._save_independent_test_profile)
                tool.release_requested.connect(self._resume_release_from_windows_test)
            tool.setWindowFlags(Qt.Widget)
            tool.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            from adaptive_content import scrollable_content
            page_layout.addWidget(scrollable_content(tool, page), 1)
            tool.show()
            self.stage_stack.addWidget(page)
            self.stage_titles.append(label)
            self.stage_hints.append(hint)
            self.stage_panels.append((button, page))
            setattr(self, attr, page)
        from operation_history_dialog import OperationHistoryDialog
        from release_status_panel_dialog import ReleaseStatusPanelDialog
        for label, widget_class, attr in (
            ('İşlem Geçmişi ve Kanıt Merkezi', OperationHistoryDialog, '_history_page'),
            ('Sürüm Durumu ve Yayına Hazırlık', ReleaseStatusPanelDialog, '_release_status_page'),
        ):
            page = QWidget(self.stage_stack)
            page_layout = QVBoxLayout(page)
            page_layout.setContentsMargins(0, 0, 0, 0)
            back = QPushButton('← Ana Sayfaya dön')
            if attr == '_history_page':
                self.history_page_back_button = back
                back.clicked.connect(self._history_back)
            else:
                back.clicked.connect(self._open_dashboard)
            page_layout.addWidget(back)
            back.hide()
            tool = widget_class(self._queue_dialog.queue.path, parent=page)
            tool.setWindowFlags(Qt.Widget)
            tool.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            from adaptive_content import scrollable_content
            page_layout.addWidget(scrollable_content(tool, page), 1)
            tool.show()
            self.stage_stack.addWidget(page)
            self.stage_titles.append(label)
            self.stage_hints.append(label)
            self.stage_panels.append((back, page))
            setattr(self, attr, page)
            setattr(self, attr + '_widget', tool)
        open_test = QPushButton('Seçili paketi Windows Test Merkezi’nde aç')
        self.history_windows_test_button = open_test
        open_test.clicked.connect(self._open_selected_history_artifact_in_windows_test)
        self._history_page.layout().insertWidget(2, open_test)
        self._queue_dialog.embedded_history_callback = self._open_history_page
        self._queue_dialog.embedded_release_callback = self._open_release_status_page
