"""Real Qt behavior checks for equal-size chooser cards and responsive queue."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import pytest
pytest.importorskip('PySide6')
from PySide6.QtWidgets import QApplication, QLabel
from expert_chooser_card import ExpertChooserCard
from operation_queue_dialog import OperationQueueDialog

@pytest.fixture(scope='module')
def app():
    return QApplication.instance() or QApplication([])

def test_expert_card_uniform_size(app):
    source = ExpertChooserCard('expert-source', 'Kaynak Yönetimi', dark=True)
    config = ExpertChooserCard('expert-config', 'Proje Yapılandırması', dark=True)
    try:
        assert source.height() == config.height() == 80
        assert source.mark.width() == config.mark.width() == 36
        assert source.findChild(QLabel, 'expertChooserStart') is None
        assert config.findChild(QLabel, 'expertChooserStart') is None
    finally:
        source.close()
        config.close()

def test_queue_reflows_and_avoids_duplicate_tabs(app, tmp_path):
    panel = OperationQueueDialog('rundows', queue_path=tmp_path/'queue.json')
    try:
        panel.resize(1040, 680)
        panel.show()
        app.processEvents()
        assert panel._queue_columns == 3
        assert panel._enqueue_grid.itemAtPosition(0, 2).widget() is panel.package_button
        panel.resize(600, 700)
        app.processEvents()
        assert panel._queue_columns == 1
        assert panel._enqueue_grid.itemAtPosition(2, 0).widget() is panel.package_button
        panel.use_embedded_navigation()
        assert panel.history_button.isHidden()
        assert panel.release_status_button.isHidden()
    finally:
        panel.close()
        app.processEvents()
