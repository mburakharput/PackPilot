"""Single, read-only source of display facts for user-registered projects.

These values are hints, not validated build, signing or publication evidence.
"""
from pathlib import Path

PROFILE_FIELDS = ('name', 'technology', 'publisher', 'entry', 'recipe', 'version',
                  'icon', 'app_id', 'url', 'test_recipe')


def project_source(project):
    if not isinstance(project, dict) or not project.get('enabled', True):
        return '', ''
    if project.get('source_type', 'github') == 'github':
        return 'github', str(project.get('repository') or '').strip()
    if project.get('source_type') == 'local':
        return 'computer', str(project.get('source_path') or project.get('repository') or '').strip()
    return '', ''


def source_facts(detected, commit=''):
    """Filter untrusted metadata before storing display-only hints."""
    if not isinstance(detected, dict):
        return {}
    result = {field: detected[field].strip() for field in PROFILE_FIELDS
              if isinstance(detected.get(field), str) and 0 < len(detected[field]) <= 500}
    if detected.get('kind') in ('extension', 'windows'):
        result['kind'] = detected['kind']
    if isinstance(commit, str) and len(commit) == 40 and all(c in '0123456789abcdefABCDEF' for c in commit):
        result['commit_sha'] = commit.lower()
    return result


def cached_profile_on_inspection_error(project, mode, source, detected, fields):
    """Restore display hints only when the saved source identity still matches.

    A cached commit is deliberately not copied into _commit or verification
    evidence. Callers must keep the inspection error and fail-closed gates.
    """
    if not isinstance(detected, dict) or not detected.get('_inspection_error'):
        return detected, False
    if project_source(project) != (mode, source):
        return detected, False
    facts = (project or {}).get('source_facts')
    if not isinstance(facts, dict) or not facts:
        return detected, False
    result = dict(detected)
    copied = False
    for field in fields:
        hint = facts.get(field)
        if not result.get(field) and isinstance(hint, str) and 0 < len(hint) <= 500:
            result[field] = hint
            copied = True
    return result, copied


def project_display(project):
    facts = project.get('source_facts') or {}
    if not isinstance(facts, dict):
        facts = {}
    from project_display_names import project_visible_name
    return {'name': project_visible_name(project), 'kind': project.get('kind', 'windows'),
            'logo': project.get('logo'), 'source_type': project.get('source_type', 'github'),
            'repository': project.get('repository', ''),
            'technology': facts.get('technology', ''),
            'source_version': facts.get('version', ''),
            'publisher': facts.get('publisher', ''),
            'entry': facts.get('entry', ''), 'source_facts': dict(facts)}


def cached_logo(project):
    """Return a previously downloaded icon only for this application's slug."""
    configured = project.get('logo')
    if configured and Path(configured).is_file():
        return str(configured)
    from github_logo_cache import cache_path, EXTENSIONS
    slug = project.get('id', '')
    for ext in ('.ico', '.png', '.jpg', '.jpeg', '.webp'):
        try:
            found = cache_path(slug, ext)
        except ValueError:
            return None
        if found.is_file():
            return str(found)
    return None


def registered_repository(app, project_meta, builtin_repositories):
    """Display a registered source repository without treating it as release authority."""
    meta = project_meta.get(app, {}) if isinstance(project_meta, dict) else {}
    if meta.get('source_type') == 'github':
        return meta.get('repository', '')
    return builtin_repositories.get(app, '')
