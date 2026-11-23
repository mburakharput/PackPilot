"""Category-specific local workflow; no side effects or publication authority."""
from project_registry import registry_path
from catalog import SELF_APP


def stages(kind):
    if kind == 'extension':
        return ('source', 'test', 'build', 'verify', 'store_ready', 'cleanup')
    if kind == 'windows':
        return ('source', 'test', 'build', 'verify', 'sign', 'draft', 'publish', 'remote_verify', 'cleanup')
    raise ValueError('Bilinmeyen proje türü')


def kind_for(app):
    """Resolve application type only from user-owned project records.

    No bundled repository, slug or former application catalogue grants an
    implicit kind. PackPilot source archives retain their self-update type.
    """
    if app == SELF_APP:
        return 'source-zip'
    from project_registry import load
    from pathlib import Path
    projects = load(registry_path())
    match = next((p for p in projects if p['id'] == app and p['enabled']), None)
    if match is None:
        raise ValueError('Uygulama Uygulamalarım üzerinden kaydedilmeli')
    return match['kind']
