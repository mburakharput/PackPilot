"""Non-publishing CLI for an independently verified, signed delivery delta.

This is the same evidence -> immutable queue -> executable producer -> release
handoff pipeline used by both GUI modes. This command never uploads or publishes.
"""
from __future__ import annotations
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)

import argparse
import json
import sys
from pathlib import Path

from common_operation_queue import OperationQueue
from contract_execution_router import enqueue_verified_delivery, run_verified_delivery
from contract_queue_bridge import verified_publishing_handoff
from contract_workflow_executor import verified_delta_adapters
from delivery_mode_policy import check_mode
from secure_update import no_links


class DeliveryCommandError(ValueError):
    pass


def _small_file(path, limit):
    path = no_links(Path(path))
    if not path.is_file() or path.stat().st_size > limit:
        raise DeliveryCommandError('İmzalı yetenek kanıtı eksik veya çok büyük')
    return path.read_bytes()


def execute_signed_delta(*, mode, app_id, base_version, target_version,
                         capability_path, signature_path, public_key,
                         old_root, new_root, installed_updater,
                         signing_private_key, output_dir, queue_file, receipt_dir,
                         full_available=False):
    """Run only verified DELTA_ONLY or AUTO->DELTA; never impersonate full.

    All caller-controlled paths and signed capability are revalidated by the
    existing delivery engine before the queued job can be executed.
    """
    check_mode(mode)
    if mode not in ('auto', 'delta'):
        raise DeliveryCommandError('Bu giriş yalnızca doğrulanmış delta üretebilir')
    cap = _small_file(capability_path, 64 * 1024)
    sig = _small_file(signature_path, 4096)
    if len(sig) != 64:
        raise DeliveryCommandError('Ed25519 yetenek imzası geçersiz')
    if type(full_available) is not bool:
        raise DeliveryCommandError('Tam derleme yeteneği geçersiz')
    queue_path = no_links(Path(queue_file))
    receipts = no_links(Path(receipt_dir))
    output = no_links(Path(output_dir))
    if not output.is_dir() or not receipts.is_dir():
        raise DeliveryCommandError('Çıktı ve makbuz klasörleri mevcut olmalı')
    # The CLI is delta-only by design; AUTO must not silently select full.
    # The GUI invokes the old full builder when no verified delta exists.
    verification = {'raw': cap, 'signature': sig, 'public_key': Path(public_key),
                    'old_root': Path(old_root), 'new_root': Path(new_root),
                    'installed_updater': Path(installed_updater),
                    'full_available': full_available}
    delta_inputs = {'app_id': app_id, 'base_version': base_version,
                    'target_version': target_version, 'old_root': Path(old_root),
                    'new_root': Path(new_root),
                    'installed_updater': Path(installed_updater),
                    'capability_raw': cap, 'capability_signature': sig,
                    'pinned_public_key': Path(public_key),
                    'signing_private_key': Path(signing_private_key),
                    'output_dir': output}
    queue = OperationQueue(queue_path)
    if any(item['status'] in ('queued', 'running') for item in queue.list()):
        raise DeliveryCommandError('İş kuyruğunda bekleyen bir işlem var; yeni delta sıraya alınmadı')
    job_id, contract = enqueue_verified_delivery(
        queue, mode, app_id=app_id, base_version=base_version,
        target_version=target_version, verification=verification, receipt_directory=receipts)
    if contract['effective'] != 'DELTA_ONLY':
        # Do not enqueue a contract that the invoked producer cannot perform.
        # With valid delta evidence AUTO always resolves to DELTA_ONLY.
        raise DeliveryCommandError('Seçilen etkin sözleşme delta değil')
    executed = run_verified_delivery(queue, receipts, delta_inputs=delta_inputs)
    if executed != job_id:
        # A previous queued item must never be mistaken for this invocation.
        raise DeliveryCommandError('Başka bir kuyruk işi önde; bu iş yürütülmedi')
    _, verifier = verified_delta_adapters(delta_inputs)
    handoff = verified_publishing_handoff(
        queue, receipts, job_id, verifiers={'delta': verifier})
    return {'job_id': job_id, 'requested': contract['requested_mode'],
            'effective': contract['effective'],
            'assets': {key: str(value) for key, value in handoff['assets'].items()},
            'publishable': False}


def main(argv=None):
    parser = argparse.ArgumentParser(description='PackPilot doğrulanmış sözleşmeli delta üretimi')
    for name in ('app-id', 'base-version', 'target-version', 'capability-path',
                 'signature-path', 'public-key', 'old-root', 'new-root',
                 'installed-updater', 'signing-private-key', 'output-dir',
                 'queue-file', 'receipt-dir'):
        parser.add_argument('--' + name, required=True)
    parser.add_argument('--mode', choices=['auto', 'delta'], default='delta')
    args = parser.parse_args(argv)
    try:
        result = execute_signed_delta(**vars(args))
    except (ValueError, OSError, RuntimeError, TypeError, KeyError) as exc:
        print('Sözleşmeli üretim reddedildi: ' + str(exc), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
