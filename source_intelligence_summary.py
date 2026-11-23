"""Safe, bounded display-only summary for shared source previews.

Never used as a build, signature, repository authorization or release gate.
"""
from collections.abc import Mapping

MAX_LABEL = 120
MAX_GROUPS = 12


def evidence_summary(snapshot):
    """Explain a fresh, untrusted snapshot without replaying source contents."""
    if not isinstance(snapshot, Mapping) or snapshot.get('execution_authorized') is not False:
        return 'Kaynak tanıma: geçerli önizleme yok.'
    capabilities = snapshot.get('capabilities')
    groups = capabilities.get('groups') if isinstance(capabilities, Mapping) else None
    if not isinstance(groups, Mapping):
        return 'Kaynak tanıma: kanıt grupları kullanılamıyor.'
    total = sum(min(len(rows), 120) for rows in list(groups.values())[:MAX_GROUPS]
                if isinstance(rows, list))
    technology = snapshot.get('technology')
    technology = technology.strip()[:MAX_LABEL] if isinstance(technology, str) else ''
    # Data from sources is plain text, never HTML. Keep labels concise.
    technology = ''.join(ch for ch in technology if ch.isprintable() and ch not in '<>')
    conflicts = snapshot.get('conflicts')
    conflict_count = len(conflicts) if isinstance(conflicts, (dict, list)) else 0
    caption = f'Kaynak tanıma: {total} statik kanıt'
    if technology:
        caption += ' · ' + technology
    if conflict_count:
        caption += f' · {min(conflict_count, 99)} çelişki'
    return caption + '. Yalnızca önizleme; derleme, imza veya yayın onayı değildir.'


def shared_evidence_summary(contract):
    """Same 12-group source readout for Automatic, Expert and Release Center."""
    if not isinstance(contract, Mapping) or contract.get('execution_authorized') is not False:
        return 'Kaynak tanıma: geçerli önizleme yok.'
    counts = contract.get('group_counts')
    if not isinstance(counts, Mapping):
        return 'Kaynak tanıma: kanıt grupları kullanılamıyor.'
    from source_evidence_contract import GROUPS
    occupied = sum(1 for group in GROUPS if counts.get(group, 0) > 0)
    total = sum(min(120, max(0, counts.get(group, 0))) for group in GROUPS
                if isinstance(counts.get(group), int))
    technology = _plain_technology(contract.get('technology'))
    conflicts = contract.get('conflict_count', 0)
    label = f'Kaynak tanıma: {occupied}/12 grupta {total} statik kanıt'
    if technology:
        label += ' · ' + technology
    if isinstance(conflicts, int) and conflicts:
        label += f' · {min(conflicts, 99)} çelişki'
    return label + '. Yalnızca önizleme; derleme, imza veya yayın onayı değildir.'


def _plain_technology(value):
    if not isinstance(value, str):
        return ''
    return ''.join(c for c in value.strip()[:MAX_LABEL] if c.isprintable() and c not in '<>')


def shared_group_details(contract):
    """Human-readable twelve-group breakdown; never a trusted action plan."""
    if not isinstance(contract, Mapping) or contract.get('execution_authorized') is not False:
        return 'Geçerli kaynak kanıtı yok.'
    from source_evidence_contract import GROUPS
    counts = contract.get('group_counts')
    if not isinstance(counts, Mapping):
        return 'Geçerli grup kanıtı yok.'
    labels = ('Kimlik', 'Görsel', 'Mimari', 'Yapı', 'Bağımlılıklar',
              'Kalite', 'Derleme', 'Kurulum', 'Güvenlik', 'Kaynak',
              'Yayın', 'Kurallar')
    groups = contract.get('groups')
    groups = groups if isinstance(groups, Mapping) else {}
    detected = set()
    for group, fields in (('architecture', ('framework', 'package_manager', 'language_configuration')),
                          ('build', ('system', 'backend'))):
        rows = groups.get(group)
        for row in rows[:120] if isinstance(rows, (tuple, list)) else ():
            if isinstance(row, Mapping) and row.get('field') in fields:
                value = _plain_technology(row.get('value'))
                if value:
                    detected.add(value + (' (aday)' if row.get('confidence') == 'candidate' else ''))
    text = ('Alt teknoloji ve araçlar: ' + ', '.join(sorted(detected)[:20]) + '\n') if detected else ''
    text += '\n'.join(f'{label}: {min(120, max(0, counts.get(key, 0)))} kanıt'
                     for key, label in zip(GROUPS, labels)
                     if isinstance(counts.get(key, 0), int))
    return text + '\nSalt okunur kaynak önizlemesi; hiçbir işlem yetkisi vermez.'
