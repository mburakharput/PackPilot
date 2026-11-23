"""Safe package-level Node declarations shared by JavaScript component readers."""
from pathlib import PurePosixPath
import re

from source_intelligence_python_distribution import _public_url

SAFE_NAME = re.compile(r'@?[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)?')
SAFE_PATH = re.compile(r'[A-Za-z0-9_./*?@+-]{1,180}')


def _path(value):
    return bool(isinstance(value, str) and SAFE_PATH.fullmatch(value)
                and not PurePosixPath(value).is_absolute()
                and '..' not in PurePosixPath(value).parts
                and not value.startswith(('/', '\\')))


def inspect_node_package(package, source, add):
    for key in ('os', 'cpu'):
        entries = package.get(key)
        if isinstance(entries, list):
            for value in entries[:24]:
                if isinstance(value, str) and re.fullmatch(r'!?[a-zA-Z0-9_-]{1,40}', value):
                    add('architecture', 'supported_' + key, value, source, 'node.package.' + key, 'declared')
    for key in ('homepage', 'bugs', 'repository'):
        value = package.get(key)
        if isinstance(value, dict):
            value = value.get('url')
        if isinstance(value, str) and value.startswith('git+https://'):
            value = value.removeprefix('git+')
        safe = _public_url(value)
        if safe:
            add('source', key, safe, source, 'node.package.' + key, 'declared')
    for key in ('files', 'workspaces'):
        entries = package.get(key)
        if isinstance(entries, dict) and key == 'workspaces':
            entries = entries.get('packages')
        if isinstance(entries, list):
            for value in entries[:48]:
                if _path(value):
                    add('structure', key, value, source, 'node.package.' + key, 'declared')
    for key in ('types', 'typings', 'module', 'browser'):
        value = package.get(key)
        if _path(value):
            add('architecture', key, value, source, 'node.package.' + key, 'declared')
    bins = package.get('bin')
    if isinstance(bins, str):
        bins = {'default': bins}
    if isinstance(bins, dict):
        for name, path in list(bins.items())[:24]:
            if isinstance(name, str) and SAFE_NAME.fullmatch(name) and _path(path):
                add('architecture', 'cli_entry', path, source, 'node.package.bin', 'declared')
    pending = [(package.get('exports'), 0)]
    visited = 0
    while pending and visited < 64:
        value, depth = pending.pop()
        visited += 1
        if isinstance(value, str) and value.startswith('./') and _path(value):
            add('architecture', 'export_entry', value, source, 'node.package.exports', 'declared')
        elif isinstance(value, dict) and depth < 8:
            pending.extend((item, depth + 1) for item in list(value.values())[:24])
        elif isinstance(value, list) and depth < 8:
            pending.extend((item, depth + 1) for item in value[:24])
    publish = package.get('publishConfig')
    if isinstance(publish, dict):
        if publish.get('access') in ('public', 'restricted'):
            add('release', 'registry_access', publish['access'], source, 'node.publishConfig.access', 'declared')
        safe = _public_url(publish.get('registry'))
        if safe:
            add('release', 'registry', safe, source, 'node.publishConfig.registry', 'declared')
    if isinstance(package.get('private'), bool):
        add('release', 'private_package', str(package['private']).lower(), source, 'node.package.private', 'declared')
    scripts = package.get('scripts')
    if isinstance(scripts, dict):
        for key in ('prepublishOnly', 'prepack', 'postpack', 'version', 'preversion', 'postversion'):
            if isinstance(scripts.get(key), str):
                add('release', 'lifecycle_hook', key, source, 'node.package.scripts', 'declared')
    # Record override package names only. Values can contain private Git URLs.
    for key in ('overrides', 'resolutions'):
        entries = package.get(key)
        if isinstance(entries, dict):
            for name in list(entries)[:48]:
                if isinstance(name, str) and SAFE_NAME.fullmatch(name):
                    add('dependencies', 'dependency_override', name, source, 'node.package.' + key, 'declared')
