"""Canonical source-independent application profile engine.

All source kinds supply an identical POSIX-path file inventory and read(path).
This engine owns identity, product variants, icon precedence and manifest scheduling.
GitHub/ZIP/RAR/folder adapters own only listing/fetching and transport safety.
Read-only; profile hints are never publish or build authorization.
"""
from __future__ import annotations


# Profile resolution
import json
from pathlib import PurePosixPath




def _desktop_icon_path(files, desktop, read):
    """Resolve the declared desktop product artwork, never the web favicon.

    The same repository-relative path logic runs for folder, archive and GitHub.
    No file content is executed and sibling applications are not searched.
    """
    from pathlib import PurePosixPath
    from project_icon_discovery import FORMATS

    config = desktop.get('config') or ''
    data = desktop.get('config_data') or {}
    if not isinstance(data, dict):
        return ''
    base = PurePosixPath(config).parent
    parent = '' if str(base) == '.' else base.as_posix()
    directories = data.get('directories') or {}
    if not isinstance(directories, dict):
        directories = {}
    build_dir = directories.get('buildResources', 'build')
    app_dir = desktop.get('app_dir', '.')

    def safe_join(*parts):
        items = []
        for value in parts:
            if not isinstance(value, str) or not value or '\\' in value or ':' in value or '$' in value:
                return ''
            path = PurePosixPath(value)
            if path.is_absolute():
                return ''
            for segment in path.parts:
                if segment == '..':
                    if not items:
                        return ''
                    items.pop()
                elif segment not in ('.', ''):
                    items.append(segment)
        candidate = PurePosixPath(*items).as_posix()
        if PurePosixPath(candidate).suffix.lower() not in FORMATS:
            return ''
        return candidate if candidate in files else ''

    config_win = data.get('win') or {}
    declared = config_win.get('icon') if isinstance(config_win, dict) else None
    # electron-builder defaults to its buildResources directory for win.icon.
    if isinstance(declared, str):
        for parts in ((parent, declared), (parent, build_dir, declared),
                      (declared,)):
            candidate = safe_join(*parts)
            if candidate:
                return candidate

    # Some Electron apps declare their Windows icon in the owned package's build block.
    package_path = safe_join_package(app_dir)
    if package_path in files:
        try:
            value = read(package_path)
            package = json.loads(value) if isinstance(value, (str, bytes)) else value
            build = package.get('build') if isinstance(package, dict) else None
            win = build.get('win') if isinstance(build, dict) else None
            nested_icon = win.get('icon') if isinstance(win, dict) else None
            if isinstance(nested_icon, str):
                for parts in ((app_dir, nested_icon), (parent, nested_icon),
                              (parent, build_dir, nested_icon)):
                    candidate = safe_join(*parts)
                    if candidate:
                        return candidate
        except (ValueError, KeyError, TypeError, UnicodeError, OSError):
            pass

    # There is no explicit declaration: choose only one desktop-owned artwork.
    # In particular, never pick the Next.js public/favicon in the repository root.
    from source_card_icon import unique_product_artwork
    folders = {app_dir, parent}
    candidates = set()
    for folder in folders:
        if not isinstance(folder, str) or folder in ('', '.'):
            continue
        scoped = {name[len(folder) + 1:] for name in files if name.startswith(folder + '/')}
        candidate = unique_product_artwork(scoped)
        if candidate:
            candidates.add(folder + '/' + candidate)
    # Competing desktop assets are ambiguous: no lexical first-match.
    return next(iter(candidates)) if len(candidates) == 1 else ''


def safe_join_package(app_dir):
    from pathlib import PurePosixPath
    if not isinstance(app_dir, str) or '\\' in app_dir or ':' in app_dir or '..' in PurePosixPath(app_dir).parts:
        return ''
    return ('package.json' if app_dir in ('', '.') else app_dir.rstrip('/') + '/package.json')

