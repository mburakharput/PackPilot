from pathlib import Path

SOURCE = ("\n".join((
    (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8'),
    (Path(__file__).resolve().parents[1] / 'src/ui/source_tool_controls.py').read_text(encoding='utf-8'),
)))


def test_build_advanced_toggle_is_collapsible_and_closed_by_default():
    assert "self.build_advanced_toggle.setChecked(False)" in SOURCE
    assert "self.build_advanced_panel.setVisible(False)" in SOURCE
    assert "self.build_advanced_toggle.toggled.connect(" in SOURCE


def test_build_advanced_keeps_regular_build_and_review_visible():
    assert 'self.package.setVisible(False)' in SOURCE
    assert "QPushButton('Test paketi hazırla')" in SOURCE
    assert "QPushButton('Dosyaları al ve kontrol et')" in SOURCE
    assert 'build_form.addWidget(self.playlist_review)' in SOURCE
    assert 'autoSignOption' not in SOURCE


def test_build_advanced_contains_paths_and_capability():
    assert 'advanced_form.addWidget(self.install_path_hint)' in SOURCE
    assert 'advanced_form.addWidget(self.capability)' in SOURCE
    assert 'advanced_form.addLayout(output_row)' in SOURCE
    assert 'advanced_form.addWidget(self.output_open_button)' in SOURCE
