"""Explicit, safe bridge from a read-only GitHub preview to project registration.

Registration does not authorize a build, signature, or publication. The source
is re-fetched and verified by the existing packaging pipeline when used.
"""
import re
from pathlib import Path
from github_sync import repositories
from project_registry import load, save_project
from release_center_profiles import validate_repository

SHA = re.compile(r'[0-9a-f]{40}\Z')


def registration_candidate(preview, selected_repository):
    repo = validate_repository(selected_repository)
    if (not isinstance(preview, dict) or not isinstance(preview.get('repository'), str)
            or preview['repository'].casefold() != repo.casefold()):
        raise ValueError('Önizleme başka bir depoya ait; bilgileri yeniden yükleyin')
    sha = preview.get('commit_sha')
    if not isinstance(sha, str) or not SHA.fullmatch(sha):
        raise ValueError('Kaynak commit doğrulanamadı; proje kaydedilmedi')
    name = preview.get('name')
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 100:
        raise ValueError('Proje adı geçersiz; kayıt yapılamadı')
    for field in ('branch', 'version', 'technology', 'publisher', 'app_id', 'icon'):
        if not isinstance(preview.get(field, ''), str) or len(preview.get(field, '')) > 256:
            raise ValueError('Proje önizlemesindeki bilgiler geçersiz')
    slug = 'gh-' + re.sub(r'[^a-z0-9]+', '-', repo.casefold()).strip('-')
    return {'id': slug, 'name': name.strip(), 'repository': repo,
            'source_type': 'github', 'kind': 'windows', 'enabled': True,
            **({'app_id': preview['app_id']} if preview.get('app_id') else {}),
            'source_preview': {'commit_sha': sha, 'branch': preview.get('branch', ''),
                               'version': preview.get('version', ''),
                               'technology': preview.get('technology', ''),
                               'publisher': preview.get('publisher', ''),
                               'app_id': preview.get('app_id', ''),
                               'icon': preview.get('icon', '')}}


def register_preview(path, preview, selected_repository):
    """Register on explicit user action; never replace an existing application."""
    project = registration_candidate(preview, selected_repository)
    existing_repos = repositories()
    for app, repo in existing_repos.items():
        if repo.casefold() == project['repository'].casefold():
            return {'app': app, 'created': False, 'repository': repo}
    existing = load(path)
    if any(p['id'] == project['id'] for p in existing):
        raise ValueError('Proje kimliği başka bir kayıtta bulunuyor')
    occupied = {p['name'].casefold() for p in existing}
    from catalog import APPLICATIONS
    occupied.update(n.casefold() for n in APPLICATIONS)
    if project['name'].casefold() in occupied:
        project['name'] = project['repository']
    saved = save_project(path, project)
    return {'app': saved['id'], 'created': True, 'repository': saved['repository']}
