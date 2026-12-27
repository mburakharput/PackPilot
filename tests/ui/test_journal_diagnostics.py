from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path
from journal_diagnostics import build_diagnostic, diagnostic_summary, journal_visible, visible_log


def test_typescript_error_keeps_precise_location_and_code():
    records = ['[3] Testler', 'app/dinleme-sinavi/page.tsx(229,30): error TS2339: Property \'destroy\' does not exist on type \'PDFDocumentProxy\'.',
               'RuntimeError: Test komutu 2 başarısız oldu (kod 2)']
    data = build_diagnostic(records)
    assert (data.path, data.line, data.column, data.code) == ('app/dinleme-sinavi/page.tsx',229,30,'TS2339')
    summary = diagnostic_summary(records)
    for token in ('app/dinleme-sinavi/page.tsx', '229', '30', 'TS2339', 'destroy'):
        assert token in summary


def test_msvc_and_java_errors():
    assert build_diagnostic(['src\\main.cpp(49): error C2143: syntax error']).code == 'C2143'
    java = build_diagnostic(['src/Main.java:18: error: cannot find symbol'])
    assert (java.line,java.code) == (18, 'Derleme hatası')


def test_unknown_errors_never_invent_location():
    assert diagnostic_summary(['Test başarısız (kod 2)']) is None
    assert diagnostic_summary(['PACKAGING_PROGRESS={"phase":"copy"}']) is None


def test_progress_and_noisy_lines_hidden_but_raw_preserved():
    lines = ['[1] Kaynakları hazırla', 'PACKAGING_PROGRESS={"completed":1}',
             'npm warn deprecated abc', 'app/page.tsx(3,2): error TS2339: problem',
             '[2] Testleri çalıştır']
    assert 'PACKAGING_PROGRESS' not in visible_log(lines, 'important')
    assert 'npm warn' not in visible_log(lines, 'important')
    assert 'TS2339' in visible_log(lines, 'important')
    assert visible_log(lines, 'all') == '\n'.join(lines)
    assert 'TS2339' in visible_log(lines, 'errors')
    assert '[1]' not in visible_log(lines, 'errors')


def test_filter_wiring_and_result_summary():
    source = (read_window_sources(contract_anchor(__file__)) + '\n' + (Path(__file__).parents[2] / 'src/ui/operation_journal_setup.py').read_text('utf-8') + '\n' + (Path(__file__).parents[2] / 'src/runner/worker_result_details.py').read_text('utf-8'))
    assert 'journalLogFilter' in source
    assert "self.log_filter.addItem('Tüm teknik kayıtlar', 'all')" in source
    assert 'diagnostic_summary' in source
    assert "complete_log = select_journal_lines(" in source
    assert "from journal_log_source import select_journal_lines" in source
