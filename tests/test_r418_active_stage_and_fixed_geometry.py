"""r418 regression: active test footer and fixed journal layout."""
from pathlib import Path
from active_operation_status import source_test_stage, is_test_execution_event, observed_work
from journal_responsive_metrics import journal_height

ROOT = Path(__file__).resolve().parents[1]

def test_test_only_stage_transition_is_observed():
    assert source_test_stage('[2] Proje türünü ve yapılandırmayı kontrol et') == 2
    assert source_test_stage('[1] Kaynak dosyaları hazırlanıyor') == 1
    assert is_test_execution_event('PROJECT_TESTS_STARTED=project-recipe')
    assert is_test_execution_event('Test komutu 1/1: python.exe · pytest')
    assert is_test_execution_event('tests/test_bundled_tools.py::ResolverTests::test_bundle PASSED [ 9%]')
    assert not is_test_execution_event('PACKAGING_PROGRESS={"phase":"source-copy","completed":20,"total":30}')
    assert not is_test_execution_event('Çalışma kopyasının SHA-256 değerleri doğrulanıyor.')
    assert observed_work('tests/test_bundled_tools.py::ResolverTests::test_bundle PASSED [ 9%]').startswith('Test çalışıyor:')

def test_detail_mode_cannot_resize_outer_journal():
    for count in (0, 1, 2, 5, 8):
        for height in (480, 600, 768, 1080):
            assert journal_height(count, detail=True, window_height=height) == journal_height(count, detail=False, window_height=height)

def test_gui_worker_consumes_observed_test_stage_without_stale_source():
    worker = (ROOT / 'src/runner/worker_event_handlers.py').read_text(encoding='utf-8')
    assert "self.progress_stage_count.setText('Aşama 2 / 2')" in worker
    assert "self.progress_phase_title.setText('Proje testleri çalıştırılıyor')" in worker
    assert 'self.progress_estimate_hint.clear()' in worker
    assert 'self.progress_estimate_hint.setText(active_work)' in worker
