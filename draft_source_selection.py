"""Read-only local source selection shared by GUI and automatic job preparation."""
from pathlib import Path


def describe(selected):
    from local_source_prepare import _path_has_link_component, project_root_for_entry
    from project_roots import resolve_project_root
    from archive_source import is_source_archive
    from source_candidates import discover_candidates
    selected = Path(selected).expanduser().absolute()
    if _path_has_link_component(selected) or not selected.exists():
        raise ValueError('Kaynak bulunamadı veya bağlantı içeriyor')
    if is_source_archive(selected):
        source, explicit, kind = selected, None, 'archive'
    elif selected.is_dir():
        source, explicit, kind = resolve_project_root(selected), None, 'folder'
    elif selected.is_file():
        source = project_root_for_entry(selected)
        explicit, kind = selected.relative_to(source).as_posix(), 'entry'
    else:
        raise ValueError('Kaynak bir proje klasörü, arşiv veya giriş dosyası olmalı')
    options = discover_candidates(source)
    return {'source': str(source), 'kind': kind, 'entrypoint': explicit,
            'candidates': options['python_entries']}


def choose(description, entrypoint=None):
    """Return one explicit relative entry; never silently prefer main.py to app.py."""
    selected = entrypoint or description['entrypoint']
    if selected:
        parts = selected.split('/')
        if ('\\' in selected or ':' in selected or any(p in ('', '.', '..') for p in parts)
                or Path(selected).is_absolute()):
            raise ValueError('Giriş dosyası proje içinde göreli bir yol olmalı')
        return selected
    options = description['candidates']
    if len(options) != 1:
        raise ValueError('Tek bir proje giriş dosyası belirlenemedi; açık seçim gerekli')
    return options[0]