def resolve_card_profile(paths, read, *, component=None, allow_auto_component=True):
    from source_intelligence import inspect_identity, inspect_component_identity
    from source_manifest_profile import declared_profile
    from source_components import discover_components
    from source_product_component import preferred_desktop_component
    from project_icon_discovery import discover
    from component_recipe_preview import recipe_hints

    from source_read_contract import TrackedManifestReader, evidence_for_fields
    files = set(paths)
    tracked_read = TrackedManifestReader(files, read)
    read = tracked_read
    components = discover_components(files)
    auto = None
    # A single explicit Electron Builder product may live in desktop/electron,
    # while its frontend lives at the root. The config and its referenced
    # package form one product, not two apps; never infer this from the name.
    desktop = None
    if component is None:
        from electron_project import inspect_reader
        def raw_read(name):
            try:
                value = read(name)
            except KeyError:
                if name == 'README.md':
                    return b''
                raise
            if isinstance(value, bytes):
                return value
            if isinstance(value, str):
                return value.encode('utf-8')
            return json.dumps(value, ensure_ascii=False).encode('utf-8')
        try:
            desktop = inspect_reader(files, raw_read)
        except (KeyError, ValueError, TypeError, OSError, UnicodeError, ImportError):
            desktop = None
    if component is None and allow_auto_component and desktop is None:
        auto = preferred_desktop_component(files, read)
        component = auto

    if component:
        from source_components import require_leaf_component
        require_leaf_component(files, component)
        prefix = component.rstrip('/') + '/'
        relative = {path[len(prefix):]: path for path in files if path.startswith(prefix)}
        if not relative:
            raise ValueError('Seçili bileşen boş')
        def scoped_read(name):
            if name not in relative:
                raise KeyError(name)
            return read(relative[name])
        scoped_files = set(relative)
        result = inspect_component_identity(files, read, component)
        hints = declared_profile(scoped_files, scoped_read)
        hints.update(recipe_hints(scoped_files, scoped_read))
        source_icon = result.get('icon_candidate') or ''
        if result.get('icon_ambiguous'):
            source_icon = ''
    else:
        prefix = ''
        scoped_files = files
        scoped_read = read
        result = inspect_identity(files, read)
        hints = declared_profile(files, read)
        hints.update(recipe_hints(files, read))
        source_icon = ''

    # Product declarations in Electron Builder are authoritative for the
    # displayed desktop product across *every* source adapter. Their versions
    # belong to the referenced desktop package, not the frontend package.
    if desktop:
        for field in ('name', 'version', 'publisher', 'app_id', 'url'):
            value = desktop.get('display_name') if field == 'name' and desktop.get('display_name') else desktop.get(field)
            if isinstance(value, str) and value.strip():
                hints[field] = value.strip()
        if desktop.get('nextjs'):
            hints['technology'] = 'Next.js + Electron'
        else:
            hints['technology'] = 'Electron'
        hints['engine'] = hints['technology']
        hints['_desktop_product'] = desktop.get('config')
        # Preserve the declared native executable/product identity separately from
        # the human-readable Next.js display title for every source adapter.
        native = desktop.get('name')
        display = desktop.get('display_name')
        if isinstance(native, str) and native.strip() and isinstance(display, str) and display.strip() and native.strip() != display.strip():
            hints['_native_name'] = native.strip()

    # Every adapter uses exactly the same explicit, deterministic precedence.
    identity = result.get('identity') or {}
    for field in ('name', 'version', 'publisher', 'app_id'):
        if identity.get(field) and not (desktop and desktop.get(field)):
            hints[field] = identity[field]
    if result.get('ambiguous_name') and not desktop:
        hints.pop('name', None)
    if result.get('technology') and not desktop:
        hints['technology'] = result['technology']
        hints['engine'] = result['technology']

    # An authored Tauri desktop owns its frontend and Cargo target. The
    # transport-neutral inventory also provides a usable recipe to both modes.
    rust_hints = {}
    if not desktop:
        from rust_windows_adapter import inventory_hints
        candidate = inventory_hints(scoped_files, scoped_read)
        if candidate and (candidate.get('technology') == 'Rust + Tauri' or
                          any('#' + mode + ':' in candidate.get('recipe', '') for mode in ('trunk', 'maturin', 'napi', 'neon', 'dioxus-web', 'leptos-ssr')) or
                          ('Cargo.toml' in scoped_files and not any(n in scoped_files for n in
                              ('pyproject.toml', 'requirements.txt', 'setup.py', 'package.json', 'CMakeLists.txt')))):
            rust_hints = candidate
            for key, value in candidate.items():
                if key == 'rust_recipes':
                    hints['_rust_recipe_choices'] = value
                elif key == 'rust_workspace_members':
                    continue  # internal ownership hint, not a profile field
                elif key == 'recipe' and hints.get('recipe'):
                    continue
                elif key == '_discovered_build_plan' and hints.get('_discovered_build_plan'):
                    continue
                elif key == '_version_editable' and (
                        hints.get('_version_editable') is True
                        or hints.get('_discovered_build_plan', '').startswith(('Windows Setup', 'PackPilot Setup'))):
                    continue
                else:
                    hints[key] = value

    # Classify hybrid product variants once for *all* source transports.
    # The icon belongs to the actual product, not an unrelated web/extension
    # package in the same repository. An ambiguous owner is not guessed.
    # Only inspect the selected application's inventory; never request a
    # sibling package from GitHub merely to classify technologies.
    variant_files = scoped_files if component else files
    variant_read = scoped_read if component else read
    variants = product_variants(variant_files, variant_read)
    hybrid = len({v['kind'] for v in variants}) > 1
    variant_ambiguous = False
    if desktop:
        source_icon = _desktop_icon_path(files, desktop, read)
    elif hybrid:
        scoped_variant_icon, variants, variant_ambiguous = select_product_icon(
            variant_files, variant_read)
        source_icon = prefix + scoped_variant_icon if scoped_variant_icon else ''
        if variant_ambiguous:
            source_icon = ''
    elif not source_icon and not result.get('icon_ambiguous'):
        def manifest_bytes(name):
            value = scoped_read(name)
            if isinstance(value, bytes):
                return value
            if isinstance(value, str):
                return value.encode('utf-8')
            return json.dumps(value, ensure_ascii=False).encode('utf-8')
        try:
            scoped_icon = discover(scoped_files, manifest_bytes, {})
            if scoped_icon:
                source_icon = prefix + scoped_icon
        except (ValueError, TypeError, KeyError, OSError, UnicodeError):
            pass
        if not source_icon:
            from source_card_icon import product_named_artwork, unique_product_artwork
            # Generated installer ICOs are often excluded from git; the authored
            # SVG/PNG with the EXACT product stem is still valid product artwork.
            safe_candidate = product_named_artwork(scoped_files, hints.get('name', ''))
            if not safe_candidate:
                safe_candidate = unique_product_artwork(scoped_files)
            if safe_candidate:
                source_icon = prefix + safe_candidate
    if source_icon and source_icon in files:
        hints['icon'] = source_icon
    else:
        hints.pop('icon', None)

    for field in ('entry', 'recipe', 'version', 'publisher', 'app_id', 'icon', 'url', 'test_recipe'):
        hints.setdefault(field, '')
    hints['_source_intelligence'] = result
    hints['_product_variants'] = variants
    hints['_variant_icon_ambiguous'] = variant_ambiguous
    from source_components import application_component_choices
    hints['_source_components'] = components
    hints['_application_components'] = application_component_choices(files, components)
    if not component and rust_hints:
        members = set(rust_hints.get('rust_workspace_members', ()))
        choices = hints['_application_components']
        if members and choices and set(choices) <= members:
            # These are Cargo build targets, not independent source snapshots.
            hints['_application_components'] = []
        # An explicit root Rust declaration selects a target, not a sub-tree
        # to discard. Keep shared source files in the authorized root.
        from rust_source_context import choose_manifest
        try:
            for n in ('packpilot-package.json', 'pilotage-package.json'):
                if n in files:
                    declaration = read(n)
                    settings = declaration.get('rust', {}) if isinstance(declaration, dict) else {}
                    if isinstance(settings, dict) and settings.get('manifest') and choose_manifest(files, settings):
                        hints['_application_components'] = []
                    break
        except (ValueError, TypeError, KeyError, OSError):
            pass
    hints['_component_root'] = component or ''
    if auto:
        hints['_auto_component'] = auto
    hints['_component_icon_ambiguous'] = bool(result.get('icon_ambiguous'))
    hints['_profile_conflicts'] = result.get('conflicts', {})
    # An explicit license-file declaration is a safe path reference, not a
    # request to read arbitrary files. All source adapters return the same
    # repository-relative value; local UI may display an absolute path.
    for config in ('packpilot-package.json', 'pilotage-package.json'):
        if config in scoped_files:
            try:
                declaration = scoped_read(config)
                license_file = declaration.get('license_file') if isinstance(declaration, dict) else None
                if isinstance(license_file, str) and license_file in scoped_files:
                    hints['license_file'] = prefix + license_file
                    break
            except (OSError, ValueError, KeyError, TypeError, UnicodeError):
                pass
    # Provenance must describe the value actually shown, not the root web
    # profile which may have been overridden by an owned desktop product.
    provenance = dict(result.get('provenance') or {})
    if desktop:
        package_path = safe_join_package(desktop.get('app_dir', '.'))
        config_path = desktop.get('config', '')
        for field, source in (('name', config_path), ('version', package_path),
                              ('publisher', package_path), ('app_id', config_path),
                              ('technology', config_path)):
            if hints.get(field) and source:
                provenance[field] = {'source': source, 'path': source,
                                     'rule': 'owned_desktop_product'}
    if rust_hints:
        manifest = (rust_hints.get('recipe') or 'Cargo.toml').split('#')[0]
        matching_config = PurePosixPath(manifest).with_name('tauri.conf.json').as_posix()
        config = matching_config if matching_config in scoped_files else next((n for n in ('src-tauri/tauri.conf.json', 'tauri.conf.json') if n in scoped_files), None)
        for field in ('name', 'version', 'app_id', 'technology', 'recipe'):
            if field in rust_hints and hints.get(field) == rust_hints[field]:
                path = (config if config and field in ('name', 'version', 'app_id', 'technology') else (rust_hints.get('recipe') or 'Cargo.toml').split('#')[0])
                provenance[field] = {'source': prefix + path, 'path': prefix + path, 'rule': 'cargo_tauri_declaration'}
    if hints.get('icon'):
        provenance['icon'] = {'source': hints['icon'], 'path': hints['icon'],
                              'rule': 'product_owned_artwork'}
    hints['_profile_provenance'] = provenance
    hints['_file_read_states'] = tracked_read.summary()
    hints['_field_evidence'] = evidence_for_fields(hints)
    hints['_evidence_incomplete'] = any(
        item['status'] in ('not_read', 'read_error')
        for item in hints['_file_read_states'].values())
    return hints

