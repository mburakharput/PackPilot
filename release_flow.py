"""Category-specific local workflow; no side effects or publication authority."""
from catalog import APPLICATIONS, SELF_APP


def stages(kind):
    if kind == 'extension':
        return ('source', 'test', 'build', 'verify', 'store_ready', 'cleanup')
    if kind == 'windows':
        return ('source', 'test', 'build', 'verify', 'sign', 'draft', 'publish', 'remote_verify', 'cleanup')
    raise ValueError('Bilinmeyen proje türü')


def kind_for(app):
    if app == SELF_APP:
        return 'source-zip'
    if app not in APPLICATIONS.values():
        from project_registry import load
        from pathlib import Path
        custom = next((p for p in load(Path(__file__).parent / 'local-state' / 'projects.json') if p['id'] == app and p['enabled']), None)
        if custom is None:
            raise ValueError('Bilinmeyen proje')
        return custom['kind']
    return 'extension' if app in ('izrota', 'e-okul-yardimcisi') else 'windows'
