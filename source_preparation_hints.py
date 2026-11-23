"""Read-only preparation hints derived from an untrusted, component-scoped contract.

No commands, paths to execute, trusted recipe, build permission or side effects.
This function is deliberately independent of Qt and of packaging backends.
"""
from collections.abc import Mapping

HINT_GROUPS = (
    ('dependencies', 'Bağımlılıklar', 'Bildirilen bağımlılıkları doğrulayın'),
    ('build', 'Derleme', 'Derleme araçlarını ve hedef platformu doğrulayın'),
    ('installer', 'Kurulum', 'Kurulum tanımını ve çıktı hedefini doğrulayın'),
    ('quality', 'Test/Kalite', 'Test ve kalite adımlarını çalıştırıp sonuçlarını doğrulayın'),
    ('security', 'Güvenlik', 'Güvenlik taramalarını ayrı olarak tamamlayın'),
    ('release', 'Yayın', 'Sürüm, manifest ve yayın varlıklarını doğrulayın'),
)


def preparation_hints(contract):
    """Return immutable, bounded, non-executable preparation hints.

    The selected-source freshness check is performed by the owning UI before
    creating ``contract``. An empty/malformed or authorized input is rejected.
    """
    if not isinstance(contract, Mapping) or contract.get('execution_authorized') is not False:
        return ()
    if contract.get('status') != 'untrusted_static_preview':
        return ()
    groups = contract.get('groups')
    if not isinstance(groups, Mapping):
        return ()
    hints = []
    for key, label, instruction in HINT_GROUPS:
        claims = groups.get(key)
        count = min(len(claims), 120) if isinstance(claims, (tuple, list)) else 0
        hints.append((key, label, count, instruction,
                      'Statik aday kanıtı var; işlem doğrulanmadı.' if count else
                      'Bu kaynakta ilgili kanıt bulunamadı; manuel doğrulama gerekli.'))
    return tuple(hints)


def preparation_hint_text(contract):
    """Shared tooltip: one safe read-only description across the three modes."""
    hints = preparation_hints(contract)
    if not hints:
        return 'Paketleme hazırlığı: güncel kaynak kanıtı yok.'
    lines = ['Hazırlık önerileri (salt okunur):']
    for _, label, count, action, status in hints:
        lines.append(f'{label} ({count} kanıt): {action}. {status}')
    lines.append('Kaynak tanıma hiçbir zaman derleme, test, imza veya yayın onayı değildir.')
    return '\n'.join(lines)