# Product variants and ownership
from pathlib import PurePosixPath


def _obj(read, name, files):
    if name not in files:
        return {}
    try:
        value = read(name)
    except (KeyError, OSError, ValueError, UnicodeError, TypeError):
        return {}
    return value if isinstance(value, dict) else {}


def _root(path):
    parent = PurePosixPath(path).parent.as_posix()
    return '' if parent == '.' else parent


def product_variants(paths, read):
    """Identify authored app variants, not arbitrary framework dependencies.

    The list is deterministic and contains no source-kind-dependent ordering.
    Technology evidence can coexist: a desktop wrapper plus frontend is one
    product when the wrapper owns its assets, not two interchangeable icons.
    """
    files = set(paths)
    result = []
    def add(kind, root, declaration, role):
        item = dict(kind=kind, root=root, declaration=declaration, role=role)
        if item not in result:
            result.append(item)

    for path in sorted(files):
        name = PurePosixPath(path).name.lower()
        root = _root(path)
        if name in ('electron-builder.yml', 'electron-builder.yaml', 'electron-builder.json'):
            add('electron', root, path, 'desktop')
        elif name in ('tauri.conf.json', 'tauri.conf.json5'):
            add('tauri', root.split('/src-tauri')[0] if root.endswith('src-tauri') else root, path, 'desktop')
        elif name.endswith(('.csproj', '.fsproj', '.vbproj')):
            add('dotnet', root, path, 'desktop-or-library')
        elif name.endswith('.spec') or name.endswith('.iss'):
            owner = root.rsplit('/', 1)[0] if root.split('/')[-1] in ('installer', 'packaging', 'paketleme') else root
            add('windows-installer', owner, path, 'desktop')
        elif name == 'pubspec.yaml':
            add('flutter', root, path, 'mobile-or-desktop')
        elif name == 'project.godot' or name.endswith(('.uproject', '.yyp')):
            add('game', root, path, 'game')
        elif name == 'manifest.json':
            data = _obj(read, path, files)
            if data.get('manifest_version') in (2, 3):
                add('browser-extension', root, path, 'extension')
        elif name == 'package.json':
            package = _obj(read, path, files)
            deps = {str(dep).lower() for group in ('dependencies', 'devDependencies')
                    for dep in (package.get(group) if isinstance(package.get(group), dict) else {})}
            build = package.get('build') if isinstance(package.get('build'), dict) else {}
            if 'electron' in deps or 'electron-builder' in deps or '@electron-forge/cli' in deps or build.get('appId'):
                add('electron', root, path, 'desktop')
            elif 'next' in deps or any(d in deps for d in ('react', 'vue', 'vite', '@angular/core')):
                add('web', root, path, 'web')
    return sorted(result, key=lambda v: (v['root'], v['kind'], v['declaration']))


