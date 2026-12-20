"""Pure helpers for the Uygulamalarım list presentation, never identity mutation."""
from project_display_names import turkish_sort_key
import re


def project_version(project):
    facts = project.get('source_facts') or {}
    value = facts.get('version', '') if isinstance(facts, dict) else ''
    return value.strip()[:100] if isinstance(value, str) else ''


def project_matches(project, search='', category='all', technology=''):
    kind = 'extension' if project.get('kind') == 'extension' else 'windows'
    if category not in ('all', kind):
        return False
    facts = project.get('source_facts') or {}
    facts = facts if isinstance(facts, dict) else {}
    tech = str(facts.get('technology') or '')
    if technology and tech != technology:
        return False
    value = ' '.join(str(part) for part in (project.get('display_name', ''), project.get('name', ''),
                    project.get('repository', ''), kind, tech, project_version(project)))
    return str(search).casefold().strip() in value.casefold()


def _version_key(project):
    value = project_version(project)
    if not value:
        return (1, ())
    parts = tuple((0, int(p)) if p.isdigit() else (1, p.casefold())
                  for p in re.findall(r'\d+|[^\d]+', value))
    return (0, parts)


def sort_projects(projects, order='name'):
    """Keep list sections contiguous; sort within each section only."""
    items = list(projects)
    def group_key(p):
        return 1 if p.get('kind') == 'extension' else 0
    if order == 'version':
        key = lambda p: (_version_key(p), turkish_sort_key(p.get('display_name', p['name'])), p['id'])
        return sorted(items, key=lambda p: (group_key(p), key(p)))
    if order == 'name_desc':
        return (sorted((p for p in items if group_key(p) == 0),
                       key=lambda p: (turkish_sort_key(p.get('display_name', p['name'])), p['id']), reverse=True)
                + sorted((p for p in items if group_key(p) == 1),
                         key=lambda p: (turkish_sort_key(p.get('display_name', p['name'])), p['id']), reverse=True))
    return sorted(items, key=lambda p: (group_key(p),
                  turkish_sort_key(p.get('display_name', p['name'])), p['id']))
