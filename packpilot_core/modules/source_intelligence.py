"""Read-only, bounded and explainable application identity evidence.

Stage 1 of the source intelligence library.  This module does not run any
source code, build scripts or network operations.  The reader is provided by
existing validated local/archive/GitHub source adapters.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import PurePosixPath
from collections.abc import Mapping

from source_manifest_profile import declared_profile
from source_intelligence_catalog import catalogue
from source_windows_recipe import inno_settings, installer_identity

IDENTITY_FIELDS = ('name', 'version', 'publisher', 'app_id', 'url', 'description', 'license')
MAX_FILES = 20_000
MAX_TEXT = 128 * 1024
MAX_VALUE = 256


@dataclass(frozen=True)
class IdentityEvidence:
    field: str
    value: str
    source: str
    rule: str
    priority: int


def _safe_files(paths):
    if not isinstance(paths, (set, list, tuple, Mapping)) or len(paths) > MAX_FILES:
        raise ValueError('Kaynak ağacı sınırı aşıldı veya geçersiz')
    result = set()
    for value in paths:
        if not isinstance(value, str) or not value or '\\' in value or '\x00' in value:
            continue
        posix = PurePosixPath(value)
        if posix.is_absolute() or '..' in posix.parts or ':' in value:
            continue
        result.add(value)
    return result


def _value(value):
    return value.strip()[:MAX_VALUE] if isinstance(value, str) else ''


def select_display_name(evidence, fallback=''):
    """Choose an authored product name, never an arbitrary technical package slug.

    Only the strongest uniquely declared value wins.  Nested projects with
    equally authoritative but conflicting names remain unresolved rather than
    depending on traversal order.  This is display-only, never identity/auth.
    """
    names = [item for item in evidence if item.field == 'name']
    if not names:
        return _value(fallback), None, False
    strongest = max(item.priority for item in names)
    best = [item for item in names if item.priority == strongest]
    distinct = {item.value for item in best}
    if len(distinct) != 1:
        # If the pre-existing profile has chosen one of multiple candidates,
        # do not perpetuate an accidental arbitrary selection.
        return '', None, True
    value = best[0].value
    return value, best[0], False


def inspect_identity(paths, read):
    """Produce a selected identity, ordered evidence, conflicts and unknowns.

    ``read(path)`` must return decoded manifests or bounded text, per the
    existing source adapters. Never treat this result as execution permission.
    """
    files = _safe_files(paths)
    from source_components import discover_components
    components = discover_components(files)
    profile = declared_profile(files, read)
    evidence = []

    def emit(field, value, source, rule, priority):
        value = _value(value)
        if field in IDENTITY_FIELDS and value:
            evidence.append(IdentityEvidence(field, value, source, rule, priority))

    def obj(path):
        if path not in files:
            return {}
        try:
            result = read(path)
        except (OSError, ValueError, TypeError, KeyError, UnicodeError):
            return {}
        return result if isinstance(result, dict) else {}

    for path in ('packpilot-package.json', 'pilotage-package.json'):
        config = obj(path)
        for field, key, priority in (
            ('name', 'display_name', 100), ('name', 'name', 95),
            ('version', 'version', 95), ('publisher', 'publisher', 95),
            ('publisher', 'owner', 90), ('app_id', 'app_id', 95),
            ('url', 'url', 90), ('description', 'description', 90),
        ):
            emit(field, config.get(key), path, key, priority)

    package = obj('package.json')
    build = package.get('build') if isinstance(package.get('build'), dict) else {}
    builder = obj('electron-builder.json')
    for path, config in (('electron-builder.json', builder), ('package.json#build', build)):
        emit('name', config.get('productName'), path, 'productName', 90)
        emit('app_id', config.get('appId'), path, 'appId', 85)
    emit('name', package.get('productName'), 'package.json', 'productName', 85)
    emit('name', package.get('name'), 'package.json', 'name', 50)
    for key in ('version', 'description', 'license'):
        emit(key, package.get(key), 'package.json', key, 70)
    author = package.get('author')
    emit('publisher', author.get('name') if isinstance(author, dict) else author,
         'package.json', 'author', 70)
    emit('url', package.get('homepage'), 'package.json', 'homepage', 65)

    py = obj('pyproject.toml')
    project = py.get('project') if isinstance(py.get('project'), dict) else {}
    tool = py.get('tool') if isinstance(py.get('tool'), dict) else {}
    poetry = tool.get('poetry') if isinstance(tool.get('poetry'), dict) else {}
    for path, config in (('pyproject.toml#project', project), ('pyproject.toml#poetry', poetry)):
        for field in ('name', 'version', 'description', 'license'):
            val = config.get(field)
            if field == 'license' and isinstance(val, dict):
                val = val.get('text')
            emit(field, val, path, field, 75)
        authors = config.get('authors')
        if isinstance(authors, list) and authors:
            first = authors[0]
            emit('publisher', first.get('name') if isinstance(first, dict) else first,
                 path, 'authors', 75)

    windows = obj('windows-build.json')
    emit('name', windows.get('application'), 'windows-build.json', 'application', 65)
    emit('app_id', windows.get('app_id'), 'windows-build.json', 'app_id', 75)
    manifests = sorted(p for p in files if p.lower().endswith('.iss'))
    for path in manifests[:100]:
        try:
            content = read(path)
            if isinstance(content, str) and len(content) <= MAX_TEXT:
                identity = installer_identity(content, inno_settings(content), environment={})
                for field in ('name', 'version', 'publisher', 'app_id'):
                    emit(field, identity.get(field), path, 'inno-setup', 85)
        except (OSError, ValueError, TypeError, KeyError, UnicodeError):
            pass

    if 'manifest.json' in files:
        manifest = obj('manifest.json')
        if manifest.get('manifest_version') in (2, 3):
            for field in ('name', 'version', 'description'):
                emit(field, manifest.get(field), 'manifest.json', field, 75)

    # .NET identity provenance comes from the same bounded MSBuild reader used
    # for capability discovery. These observations do not override the legacy
    # profile selection policy, especially with multiple .NET projects.
    capabilities = catalogue(files, read)
    literal_fields = {
        'python_app_name': ('name', 65), 'python_app_version': ('version', 65),
        'python_app_publisher': ('publisher', 65), 'application_name': ('name', 60),
        'application_version': ('version', 60), 'application_publisher': ('publisher', 60),
        'app_display_name': ('name', 85), 'package_name': ('app_id', 70), 'version_name': ('version', 75),
        'capacitor_appName': ('name', 85), 'capacitor_appId': ('app_id', 80),
        'pwa_name': ('name', 80), 'pwa_short_name': ('name', 55), 'pwa_id': ('app_id', 65),
        'composer_name': ('name', 60), 'composer_version': ('version', 65),
        'ruby_name': ('name', 60), 'ruby_version': ('version', 60), 'elixir_app': ('name', 60),
        'elixir_version': ('version', 60), 'zig_name': ('name', 65), 'zig_version': ('version', 65),
        'haskell_name': ('name', 65), 'haskell_version': ('version', 65),
        'lua_package': ('name', 60), 'lua_version': ('version', 60),
        'delphi_productname': ('name', 65), 'delphi_productversion': ('version', 65),
        'lazarus_title': ('name', 65)}
    for claim in capabilities['groups'].get('identity', []):
        pair = literal_fields.get(claim['field'])
        if pair:
            emit(pair[0], claim['value'], claim['source'], claim['rule'], pair[1])
    for claim in capabilities['groups'].get('source', []):
        if claim['field'] == 'python_project_url':
            emit('url', claim['value'], claim['source'], claim['rule'], 65)
    python_product_fields = {
        'flet_product': ('name', 90), 'flet_company': ('publisher', 85),
        'flet_bundle_id': ('app_id', 85), 'briefcase_formal_name': ('name', 90),
        'briefcase_version': ('version', 80), 'briefcase_author': ('publisher', 75),
    }
    for claim in capabilities['groups']['architecture']:
        field = python_product_fields.get(claim['field'])
        if field and claim['rule'].startswith(('flet.pyproject.', 'briefcase.app.')):
            emit(field[0], claim['value'], claim['source'], claim['rule'], field[1])
    for claim in capabilities['groups']['architecture']:
        family_rule = claim['rule']
        if family_rule.startswith(('flutter.', 'dart.', 'apple.plist.', 'swift.package.',
                                    'godot.', 'unity.', 'unreal.', 'gamemaker.')):
            field = {'declared_name': 'name', 'declared_version': 'version',
                     'declared_publisher': 'publisher',
                     'application_id': 'app_id', 'bundle_name': 'name'}.get(claim['field'])
            if field and claim['confidence'] == 'declared':
                emit(field, claim['value'], claim['source'], family_rule,
                     75 if claim['field'] != 'bundle_name' else 65)
    for claim in capabilities['groups']['architecture']:
        if (PurePosixPath(claim['source']).parent == PurePosixPath('.')
                and claim['confidence'] == 'declared'
                and claim['rule'].startswith(('electron-builder.', 'electron-forge.'))):
            field = {'desktop_productName': 'name', 'desktop_appId': 'app_id'}.get(claim['field'])
            if field:
                emit(field, claim['value'], claim['source'], claim['rule'], 90 if field == 'name' else 85)
    dotnet_keys = {
        'declared_product': ('name', 85),
        'declared_title': ('name', 80),
        'declared_assemblyname': ('name', 70),
        'declared_version': ('version', 80),
        'declared_versionprefix': ('version', 75),
        'declared_company': ('publisher', 80),
        'declared_authors': ('publisher', 65),
        'declared_description': ('description', 65),
        'declared_packageprojecturl': ('url', 65),
        'declared_applicationid': ('app_id', 80),
        'declared_packagelicenseexpression': ('license', 65),
    }
    for claim in capabilities['groups']['architecture']:
        pair = dotnet_keys.get(claim['field'])
        if pair and claim['rule'].startswith('msbuild.'):
            emit(pair[0], claim['value'], claim['source'], claim['rule'], pair[1])

    # Rust/Tauri identity evidence: declarations are discoverable across nested
    # workspaces, but do not silently select an arbitrary package as the app.
    rust_keys = {'declared_name': ('name', 55),
                 'declared_version': ('version', 65),
                 'declared_description': ('description', 60),
                 'declared_license': ('license', 60),
                 'declared_repository': ('url', 55),
                 'declared_homepage': ('url', 55),
                 'tauri_productname': ('name', 85),
                 'tauri_version': ('version', 80),
                 'tauri_identifier': ('app_id', 80)}
    for claim in capabilities['groups']['architecture']:
        pair = rust_keys.get(claim['field'])
        if pair and (claim['rule'].startswith('cargo.package.') or
                     claim['rule'].startswith('tauri.')):
            emit(pair[0], claim['value'], claim['source'], claim['rule'], pair[1])

    # C/C++ evidence: keep names and versions from CMake, Meson, qmake,
    # vcpkg and Visual C++ with their source provenance. Never choose one of
    # several nested projects without an explicit application selection.
    cpp_keys = {'declared_name': ('name', 58),
                'version': ('version', 60),
                'description': ('description', 55),
                'homepage': ('url', 55)}
    for claim in capabilities['groups']['architecture']:
        pair = cpp_keys.get(claim['field'])
        if pair and (claim['rule'].startswith(('cmake.', 'meson.', 'qmake.',
                                               'vcpkg.', 'vcxproj.'))):
            emit(pair[0], claim['value'], claim['source'], claim['rule'], pair[1])

    # JVM identities are evidenced by literal Maven/Gradle declarations.
    # Nested modules remain separate candidates; no arbitrary module becomes
    # the primary app simply because it was encountered first.
    jvm_keys = {'declared_name': ('name', 65), 'artifact_id': ('name', 48),
                'version': ('version', 65), 'description': ('description', 55),
                'homepage': ('url', 55)}
    for claim in capabilities['groups']['architecture']:
        pair = jvm_keys.get(claim['field'])
        if pair and claim['rule'].startswith(('maven.', 'gradle.')):
            emit(pair[0], claim['value'], claim['source'], claim['rule'], pair[1])

    # Go project metadata: framework product names outrank Go module paths.
    go_keys = {'declared_name': ('name', 75), 'version': ('version', 65),
               'publisher': ('publisher', 70), 'author': ('publisher', 55),
               'app_id': ('app_id', 70)}
    for claim in capabilities['groups']['architecture']:
        pair = go_keys.get(claim['field'])
        if pair and claim['rule'].startswith(('wails.', 'fyne.', 'goreleaser.')):
            emit(pair[0], claim['value'], claim['source'], claim['rule'], pair[1])

    # All source adapters use the same display-name decision. Other fields
    # retain their existing, technology-aware profile selection policy.
    selected = {field: _value(profile.get(field)) for field in IDENTITY_FIELDS
                if _value(profile.get(field))}
    for field in ('version', 'publisher', 'app_id'):
        if not selected.get(field):
            choices = [item for item in evidence if item.field == field]
            best = max((item.priority for item in choices), default=0)
            values = {item.value for item in choices if item.priority == best}
            if len(values) == 1:
                selected[field] = next(iter(values))
    resolved_name, name_evidence, ambiguous_name = select_display_name(
        evidence, profile.get('name', ''))
    if resolved_name:
        selected['name'] = resolved_name
    else:
        selected.pop('name', None)
    evidence.sort(key=lambda e: (e.field, -e.priority, e.source, e.value))
    conflicts = {}
    for field in IDENTITY_FIELDS:
        choices = {e.value for e in evidence if e.field == field}
        if len(choices) > 1:
            conflicts[field] = sorted(choices)
    unknown = [field for field in IDENTITY_FIELDS if field not in selected]
    provenance = {}
    for field, value in selected.items():
        matches = [e for e in evidence if e.field == field and e.value == value]
        provenance[field] = asdict(matches[0]) if matches else {
            'field': field, 'value': value, 'source': 'existing-profile-reader',
            'rule': 'declared_profile', 'priority': 0,
        }
    if capabilities.get('python_subtechnology_coverage') is not None:
        from source_intelligence_python_coverage import assess_python_subtechnologies
        capabilities['python_subtechnology_coverage'] = assess_python_subtechnologies(
            files, capabilities['groups'], identity_evidence=[asdict(e) for e in evidence])

    technology = _value(profile.get('technology'))
    if not technology or technology.startswith('Windows ·'):
        detected = capabilities.get('routing', {}).get('detected_families', [])
        labels = {'python': 'Python', 'javascript': 'JavaScript / TypeScript', 'mobile': 'Android / Capacitor',
                  'web': 'Web / PWA', 'extensions': 'Tarayıcı eklentisi'}
        concrete = [labels[family] for family in detected if family in labels]
        if concrete:
            technology = ' + '.join(concrete)
        if 'other' in detected and not concrete:
            technologies = []
            for label, match in (('PHP', lambda name: name == 'composer.json'),
                ('Ruby', lambda name: name in ('Gemfile', 'Gemfile.lock') or name.endswith('.gemspec')),
                ('Elixir', lambda name: name == 'mix.exs'), ('Zig', lambda name: name in ('build.zig', 'build.zig.zon')),
                ('Delphi', lambda name: name.endswith('.dproj')), ('Lazarus / Pascal', lambda name: name.endswith('.lpi')),
                ('Haskell', lambda name: name.endswith('.cabal')), ('Lua / LuaRocks', lambda name: name.endswith('.rockspec'))):
                if any(match(PurePosixPath(path).name) for path in files):
                    technologies.append(label)
            technology = ' + '.join(technologies)
    if not technology:
        framework_candidates = {claim['value'] for claim in capabilities['groups']['architecture']
                                if claim['field'] == 'framework'
                                and claim['rule'].startswith(('godot.', 'unity.', 'unreal.', 'gamemaker.', 'flutter.', 'dart.', 'apple.', 'swift.'))}
        if len(framework_candidates) == 1:
            technology = next(iter(framework_candidates))
    if technology == 'Node.js':
        arch_values = {claim.get('value') for claim in capabilities['groups']['architecture']
                       if claim.get('field') == 'framework'}
        if 'Tauri' in arch_values or 'Tauri JS' in arch_values:
            technology = 'Rust + Tauri'
        else:
            frontend = {claim['value'] for claim in capabilities['groups']['architecture']
                        if claim.get('field') == 'framework'
                        and claim.get('confidence') == 'declared'
                        and str(claim.get('rule', '')).startswith('package.')
                        and claim.get('value') in ('React', 'Vue', 'Angular', 'Svelte', 'Vite')}
            if len(frontend) == 1:
                technology = next(iter(frontend)) + ' / Node.js'
            elif len(frontend) > 1:
                ordered = sorted(frontend, key=lambda v: (v == 'Vite', v))
                technology = ' + '.join(ordered[:2]) + ' / Node.js'
    if technology == 'Python':
        from source_intelligence_python_coverage import REGISTRY
        packager_keys = ('pyinstaller', 'nuitka', 'cx_freeze', 'briefcase')
        application_frameworks = {value for key, record in REGISTRY.items()
                                  if key not in packager_keys
                                  for value in record.get('framework', ())}
        packager_frameworks = {value for key, record in REGISTRY.items()
                               if key in packager_keys
                               for value in record.get('framework', ())}
        frameworks = {claim['value'].split(' / ', 1)[0]
                      for claim in capabilities['groups']['architecture']
                      if claim.get('rule') == 'python-declared-dependency'
                      and claim.get('value') in application_frameworks}
        if frameworks:
            technology = 'Python + ' + ' + '.join(sorted(frameworks)[:2])
        else:
            packagers = {claim['value'].split(' / ', 1)[0]
                         for claim in capabilities['groups']['architecture']
                         if claim.get('rule') == 'python-declared-dependency'
                         and claim.get('value') in packager_frameworks}
            if len(packagers) == 1:
                technology = 'Python + ' + next(iter(packagers))
    return {
        'schema': 1,
        'components': components,
        'identity': selected,
        'technology': technology,
        'evidence': [asdict(e) for e in evidence],
        'provenance': provenance,
        'conflicts': conflicts,
        'ambiguous_name': ambiguous_name,
        'unknown': unknown,
        'capabilities': capabilities,
        'execution_authorized': False,
    }


def apply_identity_hints(hints, snapshot):
    result = dict(hints)
    for key, value in snapshot.get('identity', {}).items():
        if value and not result.get(key):
            result[key] = value
    technology = snapshot.get('technology')
    if technology:
        result['technology'] = technology
    if technology:
        result['engine'] = technology
    return result



def inspect_component_identity(paths, read, component):
    """Inspect only an explicitly chosen component of a multi-app repository.

    The repository-relative reader is already allowlisted and bounded by its
    caller. Paths and evidence are remapped back to the repository namespace
    after inspecting the component in isolation. This is evidence, not build
    or publishing authorization.
    """
    if not isinstance(component, str) or not component or len(component) > 240 or "\\" in component or ":" in component:
        raise ValueError('Geçersiz uygulama bileşeni yolu')
    scope = PurePosixPath(component)
    if scope.is_absolute() or any(part in ('.', '..') for part in scope.parts) or scope.as_posix() != component:
        raise ValueError('Geçersiz uygulama bileşeni yolu')
    inventory = _safe_files(paths)
    from source_components import require_leaf_component
    require_leaf_component(inventory, component)
    relative = {}
    for filename in sorted(inventory):
        path = PurePosixPath(filename)
        try:
            local = path.relative_to(scope)
        except ValueError:
            continue
        if local.as_posix() != '.':
            relative[local.as_posix()] = filename
    if not relative:
        raise ValueError('Seçilen uygulama bileşeninde dosya bulunamadı')

    def component_read(name):
        if name not in relative:
            raise KeyError(name)
        return read(relative[name])

    result = inspect_identity(list(relative), component_read)
    result['component_profile'] = declared_profile(list(relative), component_read)
    from component_recipe_preview import recipe_hints
    result['component_profile'].update(recipe_hints(relative, component_read))

    def repath(value):
        if not isinstance(value, str) or not value:
            return value
        # Provenance carries virtual source anchors such as package.json#build.
        base, sep, suffix = value.partition('#')
        if base in relative:
            return relative[base] + (sep + suffix if sep else '')
        return value

    for claim in result['evidence']:
        claim['source'] = repath(claim.get('source'))
        claim['component'] = component
    for claim in result['provenance'].values():
        claim['source'] = repath(claim.get('source'))
        claim['component'] = component
    for claims in result['capabilities'].get('groups', {}).values():
        for claim in claims:
            if isinstance(claim, dict) and 'source' in claim:
                claim['source'] = repath(claim['source'])
                claim['component'] = component
    result['component_root'] = component
    # The result never implies another component's icon. An ambiguous icon
    # remains unresolved until the user explicitly selects one.
    from project_icon_discovery import icon_candidates, select_icon_candidate
    icons = icon_candidates(inventory, component=component)
    result['icon_candidates'] = icons
    try:
        result['icon_candidate'] = select_icon_candidate(inventory, component=component)
        result['icon_ambiguous'] = False
    except ValueError:
        result['icon_candidate'] = None
        result['icon_ambiguous'] = True
    result['icon_verified'] = False  # Names alone do not prove a valid image.
    # Resolve component artwork using its *declarative* manifests before
    # filename heuristics, regardless of whether it has an .iss or .spec.
    # Conflicting explicit declarations must stay unresolved, never fall back
    # to a filename that happens to sort first.
    if any(path.lower().endswith(('.spec', '.iss', '.csproj', '.fsproj', '.rc'))
           or path in ('package.json', 'packpilot-package.json',
                       'pilotage-package.json', 'manifest.json',
                       'tauri.conf.json', 'src-tauri/tauri.conf.json')
           for path in relative):
        from project_icon_discovery import discover
        import json
        def artwork_read(name):
            value = component_read(name)
            if isinstance(value, bytes):
                return value
            return (value if isinstance(value, str) else json.dumps(value)).encode('utf-8')
        try:
            artwork = discover(relative, artwork_read, declared_only=True)
            if artwork:
                result['icon_candidate'] = relative[artwork]
                result['icon_ambiguous'] = False
        except ValueError:
            result['icon_candidate'] = None
            result['icon_ambiguous'] = True
        except (OSError, TypeError, KeyError, UnicodeError):
            pass
    return result


def _bounded_local_inventory(root, *, source_root=None):
    """Pruned, link-safe static inventory; generated dependencies are never crawled.

    A limit is checked as files are seen, including irrelevant extensions.
    The caller still enforces the manifest allowlist before reading bytes.
    """
    import os
    from pathlib import Path
    from local_source_prepare import _path_has_link_component
    from technology_detection import IGNORED_DIRECTORIES

    root = Path(root)
    base = Path(source_root) if source_root is not None else root
    inventory = []
    for current, dirs, files in os.walk(root, followlinks=False):
        parent = Path(current)
        dirs[:] = sorted(name for name in dirs
                         if name not in IGNORED_DIRECTORIES
                         and not _path_has_link_component(parent / name))
        for name in sorted(files):
            item = parent / name
            if _path_has_link_component(item):
                continue
            inventory.append(item.relative_to(base).as_posix())
            if len(inventory) > MAX_FILES:
                raise ValueError('Kaynak ağacı sınırı aşıldı')
    return inventory


def inspect_local_component_identity(root, component):
    """Safe static local inspection respecting junction/symlink boundaries."""
    from pathlib import Path
    from local_source_prepare import _path_has_link_component
    from source_manifest_readers import relevant_manifests, decode_manifest
    root = Path(root)
    if _path_has_link_component(root) or not root.is_dir():
        raise ValueError('Güvensiz yerel kaynak kökü')
    # Validate the requested sub-root before traversal, rejecting link pivots.
    scope = PurePosixPath(component) if isinstance(component, str) and '\\' not in component else PurePosixPath('..')
    if (not isinstance(component, str) or not component or len(component) > 240
            or ':' in component or scope.is_absolute() or '..' in scope.parts
            or scope.as_posix() != component):
        raise ValueError('Geçersiz uygulama bileşeni yolu')
    target_root = root.joinpath(*scope.parts)
    if _path_has_link_component(target_root) or not target_root.is_dir():
        raise ValueError('Güvensiz uygulama bileşeni kökü')
    paths = _bounded_local_inventory(target_root, source_root=root)
    allowed = relevant_manifests({PurePosixPath(path).relative_to(scope).as_posix() for path in paths})
    def reader(name):
        relative = PurePosixPath(name).relative_to(scope).as_posix()
        if relative not in allowed or name not in paths:
            raise KeyError(name)
        item = root.joinpath(*PurePosixPath(name).parts)
        if _path_has_link_component(item) or not item.is_file() or item.stat().st_size > MAX_TEXT:
            raise ValueError('Güvensiz veya büyük metadata')
        return decode_manifest(relative, item.read_bytes())
    return inspect_component_identity(paths, reader, component)


def inspect_local_identity(root, paths=None):
    """Read local project declarations without following links or executing files."""
    from pathlib import Path
    from local_source_prepare import _path_has_link_component
    from source_manifest_readers import relevant_manifests, decode_manifest
    root = Path(root)
    if _path_has_link_component(root) or not root.is_dir():
        raise ValueError('Güvensiz yerel kaynak kökü')
    if paths is None:
        paths = _bounded_local_inventory(root)
    files = _safe_files(paths)
    allowed = relevant_manifests(files)

    def read(name):
        if name not in allowed or name not in files:
            raise KeyError(name)
        target = root / name
        if _path_has_link_component(target) or not target.is_file() or target.stat().st_size > MAX_TEXT:
            raise ValueError('Güvensiz veya büyük metadata')
        return decode_manifest(name, target.read_bytes())

    return inspect_identity(files, read)


def inspect_zip_identity(path):
    """Read ZIP declarations with the same archive inventory security gate."""
    from zipfile import ZipFile
    from project_roots import zip_project_entries
    from generic_exe import validate_zip_inventory
    from source_manifest_readers import decode_manifest, relevant_manifests
    with ZipFile(path) as archive:
        validate_zip_inventory(archive)
        _, entries = zip_project_entries(archive)
        files = _safe_files([str(n) for n in entries])
        allowed = relevant_manifests(files)

        def read(name):
            if name not in files or name not in allowed:
                raise KeyError(name)
            entry = entries[PurePosixPath(name)]
            if entry.file_size > MAX_TEXT or entry.flag_bits & 1:
                raise ValueError('Güvensiz veya büyük metadata')
            return decode_manifest(name, archive.read(entry))

        return inspect_identity(files, read)


def inspect_zip_component_identity(path, component):
    """Inspect a selected app in ZIP or supported RAR/TAR without extraction."""
    from archive_metadata_reader import open_metadata_archive
    from project_roots import zip_project_entries
    from generic_exe import validate_zip_inventory
    from source_manifest_readers import decode_manifest, relevant_manifests
    with open_metadata_archive(path) as archive:
        validate_zip_inventory(archive)
        wrapper, entries = zip_project_entries(archive)
        files = _safe_files([str(name) for name in entries])
        # Determine the allowlist in the component-local namespace.
        scope = PurePosixPath(component) if isinstance(component, str) and component else PurePosixPath('..')
        if (not isinstance(component, str) or not component or len(component) > 240
                or '\\' in component or ':' in component or scope.is_absolute()
                or '..' in scope.parts or scope.as_posix() != component):
            raise ValueError('Geçersiz uygulama bileşeni yolu')
        original_component = component
        if wrapper != PurePosixPath() and component.startswith(wrapper.as_posix() + '/'):
            component = component[len(wrapper.as_posix()) + 1:]
            scope = PurePosixPath(component)
        scoped = {}
        for name in files:
            try:
                local = PurePosixPath(name).relative_to(scope).as_posix()
            except ValueError:
                continue
            scoped[local] = name
        allowed = relevant_manifests(scoped)

        def reader(name):
            if name not in files:
                raise KeyError(name)
            local = PurePosixPath(name).relative_to(scope).as_posix()
            if local not in allowed:
                raise KeyError(name)
            entry = entries[PurePosixPath(name)]
            if entry.file_size > MAX_TEXT or entry.flag_bits & 1:
                raise ValueError('Güvensiz veya büyük metadata')
            return decode_manifest(local, archive.read(entry))

        result = inspect_component_identity(files, reader, component)
        if wrapper != PurePosixPath():
            prefix = wrapper.as_posix() + '/'
            def prefixed(value):
                return prefix + value if isinstance(value, str) and value and value != 'existing-profile-reader' else value
            for evidence in result['evidence']:
                evidence['source'] = prefixed(evidence.get('source'))
            for evidence in result['provenance'].values():
                evidence['source'] = prefixed(evidence.get('source'))
            for group in result['capabilities'].get('groups', {}).values():
                for claim in group:
                    if isinstance(claim, dict) and 'source' in claim:
                        claim['source'] = prefixed(claim['source'])
            result['icon_candidates'] = [prefixed(value) for value in result['icon_candidates']]
            result['icon_candidate'] = prefixed(result['icon_candidate'])
        result['component_root'] = original_component
        result['source_wrapper'] = wrapper.as_posix() if wrapper != PurePosixPath() else ''
        return result