def select_product_icon(paths, read, *, component=None):
    """Pick only owned, declared imagery in a hybrid source.

    Returns (icon, variants, ambiguous). Empty icon is deliberate when no
    declaration, incomplete input, or multiple equally valid product owners.
    Standalone source behavior remains with the pre-existing icon reader.
    """
    from project_icon_discovery import discover, discover_component
    files = set(paths)
    variants = product_variants(files, read)
    real = [v for v in variants if v['role'] != 'web']
    technologies = {v['kind'] for v in variants}
    # A single-technology project is handled by the current shared parser.
    if len(technologies) < 2 and not component:
        return '', variants, False
    if component:
        real = [v for v in real if v['root'] == component or
                (v['root'].startswith(component.rstrip('/') + '/'))]
    # A frontend is never the fallback owner for a declared desktop product.
    # A .NET app and its Inno/PyInstaller descriptor in the SAME product
    # root are complementary technologies, not competing applications.
    owners = {v['root'] for v in real}
    if len(owners) != 1:
        return '', variants, len(owners) > 1
    root = next(iter(owners))
    # Distinct declarations of one owner should agree on the icon. Using
    # declared_only prevents an unrelated frontend icon winning by filename.
    try:
        if root:
            from project_icon_discovery import discover_component
            # Discover's explicitly declared pass takes precedence, while the
            # scoped generic fallback is only safe if it lies within this owner.
            prefix = root + '/'
            scoped = {p[len(prefix):] for p in files if p.startswith(prefix)}
            def scoped_read(p):
                return read(prefix + p)
            candidate = discover(scoped, _raw_reader(scoped_read), declared_only=True)
            return (prefix + candidate if candidate else ''), variants, False
        candidate = discover(files, _raw_reader(read), declared_only=True)
        return candidate or '', variants, False
    except (ValueError, KeyError, OSError, TypeError, UnicodeError):
        return '', variants, True


