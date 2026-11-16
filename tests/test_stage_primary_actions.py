"""Behavior checks for the common stage surface; run during final acceptance."""
import os
from types import SimpleNamespace
import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
pytest.importorskip('PySide6')
from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout, QStackedWidget, QPushButton, QLabel, QLineEdit
from expert_stage_layout import create_stage, STAGES


@pytest.fixture
def surface():
    app = QApplication.instance() or QApplication([])
    window = QWidget()
    navigation = QVBoxLayout(window)
    host = SimpleNamespace(stage_panels=[], stage_titles=[], stage_hints=[],
        _responsive_grids=[], _expert_stage_sections={}, stage_stack=QStackedWidget(window), visits=[])
    host._navigation_activate_route = host.visits.append
    for index in range(8):
        create_stage(host, navigation, 'unused legacy title', [])
    yield app, window, host
    window.close()
    window.deleteLater()
    app.processEvents()


def test_every_stage_has_the_same_order_and_collapsed_tools(surface):
    _, _, host = surface
    for index, section in host._expert_stage_sections.items():
        panel = host.stage_panels[index][1]
        labels = [item.text() for item in panel.findChildren(QLabel)]
        assert 'KAYNAK KİMLİĞİ VE DURUM' in labels
        if section['route'] == 'expert-customize':
            assert section['toggle'] is None
            assert 'TEMEL İŞLEM' not in labels
        else:
            assert labels.index('KAYNAK KİMLİĞİ VE DURUM') < labels.index('TEMEL İŞLEM')
            assert not section['toggle'].isChecked()
        assert section['advanced_widget'].isHidden()
        assert not panel.findChildren(QLineEdit)


def test_disclosure_never_runs_or_enables_an_operation(surface):
    _, _, host = surface
    section = host._expert_stage_sections[3]
    action = QPushButton('Derle')
    action.setEnabled(False)
    calls = []
    action.clicked.connect(lambda: calls.append('build'))
    section['advanced'].addWidget(action)
    section['toggle'].click()
    assert not section['advanced_widget'].isHidden()
    assert not action.isEnabled()
    assert calls == []
    section['toggle'].click()
    assert section['advanced_widget'].isHidden()
    assert calls == []


def test_previous_next_follow_visible_stage_order_without_running_actions(surface):
    _, _, host = surface
    for position, (index, route, _, _) in enumerate(STAGES):
        panel = host.stage_panels[index][1]
        footer = panel.layout().itemAt(panel.layout().count() - 1).layout()
        previous, following = footer.itemAt(0).widget(), footer.itemAt(2).widget()
        assert previous.isEnabled() == (position > 0)
        assert not following.isEnabled()
        assert following.property('navigationAvailable') == (position < len(STAGES) - 1)
        before = list(host.visits)
        following.click()
        assert host.visits == before
        if following.property('navigationAvailable'):
            # The stage evidence gate is tested separately. Verify the footer's
            # destination once that gate has enabled navigation.
            following.setEnabled(True)
            following.click()
            assert host.visits[-1] == STAGES[position + 1][1]
