"""Persistent custom projects. Saving a recipe never authorizes execution."""
import re
from pathlib import Path, PurePosixPath
from recovery_storage import read, write
from github_sync import REPOSITORIES
from catalog import SELF_APP


def validate(project):
    if not isinstance(project, dict):
        raise ValueError('Proje kaydı geçersiz')
    slug = project.get('id', '')
    if not isinstance(slug, str) or not re.fullmatch(r'[a-z][a-z0-9]*(?:-[a-z0-9]+)*', slug):
        raise ValueError('Proje kimliği geçersiz')
    if slug == SELF_APP or slug in REPOSITORIES:
        raise ValueError('Yerleşik proje değiştirilemez')
    name, repo = project.get('name'), project.get('repository')
    if not isinstance(name, str) or not name.strip() or len(name) > 100:
        raise ValueError('Proje adı gerekli')
    from catalog import APPLICATIONS
    if name.strip().casefold() in {n.casefold() for n in APPLICATIONS}:
        raise ValueError('Yerleşik proje adı zaten kayıtlı')
    source_type = project.get('source_type', 'github')
    if source_type not in ('github', 'local'):
        raise ValueError('Kaynak türü geçersiz')
    if source_type == 'github':
        if not isinstance(repo, str) or not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo):
            raise ValueError('GitHub owner/repo gerekli')
        if repo.casefold() in {r.casefold() for r in REPOSITORIES.values()}:
            raise ValueError('Yerleşik kaynak deposu zaten kayıtlı')
    else:
        source_path = project.get('source_path')
        if not isinstance(source_path, str) or not source_path.strip():
            raise ValueError('Yerel klasör veya ZIP yolu gerekli')
        path = Path(source_path).expanduser()
        if not path.is_absolute():
            raise ValueError('Yerel kaynak mutlak bir klasör veya ZIP yolu olmalı')
        if path.is_symlink() or (path.exists() and path.resolve() != path.absolute()):
            raise ValueError('Yerel kaynak bağlantı veya yönlendirilmiş yol içeremez')
        # An offline or moved source does not corrupt the saved project list.
        # Build-time source selection will stop until the path exists again.
        repo = str(path.absolute())
    if project.get('kind') not in ('windows', 'extension'):
        raise ValueError('Proje türü geçersiz')
    logo = project.get('logo')
    if logo is not None and (not isinstance(logo, str) or not logo.strip()):
        raise ValueError('Logo yolu geçersiz')
    recipe = project.get('recipe')
    if recipe is not None:
        if not isinstance(recipe, dict) or recipe.get('engine') not in ('python', 'powershell', 'npm'):
            raise ValueError('Derleme yöntemi geçersiz')
        entry = recipe.get('entry', '')
        if not isinstance(entry, str) or not entry or '\\' in entry or ':' in entry or PurePosixPath(entry).is_absolute() or any(x in ('', '.', '..') for x in entry.split('/')):
            raise ValueError('Kaynak içindeki giriş dosyası gerekli')
    return {**project, 'source_type': source_type, 'repository': repo, 'name': name.strip(), 'logo': logo.strip() if isinstance(logo, str) and logo.strip() else None, 'enabled': bool(project.get('enabled', True)), 'recipe_verified': False}


def load(path):
    data = read(path, {'schema': 1, 'projects': []})
    if data.get('schema') != 1 or not isinstance(data.get('projects'), list):
        raise ValueError('Proje kayıt dosyası geçersiz')
    projects = [validate(p) for p in data['projects']]
    if len({p['id'] for p in projects}) != len(projects):
        raise ValueError('Yinelenen proje kimliği')
    if len({p['repository'].casefold() for p in projects}) != len(projects):
        raise ValueError('Yinelenen proje kaynağı')
    return projects


def save_project(path, project, *, replace=False):
    project = validate(project)
    items = load(path)
    present = any(p['id'] == project['id'] for p in items)
    if present != replace:
        raise ValueError('Proje zaten kayıtlı' if present else 'Proje bulunamadı')
    if any(p['id'] != project['id'] and (p['name'].casefold() == project['name'].casefold() or p['repository'].casefold() == project['repository'].casefold()) for p in items):
        raise ValueError('Ad veya depo zaten kayıtlı')
    items = [p for p in items if p['id'] != project['id']] + [project]
    write(path, {'schema': 1, 'projects': items})
    return project


def remove_project(path, slug):
    items = load(path)
    if slug in REPOSITORIES or not any(p['id'] == slug for p in items):
        raise ValueError('Özel proje bulunamadı')
    write(path, {'schema': 1, 'projects': [p for p in items if p['id'] != slug]})