def _raw_reader(read):
    """Adapt decoded manifests to the existing read-only icon parser."""
    import json
    def raw(name):
        value = read(name)
        if isinstance(value, bytes):
            return value
        if isinstance(value, str):
            return value.encode('utf-8')
        return json.dumps(value, ensure_ascii=False).encode('utf-8')
    return raw

# Shared manifest scheduling
from pathlib import PurePosixPath


def card_manifest_priority(paths):
    """Prioritize genuine application identity declarations, regardless of stack.

    This is a read scheduling policy, not a second technology/identity parser:
    decoded data is still passed through the shared local/ZIP readers.  Skip
    unrelated CI, quality and release inputs for the initial application card.
    """
    from source_manifest_readers import relevant_manifests
    paths = frozenset(paths)
    eligible = relevant_manifests(paths).intersection(paths)
    # The application card consumes declarative identity, not workflow,
    # installer scripts, code, dependency lockfiles or release policies.
    identity_names = {
        'packpilot-package.json', 'pilotage-package.json', 'metadata/PACKAGE_INFO.json', 'PACKAGE_INFO.json', 'package.json',
        'electron-builder.json', 'pyproject.toml', 'Cargo.toml', 'go.mod',
        'pom.xml', 'pubspec.yaml', 'manifest.json', 'manifest.webmanifest',
        'Info.plist', 'AndroidManifest.xml', 'CMakeLists.txt', 'FyneApp.toml',
        'wails.json', 'tauri.conf.json', 'project.godot', 'composer.json',
        'build.zig.zon', 'mix.exs', 'build.gradle', 'build.gradle.kts',
        'windows-build.json', 'VERSION', 'metadata/VERSION.txt', 'VERSION.txt', 'RELEASE-INFO.json',
        'release-config.json',
        'gradle.properties', 'setup.cfg', 'setup.py', 'requirements.txt', 'version.py', '_version.py',
        'electron-builder.yml', 'electron-builder.yaml',
        'DefaultGame.ini', 'ProjectSettings.asset', 'options_windows.yy',
    }
    identity_suffixes = ('.csproj', '.fsproj', '.vbproj', '.vcxproj',
                         '.uproject', '.yyp', '.lpi', '.dproj')
    def _is_root_requirements(p):
        parts = PurePosixPath(p).parts
        if len(parts) != 1:
            return False
        lower = parts[0].casefold()
        return lower == 'requirements.txt' or (lower.startswith('requirements-') and lower.endswith('.txt'))

    eligible = {p for p in eligible if PurePosixPath(p).name in identity_names
                or _is_root_requirements(p)
                or p.lower().endswith(identity_suffixes)}
    # Some products declare their only version/icon in a setup recipe while
    # package.json merely names a build tool. Retain a bounded number of
    # setup manifests as low-priority identity candidates, not the whole CI.
    setup_candidates = sorted((p for p in relevant_manifests(paths).intersection(paths)
                               if p.lower().endswith(('.iss', '.spec'))),
                              key=lambda p: (len(PurePosixPath(p).parts), p.casefold()))
    # Installer scripts are consulted on demand if the primary card does not
    # contain a version; downloading them for every product slows GitHub.
    if not eligible:
        eligible.update(setup_candidates[:3])
    explicit = {'packpilot-package.json', 'pilotage-package.json', 'metadata/PACKAGE_INFO.json', 'PACKAGE_INFO.json',
                'package.json', 'electron-builder.json', 'pyproject.toml', 'requirements.txt',
                'Cargo.toml', 'go.mod', 'pom.xml', 'pubspec.yaml',
                'manifest.json', 'manifest.webmanifest', 'release-config.json', 'Info.plist',
                'AndroidManifest.xml', 'CMakeLists.txt', 'FyneApp.toml',
                'wails.json', 'tauri.conf.json', 'project.godot',
                'composer.json', 'build.zig.zon', 'mix.exs'}
    # A declared product config makes its adjacent package manifest more
    # significant than unrelated workspace packages. This rule uses the
    # *manifest relationships*, not application names or transport type.
    product_configs = {p for p in eligible if PurePosixPath(p).name in
                       ('electron-builder.yml', 'electron-builder.yaml',
                        'electron-builder.json', 'tauri.conf.json',
                        'packpilot-package.json', 'pilotage-package.json')}
    product_roots = {PurePosixPath(p).parent.as_posix() for p in product_configs}
    def rank(path):
        leaf = PurePosixPath(path).name
        parts = PurePosixPath(path).parts
        parent = PurePosixPath(path).parent.as_posix()
        # Explicit product declarations and their siblings first, then root
        # identities, then unrelated nested packages and setup candidates.
        owned = path in product_configs or (parent in product_roots and
                  leaf in ('package.json', 'Cargo.toml', 'pyproject.toml'))
        priority = (0 if owned else
                    1 if (len(parts) == 1 and (leaf in explicit or _is_root_requirements(path))) else
                    2 if path.lower().endswith(('.csproj', '.fsproj', '.vbproj',
                        '.vcxproj', '.uproject', '.yyp', '.lpi', '.dproj')) else
                    3 if leaf in explicit else 4)
        return (priority, len(parts), path.casefold())
    return sorted(eligible, key=rank)



