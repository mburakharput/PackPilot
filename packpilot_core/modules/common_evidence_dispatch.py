"""Project-neutral, non-publishing dispatch for missing managed-release stages.

The resolver never marks evidence as complete and never signs or publishes.
"""
from common_evidence_next import next_actions

ROUTES = {
    'review': ('Kanıtları yayın adayına bağla', '_link_review_evidence'),
    'source': ('Kaynak → bağımsız test → derleme adayını hazırla', '_prepare_managed_candidate'),
    'test': ('Kaynak → bağımsız test → derleme adayını hazırla', '_prepare_managed_candidate'),
    'build': ('Kaynak → bağımsız test → derleme adayını hazırla', '_prepare_managed_candidate'),
    'sign': ('Doğrulanmış adayı imzala', '_sign_managed_candidate'),
    'draft': ('İmzalı aday için GitHub taslağı oluştur', '_create_release_draft'),
    'remote_verify': ('GitHub taslağını yeniden doğrula', '_verify_release_draft'),
}


def suggested_dispatch(job):
    """Resolve the first missing step; reject malformed or unknown stage reports."""
    report = next_actions(job)
    actions = report.get('missing_actions')
    if not isinstance(actions, list):
        return {'stage': None, 'available': False,
                'reason': 'Eksik aşama raporu geçersiz; hiçbir işlem başlatılmadı.'}
    if not actions:
        return {'stage': None, 'available': False,
                'reason': 'Başlatılabilecek eksik aşama bulunamadı; tüm kontrolleri yeniden inceleyin.'}
    first = actions[0]
    if not isinstance(first, dict) or not isinstance(first.get('stage'), str):
        return {'stage': None, 'available': False,
                'reason': 'İlk aşama kaydı geçersiz; işlem başlatılmadı.'}
    stage = first['stage']
    if stage == 'publish':
        return {'stage': stage, 'available': False, 'reason':
                'Resmî yayın bu genel otomatik düğmeden başlatılmaz; ayrı onay ve kurulum testi gerekir.'}
    if stage not in ROUTES:
        return {'stage': stage, 'available': False,
                'reason': 'Bilinmeyen aşama için otomatik işlem başlatılmaz.'}
    label, handler = ROUTES[stage]
    return {'stage': stage, 'available': True, 'label': label, 'handler': handler,
            'reason': str(first.get('action') or 'Eksik kanıt aşaması')}
