"""A live journal explains observed work; it never invents completion."""
from active_operation_status import observed_work


def test_project_test_case_reports_actual_name():
    line = 'tests/test_dual_studio_1.py::DualEditorTests::test_save PASSED [ 12%]'
    assert observed_work(line) == 'Test çalışıyor: test_dual_studio_1.py · DualEditorTests::test_save'


def test_native_file_start_reports_actual_file():
    assert observed_work('[20/163] %12 test_dual_studio_1.py') == 'Test dosyası çalışıyor: test_dual_studio_1.py'


def test_source_copy_reports_actual_file_count():
    assert observed_work('PACKAGING_PROGRESS={"phase":"source-copy","completed":50,"total":100,"files_completed":2,"files_total":4}') == 'Kaynak kopyalanıyor: 2/4 dosya'


def test_no_fake_status_for_unrecognized_line():
    assert observed_work('random output that is not a real status') is None


def test_project_context_and_stages():
    assert observed_work('PROJECT_TEST_CONTEXT={"command_index":2,"command_count":4}') == 'Test komutu 2/4 çalışıyor'
    assert observed_work('[2] Proje türünü kontrol et') == 'Proje türünü kontrol et'
