from pathlib import Path
import time
import os
import pytest

from operation_result_summary import (recent_artifact, result_text, stage_summary,
                                      append_stage_summary, friendly_failure,
                                      automatic_result_text)


def test_new_output_only(tmp_path):
    old = tmp_path / 'old.exe'
    old.write_bytes(b'old')
    # Explicit modification times avoid platform clock/FS-resolution differences.
    started = time.time() - 10
    os.utime(old, (started - 30, started - 30))
    assert recent_artifact(tmp_path, started) is None
    new = tmp_path / 'new.zip'
    new.write_bytes(b'new')
    os.utime(new, (started + 5, started + 5))
    assert recent_artifact(tmp_path, started) == str(new)


def test_never_claim_success_for_error(tmp_path):
    assert 'başarısız' in result_text(1, tmp_path, None)
    assert 'resmî yayın onayı değildir' in result_text(0, tmp_path, None)
    assert 'new.zip' in result_text(0, tmp_path, str(tmp_path / 'new.zip'))


def test_cancelled_operation_summary_never_claims_failure_or_success(tmp_path):
    summary = result_text(130, tmp_path, None)
    assert 'durduruldu' in summary
    assert 'başarı veya yeni paket varsayılmıyor' in summary.casefold()


def test_main_ui_has_result_panel():
    source = "\n".join(
        (Path(__file__).resolve().parents[2] / filename).read_text(encoding="utf-8-sig")
        for filename in ('main.py', 'src/release/release_workflow_actions.py', 'src/runner/worker_event_handlers.py', 'src/runner/worker_operation_start.py')
    )
    assert "self.result_panel.setVisible(False)" in source
    assert "getattr(self, 'operation_kind', None)" in source
    finished = (Path(__file__).resolve().parents[2] / 'src/runner/worker_event_handlers.py').read_text(encoding='utf-8').split('    def _finished(self, result):', 1)[1].split('    def ', 1)[0]
    assert 'self.stage_stack.setCurrentWidget(self.result_panel)' not in finished
    assert 'self._journal_report_ready = True' in finished
    assert 'self.result_description.setPlainText(compact_result_display(summary))' in finished
    assert 'self.result_folder_button.setVisible(result == 0 and artifact is not None)' in finished


def test_actions_zip_import_success_is_not_wrongly_called_missing_package(tmp_path):
    summary = result_text(0, tmp_path, None, 'actions_zip_import')
    assert 'ZIP içe aktarma' in summary
    assert 'yeni paket dosyası doğrulanamadı' not in summary
    assert 'yayın uygunluğunu doğrulamaz' in summary

def test_actions_zip_import_failure_is_not_success(tmp_path):
    summary = result_text(2, tmp_path, None, 'actions_zip_import')
    assert 'başarısız' in summary
    assert 'tamamlandı' not in summary

def test_regular_build_still_requires_new_artifact(tmp_path):
    assert 'paket dosyası doğrulanamadı' in result_text(0, tmp_path, None)


def test_setup_review_success_has_accurate_status(tmp_path):
    summary = result_text(0, tmp_path, None, 'actions_setup_review')
    assert 'başarıyla tamamlandı' in summary
    assert 'paket dosyası doğrulanamadı' not in summary
    assert 'imza ve yayın onayı' in summary

def test_setup_review_failure_does_not_claim_success(tmp_path):
    summary = result_text(2, tmp_path, None, 'actions_setup_review')
    assert 'başarısız' in summary
    assert 'başarıyla tamamlandı' not in summary

def test_gui_final_result_status_colored():
    source = "\n".join(
        (Path(__file__).resolve().parents[2] / filename).read_text(encoding="utf-8-sig")
        for filename in ('main.py', 'src/release/release_workflow_actions.py', 'src/runner/worker_event_handlers.py', 'src/runner/worker_operation_start.py')
    )
    from worker_operation_classification import classify_operation
    root = Path(__file__).resolve().parents[2]
    assert classify_operation(['python', str(root / 'src/github/actions_setup_review.py')], root).kind == 'actions_setup_review'
    assert 'self.operation_kind = operation.kind' in source
    assert "QColor('#48d597' if result == 0 else '#eab308' if result == 130 else '#f87171')" in (root / 'src/runner/worker_event_handlers.py').read_text(encoding='utf-8')
    assert 'final_detail = message +' in (root / 'src/runner/worker_event_handlers.py').read_text(encoding='utf-8')
    assert "self.operation_log_lines.extend(('', final_detail))" in (root / 'src/runner/worker_event_handlers.py').read_text(encoding='utf-8')


def test_sign_without_new_exe_is_not_marked_missing(tmp_path):
    summary = result_text(0, tmp_path, None, 'local_sign')
    assert 'yeni bir Setup üretilmesi beklenmez' in summary
    assert 'doğrulanamadı' not in summary

