"""Path-only component discovery. No guessed product identity or execution."""
from pathlib import Path, PurePosixPath

MARKERS = {'package.json', 'pyproject.toml', 'setup.cfg', 'Cargo.toml', 'go.mod',
           'setup.py', 'pom.xml', 'build.gradle', 'build.gradle.kts', 'CMakeLists.txt',
           'meson.build', 'pubspec.yaml', 'project.godot', 'Package.swift',
           'composer.json', 'Gemfile', 'mix.exs', 'build.zig.zon'}
EXCLUDED = {'node_modules', '.git', '.venv', 'venv', 'vendor', 'dist', 'build', 'tests', 'fixtures', '__pycache__'}
FRONTEND_DIRS = {'frontend', 'ui', 'web', 'client', 'renderer', 'gui', 'www'}


def discover_components(paths):
    roots = set()
    for value in paths:
        path = PurePosixPath(value)
        if path.is_absolute() or any(part in EXCLUDED or part == '..' for part in path.parts):
            continue
        if path.name in MARKERS or path.suffix.lower() in ('.csproj', '.fsproj', '.vbproj', '.uproject', '.yyp', '.gemspec', '.dproj', '.lpi', '.cabal', '.rockspec'):
            roots.add(path.parent.as_posix())
        if path.name == 'build-windows.ps1' or path.suffix.lower() == '.spec':
            parent = path.parent
            if parent.name in ('installer', 'packaging', 'paketleme'):
                parent = parent.parent
            roots.add(parent.as_posix())
    return sorted(roots)[:64]


def _tauri_product_roots(paths):
    """Map a Tauri crate to its declared frontend-owning product directory."""
    from rust_source_context import TAURI_NAMES
    names = set(paths)
    products = {}
    for name in names:
        if PurePosixPath(name).name != 'Cargo.toml':
            continue
        crate = PurePosixPath(name).parent
        if not any((crate / cfg).as_posix() in names for cfg in TAURI_NAMES):
            continue
        owner = crate.parent if crate.name == 'src-tauri' and (crate.parent / 'package.json').as_posix() in names else crate
        products[crate.as_posix()] = owner.as_posix()
        if crate.name == 'src-tauri' and owner == crate:
            # Frontend in a conventional sibling folder belongs to the same product.
            for other in names:
                other_path = PurePosixPath(other)
                if other_path.name == 'package.json' and other_path.parent.parent == crate.parent and other_path.parent.name in FRONTEND_DIRS:
                    products[other_path.parent.as_posix()] = crate.parent.as_posix()
            products[crate.as_posix()] = crate.parent.as_posix()
    return products


def application_component_choices(paths, components):
    """Return only independently selectable *Windows applications*.

    Manifest roots denote technologies, not applications. A verified-looking
    path is only a display hint and never grants execution or build authority.
    An orchestrated desktop product may legitimately include Python, FastAPI,
    frontend and browser-extension packages within the same repository.
    """
    names = {path for path in paths if isinstance(path, str)}
    candidates, _ = reconcile_component_choice(components, None)
    tauri = _tauri_product_roots(names)
    # Collapse the frontend and its src-tauri crate, including in apps/*.
    # Keep real independent products distinct even outside conventional folders.
    candidates = sorted({tauri.get(root, root) for root in candidates})
    tauri_owners = sorted(set(tauri.values()) & set(candidates))
    if len(tauri_owners) > 1:
        return sorted(set(tauri_owners) | {root for root in candidates if root.startswith(('apps/', 'applications/')) and not any(PurePosixPath(root).is_relative_to(PurePosixPath(owner)) for owner in tauri_owners)})

    # A repository-level packaging entrypoint owns its auxiliary components.
    # Its existence is not proof that the recipe is safe or executable.
    root_recipes = {
        'build-windows.ps1', 'installer/build-windows.ps1',
        'packaging/build-windows.ps1', 'installer/build.ps1',
        'build_windows.ps1', 'Windows_Kurulum_Olustur.ps1',
    }
    independent_apps = [root for root in candidates if root.startswith(('apps/', 'applications/'))]
    if names & root_recipes and len(independent_apps) < 2:
        return []

    # A root desktop entrypoint supported by a root Python project is one
    # application, even when the repo contains a separate FastAPI engine.
    root_python = 'pyproject.toml' in names or 'setup.py' in names or 'setup.cfg' in names
    root_desktop_entry = ('main.py' in names or 'desktop/main.py' in names
                          or 'gui/main.py' in names or 'app/desktop.py' in names)
    if root_python and root_desktop_entry and len(independent_apps) < 2:
        return []

    # A Python desktop in desktop/ is the product; engine/, api/, web/ and
    # extension/ are not alternative Windows installer targets. The candidate
    # itself must have a desktop launcher or explicit Windows build recipe.
    desktop_roots = []
    for root in candidates:
        prefix = '' if root == '.' else root.rstrip('/') + '/'
        if root != '.' and (prefix + 'main.py' in names or
                            prefix + 'build-windows.ps1' in names or
                            any(path.startswith(prefix) and path.endswith('.spec')
                                for path in names)):
            desktop_roots.append(root)
    if (len(desktop_roots) == 1 and
            desktop_roots[0].split('/')[0].lower() in ('desktop', 'gui', 'client')):
        return []

    # A nested manifest is an extension component, not another Windows app;
    # an extension-only repository is handled by the Extensions catalog.
    extensions = set()
    for root in candidates:
        if root == '.':
            continue
        prefix = root.rstrip('/') + '/'
        if (prefix + 'manifest.json' in names or
                any(path.startswith(prefix) and path.endswith('/manifest.json')
                    for path in names)):
            extensions.add(root)
    desktop = [root for root in candidates if root not in extensions]
    if not desktop:
        return []

    # A root manifest and nested dependency packages do not constitute two
    # independently selectable applications. A pair of sibling apps/ does.
    if '.' in desktop and len(desktop) > 1:
        nested = [root for root in desktop if root != '.']
        independent = [root for root in nested if root.startswith(('apps/', 'applications/'))]
        if independent:
            return independent if len(independent) > 1 else []
        # Root component is the owner unless there are separately executable
        # nested desktop targets. Never gate merely on dependency manifests.
        return [root for root in nested if root in desktop_roots] if len(desktop_roots) > 1 else []
    if len(desktop) > 1:
        # A mixed Python/FastAPI/Node workspace has multiple manifests, not
        # necessarily multiple independent apps. Ask only for independently
        # packaged siblings or multiple declared desktop launchers.
        independent = [root for root in desktop if root.startswith(('apps/', 'applications/'))]
        if len(independent) > 1:
            return independent
        return desktop_roots if len(desktop_roots) > 1 else []
    if len(desktop) == 1 and desktop[0] != '.':
        from rust_source_context import TAURI_NAMES
        prefix = desktop[0].rstrip('/') + '/'
        if desktop[0] in tauri_owners:
            # One Tauri crate can depend on sibling fixtures/assets. Preserve
            # the explicitly selected source tree rather than auto-flattening.
            return []
    return desktop if desktop != ['.'] else []


