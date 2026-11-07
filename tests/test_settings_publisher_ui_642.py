from pathlib import Path
SRC = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')

def test_publisher_in_settings_not_source_form():
    assert "publisher_layout.addWidget(QLabel('Windows yayıncısı · Seçili depo'))" in SRC
    assert 'source_form.addWidget(self.source_advanced_toggle)' not in SRC
    assert 'source_form.addWidget(self.source_advanced_panel)' not in SRC
    assert 'self._save_owner_publisher_profile()' in SRC
    assert 'self._save_publisher_profile()' in SRC

def test_secondary_actions_are_readable_buttons():
    assert 'secondary_toggle = QPushButton(panel)' in SRC
    assert "secondary_toggle.setMinimumHeight(38)" in SRC
    assert "secondary_toggle.setProperty('secondaryCount'" in SRC
    assert "toggle.objectName() == 'secondaryActionsToggle'" in SRC

def test_no_signing_or_release_change():
    assert "self.sign_button.clicked.connect(self._sign_package)" in SRC
    assert "self._save_config()" in SRC
