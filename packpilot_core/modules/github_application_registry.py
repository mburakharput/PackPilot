"""One user-owned application registry, including migration from old saved profiles.

Discovery is read-only; the caller decides when to contact GitHub.  Hidden
repositories are durable tombstones, not deletion instructions for source files.
"""
import re
from pathlib import Path

from project_registry import load, save_project, validate
from recovery_storage import read, write
from project_display_names import readable_name


def hidden_path(registry):
    return Path(registry).with_name('github-hidden.json')


def hidden_repositories(registry):
    data = read(hidden_path(registry), {'schema': 1, 'repositories': []})
    if not isinstance(data, dict) or data.get('schema') != 1 or not isinstance(data.get('repositories'), list):
        raise ValueError('Gizlenen GitHub depoları kaydı geçersiz')
    return {repo.casefold() for repo in data['repositories'] if isinstance(repo, str)}


def set_hidden(registry, repository, hidden=True):
    if not isinstance(repository, str) or not re.fullmatch(r'[\w.-]+/[\w.-]+', repository):
        return  # Only GitHub repos have discovery suppression keys.
    entries = hidden_repositories(registry)
    if hidden:
        entries.add(repository.casefold())
    else:
        entries.discard(repository.casefold())
    write(hidden_path(registry), {'schema': 1, 'repositories': sorted(entries)})


def identity(repository, existing_ids):
    slug = re.sub(r'[^a-z0-9]+', '-', repository.lower()).strip('-')
    candidate = 'gh-' + slug
    index = 2
    while candidate in existing_ids:
        candidate = f'gh-{slug}-{index}'
        index += 1
    return candidate


EXTENSION_TOPICS = frozenset({'browser-extension', 'chrome-extension',
    'firefox-extension', 'edge-extension', 'webextension', 'web-extension',
    'browser-addon', 'firefox-addon'})


def discovered_kind(item):
    """Use only explicit GitHub repository classification, never a name guess.

    Untagged repositories retain their existing category. This is display
    classification, NOT evidence that an extension is safe to build/publish.
    """
    if isinstance(item, dict) and item.get('source_kind') == 'extension':
        return 'extension'
    topics = item.get('topics', ()) if isinstance(item, dict) else ()
    if not isinstance(topics, (list, tuple)):
        return None
    return 'extension' if any(isinstance(t, str) and t.casefold() in EXTENSION_TOPICS
                              for t in topics) else None


def sync_discovered(registry, repositories):
    """Auto-register only private GitHub repositories; keep user edits untouched.

    No remote deletion changes local records. A removed record stays hidden
    until explicitly re-added from the Add menu.
    """
    existing = load(registry)
    # A repository list includes collaborators and organization memberships.
    # Keep the explicit Add dialog broad, but automatic registration is limited
    # to private repositories owned by the authenticated account.
    by_repository = {
        item['repository'].casefold(): item
        for item in repositories
        if isinstance(item, dict) and isinstance(item.get('repository'), str)
    }

    def _legacy_auto_record(record):
        """Recognize untouched, older automatic records without guessing edits."""
        repo = record.get('repository', '')
        return (record.get('source_type') == 'github'
                and record.get('id') == identity(repo, set())
                and record.get('auto_name') is True
                and record.get('name_customized') is not True
                and not record.get('recipe')
                and not record.get('source_facts')
                and not record.get('logo'))

    retained, excluded = [], []
    for record in existing:
        remote = by_repository.get(record['repository'].casefold())
        out_of_scope = (remote is not None and
                        (remote.get('owned') is False or
                         (remote.get('private') is not True and discovered_kind(remote) != 'extension')))
        # Explicitly added repositories are never removed by background sync.
        customized = (record.get('name_customized') or record.get('kind_customized')
                      or record.get('added_manually') or record.get('recipe')
                      or record.get('publisher') or record.get('version')
                      or (record.get('logo') and not record.get('logo_source')))
        automatic = record.get('registration_source') == 'automatic' and not customized
        legacy = (record.get('registration_source') is None and
                  not customized and _legacy_auto_record(record))
        if out_of_scope and (automatic or legacy):
            excluded.append(record)
        else:
            retained.append(record)
    if excluded:
        # One-time reversible migration backup before pruning legacy auto rows.
        backup = Path(registry).with_name('projects-before-owned-private-filter.json')
        if not backup.exists():
            write(backup, {'schema': 1, 'projects': existing})
        write(registry, {'schema': 1, 'projects': retained})
        existing = load(registry)

    # Correct only automatically registered, unmodified entries when GitHub
    # explicitly identifies an extension. Preserve the user's manual kind.
    revised = []
    for record in existing:
        remote = by_repository.get(record['repository'].casefold()) if record.get('source_type') == 'github' else None
        kind = discovered_kind(remote)
        source_confirmed = (remote is not None and remote.get('source_kind') == 'extension')
        if (kind and kind != record.get('kind') and not record.get('kind_customized')
                and ((record.get('registration_source') == 'automatic' and not record.get('added_manually'))
                     or (source_confirmed and record.get('registration_source') in ('automatic', 'manual')))):
            record = {**record, 'kind': kind}
            revised.append(record)
    if revised:
        updated = {row['id']: row for row in revised}
        existing = [updated.get(row['id'], row) for row in existing]
        write(registry, {'schema': 1, 'projects': existing})

    used_ids = {p['id'] for p in existing}
    used_names = {p['name'].casefold() for p in existing}
    used_repos = {p['repository'].casefold() for p in existing if p['source_type'] == 'github'}
    hidden = hidden_repositories(registry)
    added = []
    for item in repositories:
        # Automatic membership is private-only. Public repositories remain
        # available in the explicit Add dialog and other repository pickers.
        # Missing visibility is not evidence of a private repository.
        if (not isinstance(item, dict) or item.get('owned') is False
                or (item.get('private') is not True and discovered_kind(item) != 'extension')):
            continue
        repo = item.get('repository', '')
        if (not isinstance(repo, str) or
                not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo) or
                repo.casefold() in used_repos or repo.casefold() in hidden):
            continue
        name = item.get('name') or repo.split('/')[1]
        if not isinstance(name, str) or not name.strip():
            name = repo.split('/')[1]
        name = readable_name(name)
        if name.casefold() in used_names:
            name = repo[:100]
        new_id = identity(repo, used_ids)
        record = {'id': new_id, 'name': name, 'repository': repo,
                  'source_type': 'github', 'kind': discovered_kind(item) or 'windows', 'logo': None,
                  'auto_name': True, 'registration_source': 'automatic'}
        added.append(validate(record))
        used_ids.add(new_id)
        used_names.add(name.casefold())
        used_repos.add(repo.casefold())
    if added:
        # One atomic update even for accounts with hundreds of repositories.
        write(registry, {'schema': 1, 'projects': existing + added})
    return added


def migrate_saved_profiles(registry, config):
    """Retire legacy catalog migration without manufacturing app records.

    Explicit records already saved in projects.json are preserved unchanged.
    Missing applications are discovered from GitHub at runtime instead.
    """
    if config.get('github_registry_migrated'):
        return False
    config['github_registry_migrated'] = True
    return True
