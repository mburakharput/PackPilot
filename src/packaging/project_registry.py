"""Persistent custom projects. Saving a recipe never authorizes execution."""
import re
import os
import sys
from tempfile import TemporaryDirectory
from pathlib import Path, PurePosixPath
from recovery_storage import read, write


def registry_path(root=None, *, installed=None, data_root=None):
    """Keep installed records writable and retain existing source-workspace records."""
    default_workspace = root is None and installed is None
    root = Path(root) if root is not None else Path(__file__).resolve().parents[2]
    legacy = root / 'local-state'
    if installed is None:
        installed = bool(getattr(sys, 'frozen', False))
    if not installed:
        if default_workspace and not (legacy / 'projects.json').exists():
            base = os.environ.get('LOCALAPPDATA')
            if base:
                user_registry = Path(base) / 'PackPilot' / 'local-state' / 'projects.json'
                if user_registry.is_file():
                    return user_registry
        return legacy / 'projects.json'
    base = Path(data_root) if data_root is not None else Path(
        os.environ.get('LOCALAPPDATA') or Path.home() / '.paketleme-merkezi')
    destination = base / 'PackPilot' / 'local-state'
    _migrate_record(legacy / 'projects.json', destination / 'projects.json',
                    lambda path: {'schema': 1, 'projects': load(path)})
    _migrate_record(legacy / 'github-hidden.json', destination / 'github-hidden.json',
                    _load_hidden_record)
    return destination / 'projects.json'


def _load_hidden_record(path):
    from github_application_registry import hidden_repositories
    return {'schema': 1, 'repositories': sorted(hidden_repositories(path))}


def _migrate_record(legacy, destination, read_record):
    if not destination.exists() and legacy.is_file():
        if any(part.is_symlink() or getattr(part, 'is_junction', lambda: False)()
               for path in (legacy, destination) for part in (path, *path.parents)):
            raise ValueError('Proje kaydı bağlantı içeremez')
        data = read_record(legacy)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=destination.parent) as temporary:
            pending = Path(temporary) / destination.name
            write(pending, data)
            try:
                if os.name == 'nt':
                    pending.rename(destination)
                else:
                    os.link(pending, destination)
            except FileExistsError:
                pass


def validate(project):
    if not isinstance(project, dict):
        raise ValueError('Proje kaydı geçersiz')
    slug = project.get('id', '')
    if not isinstance(slug, str) or not re.fullmatch(r'[a-z][a-z0-9]*(?:-[a-z0-9]+)*', slug):
        raise ValueError('Proje kimliği geçersiz')
    name, repo = project.get('name'), project.get('repository')
    if not isinstance(name, str) or not name.strip() or len(name) > 100:
        raise ValueError('Proje adı gerekli')
    source_type = project.get('source_type', 'github')
    if source_type not in ('github', 'local'):
        raise ValueError('Kaynak türü geçersiz')
    if source_type == 'github':
        if not isinstance(repo, str) or not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo):
            raise ValueError('GitHub owner/repo gerekli')
    else:
        source_path = project.get('source_path')
        if not isinstance(source_path, str) or not source_path.strip():
            raise ValueError('Yerel klasör veya ZIP yolu gerekli')
        from path_safety import reject_reparse_path
        path = Path(source_path).expanduser()
        if not path.is_absolute():
            raise ValueError('Yerel kaynak mutlak bir klasör veya ZIP yolu olmalı')
        path = reject_reparse_path(path, allow_missing=True)
        # An offline or moved source does not corrupt the saved project list.
        # Build-time source selection will stop until the path exists again.
        repo = str(path.absolute())
    if project.get('kind') not in ('windows', 'extension'):
        raise ValueError('Proje türü geçersiz')
    app_id = project.get('app_id')
    if app_id is not None and (not isinstance(app_id, str) or not app_id.strip()
                               or len(app_id) > 200 or any(ord(c) < 32 or c == '"' for c in app_id)):
        raise ValueError('Kalıcı uygulama app_id geçersiz')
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
    updater_binding = project.get('updater_binding')
    if updater_binding is not None:
        if not isinstance(updater_binding, dict):
            raise ValueError('Güncelleyici sözleşme bağlantısı geçersiz')
        if not isinstance(updater_binding.get('approved'), bool):
            raise ValueError('Güncelleyici sözleşme onayı geçersiz')
        for field in ('contract', 'app_id', 'repository'):
            value = updater_binding.get(field)
            if not isinstance(value, str) or not value.strip() or len(value) > 200:
                raise ValueError('Güncelleyici sözleşme bağlantısı eksik veya geçersiz')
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
    from common_application_identity import declared_app_id
    app_ids = [declared_app_id(p) for p in projects if p['enabled']]
    known_ids = [app_id for app_id in app_ids if app_id]
    if len(set(known_ids)) != len(known_ids):
        raise ValueError('İki uygulama aynı kalıcı app_id kullanamaz')
    return projects


def save_project(path, project, *, replace=False, allow_app_id_migration=False):
    project = validate(project)
    items = load(path)
    present = any(p['id'] == project['id'] for p in items)
    if present != replace:
        raise ValueError('Proje zaten kayıtlı' if present else 'Proje bulunamadı')
    previous = next((p for p in items if p['id'] == project['id']), None)
    if (not allow_app_id_migration and previous and previous.get('app_id')
            and project.get('app_id') != previous['app_id']):
        raise ValueError('Kalıcı app_id mevcut uygulama kaydında değiştirilemez')
    from common_application_identity import declared_app_id
    new_app_id = declared_app_id(project)
    if new_app_id and any(p['id'] != project['id'] and p['enabled']
                          and declared_app_id(p) == new_app_id for p in items):
        raise ValueError('Bu app_id başka bir uygulama için kayıtlı')
    if any(p['id'] != project['id'] and (p['name'].casefold() == project['name'].casefold() or p['repository'].casefold() == project['repository'].casefold()) for p in items):
        raise ValueError('Ad veya depo zaten kayıtlı')
    items = [p for p in items if p['id'] != project['id']] + [project]
    write(path, {'schema': 1, 'projects': items})
    return project


def remove_project(path, slug):
    items = load(path)
    if not any(p['id'] == slug for p in items):
        raise ValueError('Özel proje bulunamadı')
    write(path, {'schema': 1, 'projects': [p for p in items if p['id'] != slug]})
