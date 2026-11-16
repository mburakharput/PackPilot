from journal_log_style import line_style


def test_colored_event_status_and_stage_headings():
    assert line_style('Testler tamamlandı') == ('#2eb875', True)
    assert line_style('PROJECT_TESTS_FAILED=1') == ('#e65e6d', True)
    assert line_style('[3] Projede tanımlı testler') == ('#e3b447', True)
    assert line_style('Paket hazırlanıyor') == (None, False)
    assert line_style('ERROR: build failed') == ('#e65e6d', True)
