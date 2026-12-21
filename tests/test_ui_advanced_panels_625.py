from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "\n".join(
    (ROOT / filename).read_text(encoding="utf-8-sig")
    for filename in ('main.py', 'src/ui/main_page_builders.py', 'src/ui/source_tool_controls.py')
)


def test_source_advanced_profile_controls_are_grouped():
    assert "setObjectName('sourceAdvancedToggle')" in SOURCE
    assert "setObjectName('sourceAdvancedPanel')" in SOURCE
    assert 'source_advanced_form.addLayout(publisher_row)' in SOURCE
    assert 'source_advanced_form.addWidget(self.publisher_owner_button)' in SOURCE
    assert 'version_actions.addWidget(self.version, 1)' in SOURCE
    assert 'version_actions.addWidget(self.suggest_version_button)' in SOURCE
    assert 'source_form.addLayout(source_row)' in SOURCE


def test_no_empty_signing_advanced_panel_or_dead_toggle():
    assert "setObjectName('signingAdvancedToggle')" not in SOURCE
    assert "setObjectName('signingAdvancedPanel')" not in SOURCE
    assert "register.setToolTip(" in SOURCE
    assert 'self.sign_button.clicked.connect(self._sign_package)' in SOURCE
    assert 'generate.clicked.connect(self._generate_key)' in SOURCE


def test_advanced_toggles_use_shared_arrow_and_visibility_handler():
    assert "profile_heading('Windows Yayıncısı')" in SOURCE
    assert "publisher_layout.addWidget(self.settings_publisher_name)" in SOURCE
    assert "setObjectName('buildAdvancedToggle')" in SOURCE
    assert 'pane.setVisible(checked)' in SOURCE
    assert 'toggle.setArrowType(Qt.DownArrow if checked else Qt.RightArrow)' in SOURCE