def require_leaf_component(paths, component):
    """Do not silently include another application below a selected parent."""
    validate_component(component)
    scope = PurePosixPath(component)
    local_paths = {PurePosixPath(path).relative_to(scope).as_posix() for path in paths
                   if PurePosixPath(path).is_relative_to(scope)}
    # An explicitly selected product root may own a UI, engine and helper
    # package. Its own delivery recipe distinguishes it from a workspace.
    if local_paths.intersection(('build-windows.ps1', 'installer/build-windows.ps1')):
        return
    tauri = _tauri_product_roots(paths)
    for other in discover_components(paths):
        if tauri.get(other) == component:
            continue  # its frontend and native crate are one application
        candidate = PurePosixPath(other)
        if candidate != scope and candidate.is_relative_to(scope):
            raise ValueError('Seçilen kökte birden fazla proje var; alt uygulama bileşenini seçin.')


def validate_component(value):
    if (not isinstance(value, str) or not value or len(value) > 240
            or any(char in value for char in '\\:\x00')
            or PurePosixPath(value).is_absolute()
            or any(part in ('', '..') for part in value.split('/'))
            or PurePosixPath(value).as_posix() != value):
        raise ValueError('Geçersiz uygulama bileşeni yolu')
    return value


def component_directory(root, value):
    from local_source_prepare import _path_has_link_component
    from path_safety import resolve_existing
    value = validate_component(value)
    candidate = root.joinpath(*PurePosixPath(value).parts)
    if _path_has_link_component(candidate) or not candidate.is_dir():
        raise ValueError('Seçilen bileşen bulunamadı veya bağlantı içeriyor.')
    checked = resolve_existing(candidate)
    if not checked.is_relative_to(resolve_existing(root)):
        raise ValueError('Bileşen kaynak kökünün dışında.')
    import os
    inventory = []
    for current, dirs, files in os.walk(checked, followlinks=False):
        dirs[:] = [name for name in dirs if name not in EXCLUDED
                   and not _path_has_link_component(Path(current) / name)]
        inventory.extend((Path(current) / name).relative_to(root).as_posix()
                         for name in files)
        if len(inventory) > 20000:
            raise ValueError('Bileşen kaynak ağacı sınırı aşıldı.')
    require_leaf_component(inventory, value)
    return checked


def reconcile_component_choice(components, selected):
    """Return a bounded, validated menu and an eligible current selection.

    This is display-only; a preserved selection never proves source freshness.
    """
    if not isinstance(components, (tuple, list)):
        return [], None
    available = []
    seen = set()
    for item in components[:256]:
        try:
            validate_component(item)
        except ValueError:
            continue
        if item not in seen:
            available.append(item)
            seen.add(item)
        if len(available) == 64:
            break
    return available, selected if selected in seen else None
