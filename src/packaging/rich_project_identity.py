"""Display-only application identity shared by all registered Expert sources.

Never turns repository hints into verified build, signing or publication evidence.
Technical repository identifiers remain unchanged; only the visible product name
is normalized when a manifest provides no human-friendly product name.
"""
from project_display_names import is_hyphenated_brand_name
from project_registry import registry_path
import re


def registered_name(app_id):
    from catalog import APPLICATIONS
    for label, identifier in APPLICATIONS.items():
        if identifier == app_id:
            return label
    try:
        from project_registry import load
        from pathlib import Path
        entries = load(registry_path())
    except (OSError, ValueError, TypeError):
        entries = ()
    for project in entries:
        if project.get('id') == app_id and project.get('enabled', True):
            return project.get('name', '')
    return ''


def readable_repository_name(value):
    """Cosmetic fallback, never to be used as an identifier for any action."""
    raw = str(value or '').strip().split('/')[-1]
    if is_hyphenated_brand_name(raw):
        return raw
    return re.sub(r'\s+', ' ', re.sub(r'[-_]+', ' ', raw)).strip()


def normalize_preview(detected, app_id, mode, source):
    """Show a registry product label instead of a raw repository/package slug.

    A real display_name / productName from the inspected source remains intact.
    Unknown metadata stays unknown. Do not change the GitHub repository address.
    """
    output = dict(detected)
    existing = str(output.get('name') or '').strip()
    repository_slug = str(source or '').strip().split('/')[-1] if mode == 'github' else ''
    canonical = registered_name(app_id)
    slug_like = bool(existing and not is_hyphenated_brand_name(existing) and (existing.casefold() in {
        str(app_id or '').casefold(), repository_slug.casefold()
    } or re.search(r'[-_]', existing)))
    if canonical and (not existing or slug_like):
        if existing and existing != canonical:
            output.setdefault('_native_name', existing)
        output['name'] = canonical
    elif not existing and mode == 'github':
        output['name'] = readable_repository_name(repository_slug)
    elif existing and not canonical and slug_like:
        output.setdefault('_native_name', existing)
        output['name'] = readable_repository_name(existing)
    # Repository/commit and all other source-derived technical data are intact.
    return output


def technical_summary(profile, *, application='', repository=''):
    """Every app shows the same rich fields, with explicit unknowns."""
    def shown(key):
        value = str(profile.get(key) or '').strip()
        return value if value else 'Henüz belirlenmedi'
    rows = [
        ('Uygulama', application or shown('name')),
        ('Sürüm', shown('version')),
        ('Teknoloji', shown('technology')),
        ('Yayıncı', shown('publisher')),
        ('Güncelleme ID', str(profile.get('update_id') or profile.get('app_id') or '').strip() or 'Henüz belirlenmedi'),
        ('Simge', 'Kaynakta bulundu' if profile.get('icon') else 'Henüz belirlenmedi'),
        ('Kaynak deposu', repository or 'Henüz belirlenmedi'),
    ]
    return '\n'.join(f'{label}: {value}' for label, value in rows)


def compact_technical_summary(profile, *, application='', repository=''):
    """Short, complementary facts for the right side of the identity card.

    Name, version, technology and publisher are already displayed at left.
    Keep the full technical_summary for profile details and diagnostics.
    """
    full = technical_summary(profile, application=application, repository=repository)
    fields = {}
    for row in full.splitlines():
        label, _, value = row.partition(': ')
        fields[label] = value
    return '\n'.join((
        'Güncelleme ID: ' + fields['Güncelleme ID'],
        'Kaynak deposu: ' + fields['Kaynak deposu'],
    ))


def identity_card_facts(profile, *, application='', repository=''):
    """Three primary facts shown in the right column of the approved card.

    Display-only: neither a release hint nor an ID is a build/security receipt.
    Repository stays in the full metadata tooltip and the source summary.
    """
    from source_identity_version import display_version
    def known(value):
        return str(value or '').strip() or 'Henüz belirlenmedi'
    version = display_version(profile)
    return '\n'.join((
        'Sürüm: ' + version,
        'Teknoloji: ' + known(profile.get('technology')),
        'Güncelleme ID: ' + known(profile.get('update_id') or profile.get('app_id')),
    ))


def identity_card_source_summary(source, source_mode, category):
    """Compact and factual source caption; never invent a source status."""
    from pathlib import PurePath
    path = str(source or '').strip()
    mode = 'GitHub' if source_mode == 'github' else 'Yerel kaynak'
    if not path:
        return 'Kaynak seçilmedi  |  Katalog: ' + str(category or 'Belirlenmedi')
    # Local paths may be lengthy; show the file/folder name in the visible
    # summary and retain the full original path as the label tooltip.
    if source_mode == 'github':
        display = path.removeprefix('https://github.com/').removeprefix('http://github.com/').rstrip('/')
        display = display.removesuffix('.git')
    else:
        display = path.replace('\\', '/').rstrip('/').split('/')[-1] or path
    if len(display) > 66:
        display = display[:28] + '…' + display[-34:]
    return 'Kaynak: ' + display + '  |  Tür: ' + mode + '  |  Katalog: ' + str(category or 'Belirlenmedi')