def identity_backfill_candidates(paths, *, already, component=None, missing=()):
    """Select further *declarative* identity evidence, never arbitrary source.

    This changes read scheduling only. All values are interpreted by the exact
    same resolve_card_profile() used for local files and archives. An explicit
    component is scoped so a sibling package cannot supply its product ID.
    """
    from source_manifest_readers import relevant_manifests
    paths = frozenset(paths)
    eligible = relevant_manifests(paths).intersection(paths) - set(already)
    if component:
        prefix = component.rstrip('/') + '/'
        eligible = {p for p in eligible if p.startswith(prefix)}
    # A setup declaration can be a product's only version source. Prefer
    # declarative build/package identities over dependency-only packages.
    product_basenames = {
        'packpilot-package.json', 'pilotage-package.json', 'metadata/PACKAGE_INFO.json', 'PACKAGE_INFO.json',
        'electron-builder.yml', 'electron-builder.yaml', 'electron-builder.json',
        'tauri.conf.json', 'RELEASE-INFO.json', 'release-config.json', 'VERSION', 'metadata/VERSION.txt', 'VERSION.txt',
        'pubspec.yaml', 'pyproject.toml', 'requirements.txt', 'Cargo.toml', 'composer.json',
        'Info.plist', 'AndroidManifest.xml', 'ProjectSettings.asset',
        'project.godot', 'wails.json', 'FyneApp.toml', 'DefaultGame.ini',
    }
    identity_suffixes = ('.iss', '.spec', '.csproj', '.fsproj', '.vbproj',
                         '.vcxproj', '.uproject', '.yyp', '.dproj', '.lpi')
    # Only missing required identity justifies probing installer scripts.
    # A missing icon/app ID may justify looking at another declarative product
    # manifest (.csproj, builder, Tauri), but not downloading arbitrary setup
    # scripts in an otherwise complete project.
    product_suffixes = ('.csproj', '.fsproj', '.vbproj', '.vcxproj',
                        '.uproject', '.yyp', '.dproj', '.lpi')
    missing = set(missing)
    setup_suffixes = set()
    if {'name', 'version', 'publisher'} & missing:
        setup_suffixes.add('.iss')
    if {'name', 'version'} & missing:
        setup_suffixes.add('.spec')
    setup_suffixes = tuple(setup_suffixes)

    def rank(path):
        leaf = PurePosixPath(path).name
        setup = path.lower().endswith(setup_suffixes)
        explicit = leaf in product_basenames
        # A missing version in a setup script is more useful than dozens of
        # unrelated library projects; preserve this priority on all transports.
        category = 0 if setup else 1 if explicit else 2
        return (category, len(PurePosixPath(path).parts), path.casefold())
    candidates = {p for p in eligible if PurePosixPath(p).name in product_basenames
                  or (len(PurePosixPath(p).parts) == 1 and PurePosixPath(p).name.casefold().startswith('requirements-') and PurePosixPath(p).name.casefold().endswith('.txt'))
                  or p.lower().endswith(product_suffixes)
                  or p.lower().endswith(setup_suffixes)}
    return sorted(candidates, key=rank)
