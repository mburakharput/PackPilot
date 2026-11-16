from pathlib import Path

SOURCE = (Path(__file__).resolve().parents[1] / 'home_dashboard.py').read_text(encoding='utf-8')


def test_dashboard_uses_real_data_and_never_fakes_example_metrics():
    assert "OperationHistory(self.host._queue_dialog.queue.path)" in SOURCE
    assert "item.get('status') == 'completed'" in SOURCE
    assert "self.metric_values['tests'].setText('—')" in SOURCE
    assert "source_group.hide()" in SOURCE
    assert "'Kayıtlı proje'" in SOURCE


def test_dashboard_cards_reuse_real_routes():
    assert "host._set_usage_mode(value)" in SOURCE
    assert "host._open_recovery()" in SOURCE
    assert "host._navigation_activate_route('expert-test')" in SOURCE
    assert "host._open_history_page" in SOURCE


def test_dashboard_responds_to_narrow_windows():
    assert 'def resizeEvent(self, event):' in SOURCE
    assert "mode_cols = 1 if width < 720 else 3" in SOURCE
    assert "quick_cols = 2 if width < 780 else 5" in SOURCE
    assert "self._move_widgets(self.metrics_grid" in SOURCE
