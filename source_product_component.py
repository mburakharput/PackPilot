"""Select a single explicitly declared desktop product in a frontend workspace.

This is a *display* convenience, not a trusted build target. Independent
applications or insufficient declarations always require an explicit choice.
"""
from pathlib import PurePosixPath


def preferred_desktop_component(paths, read):
    from source_components import discover_components
    files = set(paths)
    candidates = discover_components(files)

    def package(root):
        path = (root.rstrip('/') + '/' if root != '.' else '') + 'package.json'
        if path not in files:
            return {}
        try:
            value = read(path)
        except (OSError, ValueError, TypeError, KeyError, UnicodeError):
            return {}
        return value if isinstance(value, dict) else {}

    products = []
    for root in candidates:
        if root == '.':
            continue
        entry = package(root)
        deps = {k for group in ('dependencies', 'devDependencies')
                for k in (entry.get(group, {}) if isinstance(entry.get(group), dict) else {})}
        build = entry.get('build') if isinstance(entry.get('build'), dict) else {}
        if not ({'electron', 'electron-builder', '@electron-forge/cli'} & deps):
            continue
        if not (isinstance(build.get('productName'), str) and build['productName'].strip()
                or isinstance(build.get('appId'), str) and build['appId'].strip()
                or isinstance(entry.get('productName'), str) and entry['productName'].strip()):
            continue
        parent = PurePosixPath(root).parent.as_posix()
        frontend = package(parent)
        frontend_deps = {k for group in ('dependencies', 'devDependencies')
                         for k in (frontend.get(group, {}) if isinstance(frontend.get(group), dict) else {})}
        if not ({'next', 'react', 'vue', 'vite', 'angular'} & frontend_deps):
            continue
        # A separately declared sibling app must not be silently hidden.
        products.append(root)
    return products[0] if len(products) == 1 else None