def test_managed_job_inspection_does_not_expect_build(tmp_path):
    summary = result_text(0, tmp_path, None, 'managed_release_check')
    assert 'yeni Setup üretilmesi beklenmez' in summary


def test_observed_workflow_stages_are_summarized_without_inventing_later_steps():
    messages = [
        '[1] Kaynakları GitHub’dan al / güncelle',
        '[2] Kaynakları ve sürümü doğrula',
        '[3] Yerel test paketini oluştur',
    ]
    stages = stage_summary(messages, 1)
    assert [stage['status'] for stage in stages] == ['Tamamlandı', 'Tamamlandı', 'Başarısız']
    assert stages[-1]['title'] == 'Projede tanımlı testleri çalıştır ve sonuçlarını doğrula'
    assert 'İmza' not in append_stage_summary('Özet', messages, 1)


def test_successful_and_cancelled_stage_statuses_are_explicit():
    messages = ['[1] Kaynakları güvenli kopyala', '[2] Testleri çalıştır']
    assert [item['status'] for item in stage_summary(messages, 0)] == ['Tamamlandı', 'Tamamlandı']
    assert [item['status'] for item in stage_summary(messages, 130)] == ['Tamamlandı', 'Durduruldu']


def test_running_workflow_shows_current_and_waiting_stages():
    messages = ['[1] Kaynakları GitHub’dan al / güncelle', '[2] Kaynakları ve sürümü doğrula']
    stages = stage_summary(messages, None, ['Kaynakları hazırla', 'Kaynağı doğrula', 'Paket oluştur'])
    assert [item['status'] for item in stages] == ['Tamamlandı', 'Çalışıyor', 'Bekliyor']


def test_failed_workflow_marks_unstarted_stages_as_skipped():
    messages = ['[1] Kaynakları GitHub’dan al / güncelle', '[2] Kaynakları ve sürümü doğrula']
    stages = stage_summary(messages, 1, ['Kaynakları hazırla', 'Kaynağı doğrula', 'Paket oluştur'])
    assert [item['status'] for item in stages] == ['Tamamlandı', 'Başarısız', 'Başlamadı · önceki aşama başarısız']


def test_cancelled_workflow_is_not_success_and_skips_later_stages():
    messages = ['[1] Kaynakları hazırla', '[2] Testleri çalıştır']
    stages = stage_summary(messages, 130, ['Kaynakları hazırla', 'Testleri çalıştır', 'Paket oluştur'])
    assert [item['status'] for item in stages] == ['Tamamlandı', 'Durduruldu', 'Başlamadı · işlem durduruldu']


def test_unstructured_output_does_not_claim_stage_success():
    assert stage_summary(['Yayın tamamlandı'], 0) == []

def test_job_selector_says_what_to_pick():
    main = "\n".join(
        (Path(__file__).resolve().parents[2] / filename).read_text(encoding="utf-8-sig")
        for filename in ('main.py', 'src/release/release_workflow_actions.py', 'src/runner/worker_event_handlers.py', 'src/runner/worker_operation_start.py')
    )
    assert 'Jobs/job-... (Setup klasörü değil)' in main
    from worker_operation_classification import classify_operation
    root = Path(__file__).resolve().parents[2]
    assert classify_operation(['python', str(root / 'src/signing/signing_cli.py')], root).kind == 'local_sign'
    assert 'self.operation_kind = operation.kind' in main


def test_automatic_summary_distinguishes_skipped_test_and_unsupported_signing():
    report = automatic_result_text(
        application='RunDows', version='0.9.32', operation='Kurulum dosyası oluştur',
        exit_code=0,
        messages=['[1] Kaynakları GitHub’dan al / güncelle',
                  'GitHub commit doğrulandı: abc',
                  'AUTO_SIGNING_UNAVAILABLE={"status":"unsupported"}',
                  'WORKSPACE_CLEANUP=completed'],
        artifact=None,
        release_readiness={'ready_for_approval': False,
                           'checks': [{'label': 'Test kanıtı', 'status': 'missing'}]})
    assert 'Test sonucu: Atlandı' in report
    assert 'Güvenlik imzası: Desteklenmiyor' in report
    assert 'Yayın durumu: Hazır değil' in report
    assert 'Eksik doğrulamalar: Test kanıtı' in report


def test_final_cleanup_result_overrides_nested_project_test_output():
    report = automatic_result_text(application='App', version='1.3.3', operation='Paketle', exit_code=1,
        messages=['WORKSPACE_CLEANUP=failed;workspace path: test-fixture',
                  'PROJECT_TESTS_FAILED=pytest', 'WORKSPACE_CLEANUP=completed'], artifact=None)
    assert 'Geçici dosyalar: Tamamlandı' in report
    assert 'İşlem sonucu: Başarısız' in report
    assert 'Geçici dosyalar: Tamamlandı' in report


