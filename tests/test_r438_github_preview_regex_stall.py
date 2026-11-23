"""Regression for a Qt GUI-thread stall while parsing GitHub preview output."""
import time

from active_operation_status import observed_work, is_test_execution_event


def test_long_git_preview_lines_are_rejected_without_regex_backtracking():
    # A PR preview can include long arbitrary content that happens to contain
    # many "test_" fragments. It must not be parsed as pytest output.
    input_lines = (
        "test_" * 5000,
        "paths/" + "test_" * 5000,
        "test_" * 5000 + "::unmatched_case",
        "test_" * 5000 + ".py::FakeCase",
    )
    start = time.perf_counter()
    for line in input_lines:
        assert observed_work(line) is None
        assert not is_test_execution_event(line)
    assert time.perf_counter() - start < 0.5


def test_valid_pytest_node_id_still_reports_actual_case():
    line = r"tests\test_sample.py::Case::test_case PASSED [ 50%]"
    assert observed_work(line) == "Test çalışıyor: test_sample.py · Case::test_case"
    assert is_test_execution_event(line)
