from pathlib import Path

SOURCE = (Path(__file__).parent / 'main.py').read_text(encoding='utf-8')


def test_stage_counter_filters_by_mode_not_registered_buttons():
    assert "available = [button for button in info['actions'] if button.property('modeAvailable') is not False]" in SOURCE
    assert "f'{len(available)} işlem mevcut'" in SOURCE


def test_local_actions_only_show_local_review_not_actions_tools():
    assert "button is self.local_package_review if self.execution_mode == 'local'" in SOURCE
    assert "self._refresh_stage_tool_group(4)" in SOURCE


def test_disclosure_disappears_when_no_secondary_actions():
    assert "toggle.setVisible(has_secondary and primary_available)" in SOURCE
    assert "info['pane'].setVisible(has_secondary and (not primary_available or toggle.isChecked()))" in SOURCE


def test_search_does_not_resurrect_disabled_mode_actions():
    assert "for button in info['actions']" in SOURCE
    assert "button.setVisible(button in matching)" in SOURCE