@pytest.mark.parametrize(('technical', 'expected'), [
    ('Receipt SHA mismatch', 'Kurulum dosyası kayıtlı doğrulama bilgileriyle eşleşmiyor'),
    ('Updater manifest missing', 'Güncelleme için gerekli güvenlik dosyası bulunamadı'),
    ('Release tag conflict', 'Bu sürüm numarası daha önce yayımlanmış'),
])
def test_technical_failures_get_plain_language_next_steps(technical, expected):
    message = friendly_failure([technical])
    assert message is not None
    assert expected in message[0]
    assert message[1]


def test_project_test_failure_marks_tests_failed_and_build_not_completed():
    messages = [
        '[1] Kaynakları hazırla',
        '[2] Proje türünü ve yapılandırmayı kontrol et',
        '[3] Projede tanımlı testleri çalıştır',
        '[4] Windows EXE oluşturuluyor',
        'PROJECT_TESTS_FAILED=pytest · tests',
    ]
    stages = stage_summary(messages, 1, [
        'Kaynakları hazırla', 'Proje türünü tanı', 'Testleri çalıştır',
        'Windows EXE oluşturuluyor', 'Paket bütünlüğünü ve kanıtları doğrula'])
    assert [s['status'] for s in stages] == [
        'Tamamlandı', 'Tamamlandı', 'Başarısız', 'Başlamadı · önceki aşama başarısız', 'Başlamadı · önceki aşama başarısız']
    assert '3. Projede tanımlı testleri çalıştır ve sonuçlarını doğrula — Başarısız' in append_stage_summary('Özet', messages, 1)


def test_clean_release_draft_does_not_claim_missing_local_package(tmp_path):
    import json
    payload = {'verified': True, 'draft': True, 'app': 'sample', 'version': '2.0',
               'files': {'Setup.exe': 'abc'}}
    summary = result_text(0, tmp_path, None, 'clean_release_review',
                          ['CLEAN_RELEASE_VERIFIED=' + json.dumps(payload)])
    assert 'taslağı' in summary
    assert 'yeni bir yerel paket üretilmesi beklenmez' in summary
    assert 'herkese açık yayın değildir' in summary
    assert 'yeni paket dosyası doğrulanamadı' not in summary


def test_clean_release_requires_remote_verification_marker(tmp_path):
    summary = result_text(0, tmp_path, None, 'clean_release_review', [])
    assert 'kanıtı günlükte bulunamadı' in summary
    assert 'yayın onaylanmış sayılmaz' in summary


def test_clean_release_failure_cannot_claim_verified(tmp_path):
    summary = result_text(1, tmp_path, None, 'clean_release_review',
                          ['CLEAN_RELEASE_VERIFIED={"verified":true,"draft":true}'])
    assert 'başarısız' in summary


def test_clean_release_published_verification_is_distinct(tmp_path):
    summary = result_text(0, tmp_path, None, 'clean_release_review',
                          ['CLEAN_RELEASE_VERIFIED={"verified":true,"draft":false}'])
    assert 'yayımlanmış olarak' in summary
    assert 'taslağı' not in summary


def test_test_center_does_not_treat_native_output_as_workflow_stages():
    plan = ('Kaynakları hazırla ve kontrol et', 'Proje türünü ve yapılandırmayı kontrol et')
    messages = [
        '[1] Kaynak dosyaları hazırlanıyor',
        '[2] Proje türünü ve yapılandırmayı kontrol et',
        'PROJECT_TESTS_STARTED=project-recipe',
        *[f'[{n}] Test case {n}' for n in range(1, 177)],
        'PACKAGING_PROGRESS={"phase":"project-tests","completed":16,"total":176,"unit":"files","percent":9}',
    ]
    stages = stage_summary(messages, None, plan)
    assert len(stages) == 2
    assert [step['number'] for step in stages] == [1, 2]
    assert stages[0]['status'] == 'Tamamlandı'
    assert stages[1]['status'] == 'Çalışıyor'
    assert stages[0]['title'] == 'Kaynakları hazırla ve kontrol et'

def test_test_center_stdout_does_not_rewrite_stage_one_on_failure():
    plan = ('Kaynakları hazırla', 'Proje türünü kontrol et')
    messages = ['[1] Kaynakları hazırla', '[2] Proje türünü kontrol et',
                'PROJECT_TESTS_STARTED=project-recipe', '[1] FAILED test_foo',
                '[27] PASSED test_bar', 'PROJECT_TESTS_FAILED=Test başarısız']
    stages = stage_summary(messages, 1, plan)
    assert len(stages) == 2
    assert stages[0]['status'] == 'Tamamlandı'
    assert stages[1]['status'] == 'Başarısız'
