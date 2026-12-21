"""Completed delta job suggestions are never publication authority."""
import json
from pathlib import Path

from build_contracts import DELIVERABLES, resolve_contract
from common_operation_queue import OperationQueue
from contract_queue_bridge import enqueue_contract, execute_queued_contract
from contract_delta_job_discovery import discover_delta_draft_jobs


def _setup(tmp_path, *, app='tr.example.app', mode='delta'):
    queue = OperationQueue(tmp_path / 'queue.json')
    receipt_dir = tmp_path / 'receipt'
    output = tmp_path / 'out'
    output.mkdir()
    contract = resolve_contract(mode, {'delta': True, 'full': True, 'patch_exe': False},
                                app_id=app, base_version='1.0.0', target_version='1.0.1')
    jid = enqueue_contract(queue, contract)
    def produce(_contract):
        result = {}
        for role in DELIVERABLES['delta']:
            path = output / (role + '.bin')
            path.write_bytes(role.encode('utf-8'))
            result[role] = path
        return result
    execute_queued_contract(queue, receipt_dir, producers={'delta': produce},
                            verifiers={'delta': lambda _contract, _assets: True})
    return queue, receipt_dir, output, jid


def test_discovery_only_matching_completed_job(tmp_path):
    q, receipts, _, jid = _setup(tmp_path)
    result = discover_delta_draft_jobs(q.path, receipts, app_id='tr.example.app')
    assert len(result) == 1
    assert result[0]['job_id'] == jid
    assert result[0]['target_version'] == '1.0.1'
    assert discover_delta_draft_jobs(q.path, receipts, app_id='other') == []


def test_discovery_no_missing_dirs_and_no_unknown_files(tmp_path):
    assert discover_delta_draft_jobs(tmp_path / 'missing.json', tmp_path / 'missing', app_id='app') == []
    q, receipts, _, jid = _setup(tmp_path)
    (receipts / ('contract-' + jid + '.json')).unlink()
    assert discover_delta_draft_jobs(q.path, receipts, app_id='tr.example.app') == []


def test_discovery_tampered_receipt_not_offered(tmp_path):
    q, receipts, _, jid = _setup(tmp_path)
    path = receipts / ('contract-' + jid + '.json')
    data = json.loads(path.read_text())
    data['workflow_result']['stages'][0]['result'] = 'failed'
    path.write_text(json.dumps(data))
    assert discover_delta_draft_jobs(q.path, receipts, app_id='tr.example.app') == []


def test_discovery_tampered_output_not_offered(tmp_path):
    q, receipts, output, jid = _setup(tmp_path)
    (output / 'delta-zip.bin').write_bytes(b'tampered')
    assert discover_delta_draft_jobs(q.path, receipts, app_id='tr.example.app') == []


def test_discovery_rejects_changed_frozen_contract(tmp_path):
    q, receipts, _, jid = _setup(tmp_path)
    data = json.loads(q.path.read_text())
    data['jobs'][0]['contract_job']['contract']['target_version'] = '1.0.9'
    q.path.write_text(json.dumps(data))
    assert discover_delta_draft_jobs(q.path, receipts, app_id='tr.example.app') == []


def test_dialog_exposes_explicit_selection_no_auto_approval():
    source = (Path(__file__).resolve().parents[1] / 'src/signing/contract_delta_draft_dialog.py').read_text(encoding='utf-8')
    assert 'Tamamlanan Delta İşlerini Bul' in source
    assert "self.job_candidates.addItem('Doğrulanacak işi seçin…', '')" in source
    assert "self.inputs['job-id'].setText(job['job_id'])" in source
    assert 'self.create.setEnabled(False)' in source
