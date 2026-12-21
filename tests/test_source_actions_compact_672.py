from pathlib import Path
SOURCE = ("\n".join((
    (Path(__file__).resolve().parents[1] / "main.py").read_text(encoding="utf-8"),
    (Path(__file__).resolve().parents[1] / 'src/packaging/expert_action_catalog.py').read_text(encoding="utf-8"),
    (Path(__file__).resolve().parents[1] / 'src/ui/expert_stage_controls.py').read_text(encoding="utf-8"),
    (Path(__file__).resolve().parents[1] / 'src/ui/expert_stage_layout.py').read_text(encoding="utf-8"),
    (Path(__file__).resolve().parents[1] / 'src/ui/source_tool_controls.py').read_text(encoding="utf-8"),
)))

def test_source_primary_and_optional_tools_are_both_reachable():
    stage = (Path(__file__).resolve().parents[1] / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
    assert "('Yönetilen GitHub Kaynak İşi Oluştur', 'source')" in (
        Path(__file__).resolve().parents[1] / 'src/packaging/expert_action_catalog.py').read_text(encoding='utf-8')
    assert 'source_actions.setColumnStretch(0, 1)' in SOURCE
    assert 'self._responsive_grids.append((source_actions, [self.sync_button, self.go]))' in SOURCE
    assert "first.setParent(host.stage_panels[index][1])" in stage
    assert "section['primary'].addLayout(action_row)" in stage
    assert "action_row.addWidget(toggle)" in stage
    assert "body.hide()" in stage

def test_source_buttons_keep_actions():
    assert "self.sync_button.clicked.connect(self._sync)" in SOURCE
    assert "self.go.clicked.connect(self._check_expert_source)" in SOURCE
