"""Expert Mode card routes and their shared custom stage marks."""
import pytest
from PySide6.QtWidgets import QApplication

from expert_chooser_card import ExpertStageMark, STAGE_MARKS
from expert_stage_layout import STAGES


def test_each_stage_has_its_own_mark():
    assert set(STAGE_MARKS) == {route for _, route, _, _ in STAGES}
    assert len(set(STAGE_MARKS.values())) == len(STAGES)


@pytest.mark.parametrize('width', [680, 1100])
def test_cards_open_matching_stage_and_share_its_mark(monkeypatch, width):
    import main

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(main.MainWindow, '_load_config', lambda _: {'usage_mode': 'manual'})
    monkeypatch.setattr(main.MainWindow, '_save_config', lambda _: None)
    window = main.MainWindow()
    try:
        window.resize(width, 720)
        window.show()
        window._open_expert_overview()
        app.processEvents()
        cards = window.expert_stage_cards
        grid = window.expert_stage_grid
        assert grid.getItemPosition(grid.indexOf(cards[0])) == (0, 0, 1, 1)
        assert window._expert_card_columns == (1 if width == 680 else 2)
        for card, (index, route, name, _) in zip(cards, STAGES):
            assert card.accessibleName() == name
            assert card.icon().isNull()
            assert card.mark.route == route
            card.click()
            app.processEvents()
            assert window.stage_stack.currentIndex() == index
            heading_mark = window.stage_stack.currentWidget().findChild(
                ExpertStageMark, 'expertStageHeadingIcon')
            assert heading_mark and heading_mark.route == card.mark.route
            window.theme.setCurrentIndex(1 - window.theme.currentIndex())
            assert heading_mark.dark == card.mark.dark == (window.theme.currentIndex() == 0)
            window._open_expert_overview()
            app.processEvents()
    finally:
        window.close()
        app.processEvents()
