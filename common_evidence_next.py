"""Read-only, project-neutral next-actions advice for managed release evidence.

This module never upgrades a review receipt to a verified test/build/sign stage.
"""
from common_evidence_status import review_status

_STAGE_LABELS = {
    'source': ('Kaynak hazırlama', 'Seçilen projenin doğrulanmış kaynak hazırlama işini başlatın.'),
    'test': ('Bağımsız test', 'Projenin testlerini çalıştırın ve bağımsız test kanıtını bağlayın.'),
    'build': ('Yönetilen derleme', 'Proje türüne uygun yönetilen derlemeyi yapın; yalnızca ZIP incelemesi yeterli değildir.'),
    'sign': ('İmza', 'Proje için kayıtlı ve doğrulanmış anahtarla imzalama ön kontrolünü tamamlayın.'),
    'draft': ('Taslak yayın', 'İmzalı paket ve zorunlu kanıtları doğrulayarak GitHub taslak yayını hazırlayın.'),
    'publish': ('Resmî yayın', 'Bağımsız kurulum testi ve açık yayın onayından sonra yayımlayın.'),
    'remote_verify': ('Uzak yayın doğrulama', 'Yayımlanan dosyaları ve SHA-256 özetlerini GitHub üzerinden yeniden doğrulayın.'),
}


def next_actions(job):
    """A deterministic checklist; no job state is ever written or authorized."""
    report = review_status(job)
    review = report['review']['status']
    signed_package = report['signed_package']
    actions = []
    if signed_package['status'] in ('missing', 'incomplete', 'invalid'):
        actions.append({'stage': 'signed_package', 'label': 'Hazır paket doğrulaması',
                        'status': signed_package['status'],
                        'action': 'Mevcut imzalı paketi seçip bağımsız anahtarla doğrulayın.',
                        'reason': signed_package['reason']})
    if review != 'linked':
        actions.append({'stage': 'review', 'label': 'Paket incelemesi',
                        'status': review, 'action': 'Doğrulanmış paketi inceleyip kanıtları bu yayın işine bağlayın.',
                        'reason': report['review']['reason']})
    for key, (label, action) in _STAGE_LABELS.items():
        value = report['stages'][key]
        if value == 'missing':
            actions.append({'stage': key, 'label': label, 'status': 'missing', 'action': action})
    return {
        'app': report['app'], 'version': report['version'],
        'review': report['review'], 'signed_package': signed_package,
        'next_action': actions[0] if actions else None,
        'missing_actions': actions, 'release_eligible': False,
        'note': 'Bu öneriler yalnızca bilgilendirme amaçlıdır; doğrulanmış yayın izni veya bağımsız test kanıtı oluşturmaz.'
    }
