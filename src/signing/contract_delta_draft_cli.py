"""Review or explicitly create a verified DELTA_ONLY GitHub draft; NEVER publish."""
from __future__ import annotations
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)

import argparse
import hashlib
import json
import sys
from pathlib import Path

from common_operation_queue import OperationQueue
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from contract_delta_draft import (prepare_delta_draft_plan, draft_approval_text,
                                  stage_delta_draft)
from delivery_delta_builder import verify_signed_delivery_delta
from delivery_evidence import trusted_capability
from secure_update import no_links


def _read(path, limit):
    file = no_links(Path(path))
    if not file.is_file() or file.stat().st_size > limit:
        raise ValueError('Yayın doğrulama kanıtı eksik veya çok büyük')
    return file.read_bytes()


def delta_verifier(capability, signature, public_key, updater, *, expected_fingerprint):
    raw = _read(capability, 65536)
    sig = _read(signature, 4096)
    if len(sig) != 64:
        raise ValueError('Yetenek Ed25519 imzası geçersiz')
    public = no_links(Path(public_key))
    key = serialization.load_pem_public_key(_read(public, 8192))
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError('Ed25519 yayın güven anahtarı gerekli')
    digest = hashlib.sha256(key.public_bytes(serialization.Encoding.Raw,
                                             serialization.PublicFormat.Raw)).hexdigest()
    if digest != expected_fingerprint:
        raise ValueError('Kayıtlı güven parmak iziyle açık anahtar uyuşmuyor')
    installed = no_links(Path(updater))

    def verify(contract, assets):
        if contract.effective != 'DELTA_ONLY':
            raise ValueError('Sözleşme delta değil')
        payloads = [assets[x].read_bytes() for x in ('delta-zip', 'delta-manifest', 'delta-signature')]
        cap = trusted_capability(raw, sig, public, app_id=contract.app_id,
                                 base_version=contract.base_version,
                                 target_version=contract.target_version)
        doc = verify_signed_delivery_delta(*payloads, public, app_id=contract.app_id,
                                           base_version=contract.base_version,
                                           target_version=contract.target_version,
                                           installed_updater=installed)
        if (doc['capability_sha256'] != hashlib.sha256(raw).hexdigest()
                or doc['updater_sha256'] != cap['updater_sha256']):
            raise ValueError('İmzalı delta ile güncelleme yeteneği uyuşmuyor')
        return True

    return verify


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('queue-file', 'receipt-dir', 'job-id', 'repository-id', 'capability',
                'capability-signature', 'public-key', 'installed-updater', 'trust-profile'):
        parser.add_argument('--' + key, required=True)
    parser.add_argument('--expected-app', help='Masaüstünde seçilen sabit uygulama kimliği')
    parser.add_argument('--approve-draft', help='Ön izleme tarafından gösterilen TAM onay metni')
    args = parser.parse_args(argv)
    try:
        # Trust record must already exist locally; never derive an anchor from
        # the GitHub release that is about to be drafted.
        profile = json.loads(_read(args.trust_profile, 1024 * 1024))
        from build_contracts import _identity
        # Job identity is the authority, not a UI label.
        queue = OperationQueue(no_links(Path(args.queue_file)))
        job = next((x for x in queue.list() if x['id'] == args.job_id), None)
        if not job:
            raise ValueError('Sözleşmeli iş bulunamadı')
        app_id = _identity(job['app'])
        if args.expected_app is not None and _identity(args.expected_app) != app_id:
            raise ValueError('Masaüstünde seçilen uygulama ile sözleşmeli iş uyuşmuyor')
        apps = profile.get('applications') if isinstance(profile, dict) and profile.get('schema') == 1 else None
        record = apps.get(app_id) if isinstance(apps, dict) else None
        if not isinstance(record, dict) or record.get('app_id') != app_id:
            raise ValueError('Uygulamanın önceden tanıtılmış güven profili gerekli')
        fingerprint = record.get('trusted_fingerprint')
        if not isinstance(fingerprint, str) or len(fingerprint) != 64:
            raise ValueError('Kayıtlı Ed25519 güven parmak izi geçersiz')
        verifier = delta_verifier(args.capability, args.capability_signature,
                                  args.public_key, args.installed_updater,
                                  expected_fingerprint=fingerprint)
        receipts = no_links(Path(args.receipt_dir))
        plan = prepare_delta_draft_plan(queue, receipts, args.job_id,
                                        verifiers={'delta': verifier},
                                        repository_id=int(args.repository_id))
        if not args.approve_draft:
            print(json.dumps({'status': 'review_only', 'approval': draft_approval_text(plan),
                              'repository': plan['repository'], 'tag': plan['tag'],
                              'assets': [f['name'] for f in plan['files']]}, ensure_ascii=False))
            return 0
        result = stage_delta_draft(plan, queue, receipts, verifiers={'delta': verifier},
                                   approval=args.approve_draft)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        print('Delta-only taslak reddedildi: ' + str(exc), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
