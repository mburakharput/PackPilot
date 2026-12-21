"""Qt-free result presentation and missing-configuration regression coverage."""
import json
from pathlib import Path
from worker_result_details import build_result_summary, required_project_input


def render(**overrides):
    params = dict(result=0, application_id='generic-project', usage_mode='manual',
                  application_name='Demo', version='1.2.3', description='Paketle', lines=[],
                  output_dir=Path('/missing'), artifact=None, operation_kind=None,
                  workflow_stages=(), preserve_titles=False, signing_evidence=None,
                  release_readiness=None, candidate=None)
    params.update(overrides)
    return build_result_summary(**params)


def test_package_failure_prefers_structured_reason_and_keeps_source_lines():
    lines = ['trace details', 'PAKET_HATASI=Eksik araç']
    summary, reason = render(result=1, lines=lines)
    assert summary.startswith('İşlemin durma nedeni: Eksik araç')
    assert reason == 'Eksik araç'
    assert lines == ['trace details', 'PAKET_HATASI=Eksik araç']


def test_cancel_is_not_reclassified_as_failure():
    summary, reason = render(result=130, lines=['PAKET_HATASI=not applicable'])
    assert reason is None
    assert 'durduruldu' in summary.lower()


def test_verified_signature_does_not_claim_official_release():
    summary, reason = render(signing_evidence={'status': 'verified'})
    assert reason is None
    assert 'resmî yayın anlamına gelmez' in summary


def test_unsupported_signature_is_explicit():
    summary, _ = render(signing_evidence={'status': 'unsupported', 'reason': 'İmza desteklenmiyor'})
    assert 'İmza desteklenmiyor' in summary


def test_cleanup_success_never_claims_publication():
    summary, _ = render(local_delivery_cleanup=True)
    assert 'Resmî yayın yapılmadı' in summary


def test_draft_link_is_not_a_publication_claim():
    summary, _ = render(candidate={'url': 'https://github.com/a/b/pull/1'})
    assert 'https://github.com/a/b/pull/1' in summary
    assert 'resmî yayın onayı değildir' in summary


def test_missing_tools_summary_safe():
    summary, reason = render(application_id='system-tools', lines=[])
    assert reason is None
    assert 'Araç durumu alınamadı' in summary


def test_required_config_recognizes_latest_unresolved_request():
    from project_build_inputs import TEMPLATES
    filename = next(iter(TEMPLATES.values()))
    request = 'PROJECT_INPUT_REQUIRED=' + json.dumps({'filename': filename, 'fields': ['KEY']})
    assert required_project_input('generic-project', [request]) == (filename, ('KEY',))
    assert required_project_input('generic-project', [request, 'PROJECT_INPUT_RESUMED=yes']) == (None, ())
    assert required_project_input('generic-project', ['PROJECT_INPUT_REQUIRED={broken']) == (None, ())
    assert required_project_input('generic-project', ['PROJECT_INPUT_REQUIRED={"filename":"../../etc/passwd"}']) == (None, ())


def test_teacher_missing_config_is_distinct():
    assert required_project_input('ogretmen-asistani', ['eksik genel yapılandırma: value']) == ('.env.local', ())


def test_main_wires_pure_summary_without_moving_release_guards():
    source = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')
    handler_source = (Path(__file__).resolve().parents[1] / 'src/runner/worker_event_handlers.py').read_text(encoding='utf-8')
    assert 'summary, failure_reason = build_result_summary(' in handler_source
    assert 'queue.record_external_result(' in handler_source
    assert 'control.finish(result)' in handler_source
    assert 'def closeEvent(self, event):' in source
