"""Offline, fail-closed assessment of updater metadata migration.

This module deliberately has no write or network APIs. It evaluates local snapshots
of the active records without asserting that legacy clients accept a new schema.
"""
import json
import re
from pathlib import Path
from common_release_layout import layout

MAX_BYTES = 4 * 1024 * 1024


def _read(path):
    path = Path(path)
    if not path.is_file() or path.is_symlink():
        raise ValueError(f'Güvenli normal dosya bulunamadı: {path.name}')
    if path.stat().st_size > MAX_BYTES:
        raise ValueError(f'Metadata dosyası çok büyük: {path.name}')
    with path.open('rb') as stream:
        data = json.loads(stream.read().decode('utf-8-sig'))
    if not isinstance(data, (dict, list)):
        raise ValueError(f'Metadata nesne veya liste olmalı: {path.name}')
    return data


def assess(app, version, directory):
    """Return an informational migration assessment; never approve activation."""
    info = layout(app, version)
    directory = Path(directory)
    existing = {name: _read(directory / name) for name in ('latest.json', 'versions.json')}
    candidate = _read(directory / 'latest.candidate.json')
    problems = []
    expected = {'app': app, 'version': version, 'tag': info.tag,
                'repository': info.release_repository,
                'metadata_directory': info.metadata_directory, 'status': 'candidate'}
    if not isinstance(candidate, dict) or any(candidate.get(k) != v for k, v in expected.items()):
        problems.append('Aday paket kimliği, sürüm veya hedef depo uyuşmuyor')
    digest = candidate.get('sha256') if isinstance(candidate, dict) else None
    if not isinstance(digest, str) or len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest):
        problems.append('Aday SHA-256 geçersiz veya küçük harfli değil')
    # Detect potentially breaking legacy contracts without guessing their semantics.
    old_latest = existing['latest.json']
    old_versions = existing['versions.json']
    if not isinstance(old_latest, dict):
        problems.append('Etkin latest.json kök türü nesne değil; eski istemci sözleşmesi belirsiz')
    if not isinstance(old_versions, (dict, list)):
        problems.append('Etkin versions.json kök türü desteklenen biçimde değil')
    if isinstance(old_latest, dict):
        old_version = old_latest.get('version')
        if isinstance(old_version, str) and re.fullmatch(r'\d+(?:\.\d+){2,3}', old_version):
            previous = tuple(map(int, old_version.split('.')))
            proposed = tuple(map(int, version.split('.')))
            if proposed <= previous:
                problems.append('Aday sürüm mevcut latest.json sürümünden ileri değil')
        else:
            problems.append('Etkin latest.json sürümü güvenilir biçimde karşılaştırılamıyor')
        # Only report the legacy field presence; do not assume any one schema is correct.
        if 'url' in old_latest and (not isinstance(candidate, dict) or 'url' not in candidate):
            problems.append('Eski latest.json url alanını kullanıyor; adayda aynı alan bulunmuyor')
    if isinstance(old_versions, list):
        recorded = [x.get('version') for x in old_versions if isinstance(x, dict)]
        if version in recorded:
            problems.append('Aday sürüm versions.json listesinde zaten mevcut')
    shapes = {name: {'root_type': type(data).__name__,
                     'top_level_keys': sorted(data) if isinstance(data, dict) else [],
                     'entries': len(data)} for name, data in existing.items()}
    problems.append('Eski istemci ve yeni şema uyumluluğuna ilişkin gerçek yükseltme testi gerekli')
    problems.append('Uzak Release varlıkları ve imzalı manifest bağımsız doğrulanmalı')
    return {'app': app, 'version': version, 'repository': info.release_repository,
            'existing_shapes': shapes, 'candidate_matches_layout': not any('Aday' in p for p in problems),
            'problems': problems, 'read_only': True, 'activation_authorized': False,
            'writes_performed': False}
