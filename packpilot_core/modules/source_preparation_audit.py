"""Explain preparation evidence without promoting source claims to trusted recipes.

The audit deliberately does not access files, run commands, cache source state,
or grant any permission. It consumes only the component-scoped r243 contract.
"""
from collections.abc import Mapping

AUDIT_GROUPS = (
    ('dependencies', 'Bağımlılık'),
    ('quality', 'Test/kalite'),
    ('build', 'Derleme'),
    ('installer', 'Kurulum'),
    ('security', 'Güvenlik'),
    ('release', 'Yayın'),
)


def _label(value):
    """Display untrusted values as bounded, single-line plain text."""
    if not isinstance(value, str):
        return ''
    return ''.join(char for char in value if char.isprintable() and char not in '<>\r\n')[:96]


def preparation_audit(contract):
    """Return bounded descriptive states; *never* a build readiness decision."""
    if (not isinstance(contract, Mapping)
            or contract.get('status') != 'untrusted_static_preview'
            or contract.get('execution_authorized') is not False):
        return ()
    groups = contract.get('groups')
    if not isinstance(groups, Mapping):
        return ()
    conflicts = contract.get('conflict_count', 0)
    uncertain = isinstance(conflicts, int) and 0 < conflicts <= 99
    result = []
    for key, label in AUDIT_GROUPS:
        claims = groups.get(key)
        claims = claims[:120] if isinstance(claims, (list, tuple)) else ()
        sources = []
        for claim in claims:
            if not isinstance(claim, Mapping):
                continue
            source = _label(claim.get('source'))
            if source and source not in sources:
                sources.append(source)
            if len(sources) >= 3:
                break
        result.append({'group': key, 'label': label,
                       'claim_count': len(claims),
                       'sources': tuple(sources),
                       'state': 'çelişki incelemesi gerekli' if uncertain
                                else 'statik kanıt var; doğrulanmadı' if claims
                                else 'kaynak kanıtı yok',
                       'verified': False})
    return tuple(result)


def preparation_audit_text(contract):
    entries = preparation_audit(contract)
    if not entries:
        return 'Hazırlık denetimi: güncel kaynak/bileşen kanıtı yok.'
    lines = ['Paketleme hazırlık denetimi (doğrulama değil):']
    for entry in entries:
        locations = ', '.join(entry['sources']) or 'kaynak belirtilmedi'
        lines.append(f"{entry['label']}: {entry['claim_count']} kanıt · "
                     f"{entry['state']} · {locations}")
    from source_dependency_map import dependency_map_text
    lines.append(dependency_map_text(contract))
    lines.append('Test, derleme, imzalama ve yayın için mevcut bağımsız kapılar zorunludur.')
    return '\n'.join(lines)
