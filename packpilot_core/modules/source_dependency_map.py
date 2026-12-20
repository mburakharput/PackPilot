"""Bounded manifest-to-declaration graph, independent of Qt and execution.

Edges are observations, not a resolved dependency tree or an SBOM. In
particular an unresolved Cargo path or workspace member is never guessed.
"""
from collections.abc import Mapping
from pathlib import PurePosixPath
from path_safety import validate_upload_relative_path

MAX_EDGES = 240
RELATION_FIELDS = frozenset({'project_reference', 'workspace_member', 'workspaces',
                             'local_dependency_declared', 'cargo_manifest', 'tauri_config'})


def _plain(value, limit=160):
    if not isinstance(value, str):
        return ''
    return ''.join(c for c in value if c.isprintable() and c not in '<>')[:limit]


def _source(value):
    if not isinstance(value, str):
        return None
    value = value.split('#', 1)[0]
    if not value or len(value) > 240 or '\\' in value or PurePosixPath(value).as_posix() != value:
        return None
    try:
        validate_upload_relative_path(value)
    except ValueError:
        return None
    if any(not c.isprintable() or c in '<>' for c in value):
        return None
    return value


def dependency_map(contract):
    if (not isinstance(contract, Mapping) or contract.get('status') != 'untrusted_static_preview'
            or contract.get('execution_authorized') is not False
            or contract.get('publish_authorized') is not False):
        return None
    groups = contract.get('groups')
    if not isinstance(groups, Mapping):
        return None
    edges = set()
    limited = False
    for group in ('dependencies', 'structure'):
        rows = groups.get(group)
        if not isinstance(rows, (tuple, list)):
            continue
        limited |= len(rows) >= 120  # upstream may already have truncated
        for row in rows[:120]:
            if not isinstance(row, Mapping):
                continue
            field = _plain(row.get('field'), 80)
            if not field or (group == 'structure' and field not in RELATION_FIELDS):
                continue
            source = _source(row.get('source'))
            value = _plain(row.get('value'))
            # Do not echo potential embedded remote credentials/URLs.
            if not source or not value or '://' in value or 'git+' in value:
                continue
            edges.add((source, group, field, value))
    sorted_edges = sorted(edges)[:MAX_EDGES]
    return {'schema': 1, 'source_token': contract.get('source_token'),
            'manifests': sorted({edge[0] for edge in sorted_edges}),
            'edges': [{'source': source, 'group': group, 'relation': field,
                       'declaration': value, 'resolved': False}
                      for source, group, field, value in sorted_edges],
            'potentially_truncated': limited or len(edges) > MAX_EDGES,
            'execution_authorized': False, 'publish_authorized': False}


def dependency_map_text(contract):
    graph = dependency_map(contract)
    if graph is None or not graph['edges']:
        return 'Bağımlılık haritası: statik ilişki bulunamadı.'
    lines = [f"Bağımlılık haritası: {len(graph['manifests'])} kaynak, {len(graph['edges'])} bildirim (çözümlenmedi)."]
    # Keep a tooltip useful even for huge projects.
    for edge in graph['edges'][:8]:
        lines.append(f"{edge['source'][:96]} → {edge['relation']}: {edge['declaration'][:96]}")
    if len(graph['edges']) > 8 or graph['potentially_truncated']:
        lines.append('Önizleme sınırlıdır; bütün bağımlılıkları garanti etmez.')
    return '\n'.join(lines)
