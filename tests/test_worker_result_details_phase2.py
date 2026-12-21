"""Qt-free observable contracts for extraction from MainWindow._finished."""
from pathlib import Path

from worker_result_details import prepare_history_details


def test_result_details_preserve_all_evidence_labels():
    details, stages = prepare_history_details(
        ['WORKSPACE_CLEANUP=failed; workspace path: C:/workspace; detail: lock',
         'GitHub commit doğrulandı: a1b2c3'],
        [{'number': 1, 'status': 'ok'}, {'number': 2, 'status': 'failed'}],
        is_source=False, cleanup_detail={'code': 'LOCK', 'failed_path': 'C:/file', 'reason': 'busy'},
        release_readiness={'ready_for_approval': False, 'reasons': ['signature missing']},
        source_receipt={'technology': {'all': ['Python', 'Qt']}, 'source_sha256': '1234567890abcdef'},
        candidate={'url': 'https://github.com/example/repo/pull/1'})
    assert details == [
        'Temizlik başarısız çalışma alanı: C:/workspace',
        'Temizlik kodu: LOCK · Yol: C:/file · Neden: busy',
        'Geçici çalışma alanı temizliği: failed',
        'Yayın onay hazırlığı: kapalı',
        'Yayın engelleri: signature missing',
        'Kaynak commit: a1b2c3',
        'Yerel kaynak: Python,Qt · sha256 1234567890ab',
        'Aşamalar: 1:ok / 2:failed',
        'Doğrulanmış GitHub aday taslağı: https://github.com/example/repo/pull/1',
    ]
    assert stages == ['workflow-stage-1', 'workflow-stage-2']


def test_source_stage_is_distinct_and_does_not_claim_package():
    assert prepare_history_details([], [], is_source=True) == ([], ['source-and-version-check'])
    assert prepare_history_details([], [], is_source=False) == ([], ['source-check', 'tests', 'package'])


def test_retry_workspace_takes_precedence_over_cleanup_workspace():
    details, _ = prepare_history_details([
        'Başarısız çalışma alanı yeniden deneme için korundu: C:/retry',
        'WORKSPACE_CLEANUP=failed; workspace path: C:/cleanup'], [], is_source=False)
    assert 'Yeniden deneme alanı: C:/retry' in details
    assert 'Temizlik başarısız çalışma alanı: C:/cleanup' not in details


def test_details_are_pure_and_dont_mutate_inputs():
    lines = ['GitHub commit doğrulandı: abc']
    stages = [{'number': 3, 'status': 'skipped'}]
    expected_lines = list(lines)
    expected_stages = [dict(x) for x in stages]
    prepare_history_details(lines, stages, is_source=False)
    assert lines == expected_lines and stages == expected_stages


def test_finished_retains_queue_write_and_calls_extracted_formatter():
    root = Path(__file__).resolve().parents[1]
    source = (root / 'src/runner/worker_event_handlers.py').read_text(encoding='utf-8')
    assert 'from worker_result_details import prepare_history_details' in source
    assert 'details, queue_stages = prepare_history_details(' in source
    assert 'queue.record_external_result(' in source
    assert 'source_evidence=source_receipt, signing_evidence=signing_evidence' in source
