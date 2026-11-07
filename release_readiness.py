"""Offline release readiness; independent Windows evidence is mandatory."""
from common_release_signature_review import review as review_signatures
from windows_install_test_gate import review as review_windows


def review(plan, publisher_key, *, test_evidence=None, test_signature=None, trusted_test_key=None):
    reasons = []
    try:
        review_signatures(plan, publisher_key)
    except Exception as exc:
        reasons.append('Paket ve güncelleyici imzası doğrulanamadı: ' + str(exc))
    if plan.get('receipt', {}).get('kind') == 'extension':
        return {'store_package_ready': not reasons, 'ready_to_publish': False, 'reasons': reasons,
                'next_step': 'Chrome Web Store / Edge Add-ons mağaza incelemesi'}
    if not all((test_evidence, test_signature, trusted_test_key)):
        reasons.append('Bağımsız imzalı Windows kurulum/güncelleme test kanıtı eksik')
    else:
        try:
            review_windows(plan['files'][0]['path'], plan['receipt'], test_evidence, test_signature, trusted_test_key, publisher_key)
        except Exception as exc:
            reasons.append('Windows test kanıtı doğrulanamadı: ' + str(exc))
    return {'ready_to_publish': not reasons, 'reasons': reasons, 'published': False,
            'remote_draft_verification_required': True, 'explicit_final_approval_required': True}
