"""Regression for hidden/copyable records after a source inspection."""
from journal_log_source import select_journal_lines
from journal_diagnostics import visible_log


def test_stale_source_flag_does_not_hide_operation_log():
    operation = ['[1] Kaynak hazırlanıyor', 'PyInstaller: collecting modules']
    assert select_journal_lines(operation, [], True) == operation
    assert 'PyInstaller' in visible_log(select_journal_lines(operation, (), True))


def test_active_inspection_uses_its_own_evidence_when_present():
    operation = ['Prior operation diagnostic']
    inspection = ['GitHub kaynak incelemesi başladı.']
    assert select_journal_lines(operation, inspection, True) is inspection
    assert select_journal_lines(operation, inspection, False) is operation


def test_copy_selection_is_lossless_and_does_not_mutate():
    operation = ['raw output', 'PACKAGING_PROGRESS={"completed":5}']
    assert '\n'.join(select_journal_lines(operation, (), True)) == '\n'.join(operation)
    assert operation == ['raw output', 'PACKAGING_PROGRESS={"completed":5}']


def test_missing_logs_do_not_invent_evidence():
    assert select_journal_lines([], [], True) == []
