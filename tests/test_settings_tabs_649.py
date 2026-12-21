from pathlib import Path

SOURCE = "\n".join(
    (Path(__file__).resolve().parents[1] / filename).read_text(encoding="utf-8-sig")
    for filename in ('main.py', 'src/ui/main_page_builders.py')
)

def test_settings_categories_are_separate_tabs():
    assert "self.settings_tabs = tabs" in SOURCE
    assert "tabs.addTab(appearance_scroll, 'Görünüm')" in SOURCE
    assert "tabs.addTab(publisher_page, 'Geliştirici Profili')" in SOURCE
    assert "tabs.addTab(tools_scroll, 'Gerekli Araçlar')" in SOURCE

def test_settings_save_is_outside_scroll_area():
    segment = SOURCE.split('def _build_settings_page(self, setup_row):', 1)[1].split('def _open_settings(self):', 1)[0]
    assert 'outer.addWidget(tabs, 1)' in segment
    assert "save = QPushButton('Ayarları kaydet')" in segment
    assert 'outer.addLayout(footer)' in segment
    assert segment.index('tabs.addTab(tools_scroll') < segment.index('outer.addLayout(footer)')

def test_publisher_saves_are_explicit_and_tools_reused():
    assert "repo_button.clicked.connect(lambda: self._save_settings_publisher(False))" in SOURCE
    assert "owner_button.clicked.connect(lambda: self._save_settings_publisher(True))" in SOURCE
    assert 'tools_layout.addWidget(self.tools_button)' in SOURCE
    assert 'tools_layout.addLayout(setup_row)' in SOURCE
