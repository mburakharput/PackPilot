"""Release Center shares the Expert chooser layout and routes locally."""
import pytest
from PySide6.QtWidgets import QApplication, QLabel, QSizePolicy


@pytest.mark.parametrize('width,columns', [(1050, 2), (680, 1)])
def test_release_overview_layout(monkeypatch, width, columns):
    import main
    from release_center_panel import ReleaseCenterPanel

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(main.MainWindow, '_load_config', lambda _: {'usage_mode': 'manual'})
    monkeypatch.setattr(main.MainWindow, '_save_config', lambda _: None)
    monkeypatch.setattr(ReleaseCenterPanel, '_refresh_github_repositories', lambda _: None)
    window = main.MainWindow()
    try:
        window.resize(width, 680)
        window.show()
        window._open_release_center()
        app.processEvents()
        panel = window.release_center_panel
        assert window.section_navigation.isVisible()
        assert window.section_heading.text() == 'Yayın Merkezi'
        assert len(panel.home_buttons) == 4
        featured = panel.home_buttons[0]
        assert panel.home_grid.getItemPosition(panel.home_grid.indexOf(featured)) == (0, 0, 1, 1)
        cue = featured.findChild(QLabel, 'expertChooserArrow')
        assert cue.sizePolicy().verticalPolicy() == QSizePolicy.Fixed
        assert cue.height() < featured.height() // 2
        window._refresh_section_navigation('release-center', 'publish-home')
        assert window.section_tabs_scroll.isHidden()
        body = panel.tabs.widget(panel.home_tab_index).widget()
        assert panel.home_application.parentWidget() is body
        assert panel.home_application.isVisible()
        assert 200 <= panel.home_application.width() <= body.contentsRect().width()
        assert body.mapToGlobal(body.rect().topLeft()).y() < panel.home_application.mapToGlobal(
            panel.home_application.rect().topLeft()).y()
        assert panel.home_application.mapToGlobal(panel.home_application.rect().bottomLeft()).y() < (
            featured.mapToGlobal(featured.rect().topLeft()).y())
        panel.home_buttons[1].click()
        app.processEvents()
        assert panel.tabs.currentIndex() == panel.source_publish_index
        assert not window.section_navigation.isVisible()
        assert not panel.home_application.isVisible()
        assert window.usage_mode == 'manual'
        panel.show_home()
        assert window.section_navigation.isVisible()
        assert panel.home_application.isVisible()
        window.stage_stack.setCurrentIndex(window.dashboard_page_index)
        window._mark_primary_navigation('home')
        assert not panel.home_application.isVisible()
    finally:
        window.close()
        app.processEvents()
