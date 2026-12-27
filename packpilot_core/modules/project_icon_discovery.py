"""Read bounded declarative icon paths across supported project technologies."""
import json
import re
import xml.etree.ElementTree as ET
from pathlib import PurePosixPath

FORMATS = {'.ico', '.png', '.svg', '.jpg', '.jpeg', '.webp'}



# Search the entire *safe* component tree, rather than a hard-coded handful
# of artwork directories. Declared installer/EXE icons still take precedence.
ICON_STEMS = {'app', 'icon', 'logo', 'app-icon', 'app_icon', 'application-icon',
              'application_icon', 'brand', 'brand-icon', 'brand_logo',
              'program', 'program-icon', 'main-icon', 'main_window',
              'main-window', 'desktop-icon', 'desktop_icon', 'product-icon'}
IGNORED_COMPONENTS = {'node_modules', '.git', '.next', 'dist', 'vendor',
                      'extensions', 'extension', 'browser-extension', 'examples',
                      'example', 'fixtures', 'tests', 'test', '__pycache__',
                      '.venv', 'venv', '.tox', '.pytest_cache'}
ARTWORK_DIRS = {'icons', 'icon', 'branding', 'brand', 'artwork', 'logos', 'logo', 'app-icons', 'app_icons'}
NON_PRODUCT_STEMS = {'favicon', 'favicon-16x16', 'favicon-32x32', 'apple-touch-icon',
                     'tray', 'tray-icon', 'notification', 'uninstall',
                     'remove', 'delete', 'warning', 'error', 'success',
                     'close', 'menu', 'search', 'settings', 'download',
                     'github', 'chrome', 'firefox', 'edge'}


def _safe_inventory_path(value):
    if not isinstance(value, str) or not value or len(value) > 512 or '\\' in value or ':' in value:
        return None
    path = PurePosixPath(value)
    if (path.is_absolute() or any(x in ('..', '.') for x in path.parts)
            or any(x.casefold() in IGNORED_COMPONENTS for x in path.parts)):
        return None
    return path


def _artwork_rank(name):
    path = PurePosixPath(name)
    stem = path.stem.casefold()
    tokens = [part.casefold() for part in path.parts[:-1]]
    # Explicit product-like artwork and Windows ICO are stronger; do not
    # silently choose between two otherwise equivalent independent icons.
    ownership = 0 if any(x in ('desktop', 'windows', 'installer', 'electron', 'app') for x in tokens) else 1
    naming = (0 if stem in ('app', 'app-icon', 'app_icon', 'application-icon', 'application_icon')
              else 1 if stem in ('icon', 'program', 'main-icon', 'desktop-icon', 'product-icon')
              else 2 if stem in ('logo', 'brand', 'brand-icon', 'brand_logo')
              else 3)
    return (ownership, naming, 0 if path.suffix.casefold() == '.ico' else 1,
            len(path.parts))


def icon_candidates(names, *, component=''):
    """Find product artwork anywhere in the safe selected component tree.

    Do not follow symlinks here (this API only sees names); the corresponding
    image reader validates the actual file and its immutable source revision.
    Browser extensions, third-party dependencies, test assets and favicons are
    never borrowed for the root Windows application's EXE.
    """
    scope = _safe_inventory_path(component) if component else PurePosixPath('.')
    if scope is None:
        raise ValueError('Geçersiz uygulama bileşeni yolu.')
    found = set()
    for value in names:
        path = _safe_inventory_path(value)
        if path is None or path.suffix.casefold() not in FORMATS:
            continue
        try:
            path.relative_to(scope)
        except ValueError:
            continue
        stem = path.stem.casefold()
        if stem in NON_PRODUCT_STEMS or stem.startswith('favicon'):
            continue
        # Generic PNG/SVG illustrations are not safe EXE artwork; however,
        # an ICO in an arbitrary source folder is a meaningful Windows hint.
        if (stem not in ICON_STEMS and path.suffix.casefold() != '.ico'
                and not any(part.casefold() in ARTWORK_DIRS for part in path.parts[:-1])):
            continue
        found.add(path.as_posix())
    return sorted(found, key=lambda n: (_artwork_rank(n), n.casefold()))


def select_icon_candidate(names, *, component=''):
    candidates = icon_candidates(names, component=component)
    if not candidates:
        return None
    # Same drawing in several formats: prefer ICO, but only when its path
    # and stem identify the same drawing.
    distinct = {}
    for name in candidates:
        p = PurePosixPath(name)
        distinct.setdefault((p.parent.as_posix().casefold(), p.stem.casefold()), []).append(name)
    ranked = sorted((min(values, key=lambda v: (PurePosixPath(v).suffix.casefold() != '.ico', v))
                     for values in distinct.values()), key=lambda v: (_artwork_rank(v), v.casefold()))
    if len(ranked) > 1 and _artwork_rank(ranked[0]) == _artwork_rank(ranked[1]):
        raise ValueError('birden fazla olası uygulama logosu bulundu; Simge seç alanından seçim gerekli: '
                         + ', '.join(candidates[:8]))
    return ranked[0]


def discover(names, read, desktop=None, *, declared_only=False):
    names = set(names)
    def valid(value, parent=''):
        if not isinstance(value,str) or not value or ':' in value or '$' in value:
            return None
        path=PurePosixPath(parent)/value.replace('\\', '/')
        if path.is_absolute() or path.suffix.lower() not in FORMATS:
            return None
        parts=[]
        for part in path.parts:
            if part == '..':
                if not parts:return None
                parts.pop()
            elif part != '.':parts.append(part)
        normalized=PurePosixPath(*parts).as_posix()
        return normalized if normalized in names else None
    def optional_json(name):
        try:
            value = json.loads(read(name).decode('utf-8-sig'))
        except (OSError, KeyError, ValueError, TypeError, UnicodeError):
            # Corrupt optional metadata must not mask an explicit valid icon
            # declared in another installer or application manifest.
            return {}
        return value if isinstance(value, dict) else {}

    # Prefer a valid declaration; a broken legacy manifest does not mask
    # the next manifest or force arbitrary artwork heuristics.
    for config_name in ('packpilot-package.json', 'pilotage-package.json'):
        if config_name in names:
            candidate = valid(optional_json(config_name).get('icon'))
            if candidate:
                return candidate
    configs=[]
    if desktop:
        configs.append(desktop.get('config_data',{}))
    if 'package.json' in names:
        package=optional_json('package.json')
        if isinstance(package,dict) and isinstance(package.get('build'),dict):configs.append(package['build'])
    for config in configs:
        win=config.get('win',{})
        value=win.get('icon') if isinstance(win,dict) else None
        candidate=valid(value)
        if candidate:return candidate
        dirs=config.get('directories',{})
        folder=dirs.get('buildResources','build') if isinstance(dirs,dict) else 'build'
        candidate=valid(value,folder) if isinstance(folder,str) else None
        if candidate:return candidate
    for filename in ('src-tauri/tauri.conf.json', 'tauri.conf.json', 'manifest.json'):
        if filename not in names:
            continue
        data = optional_json(filename)
        if not isinstance(data, dict):
            continue
        if filename == 'manifest.json':
            icons = data.get('icons', {})
            options = [path for size, path in sorted(
                ((int(size), path) for size, path in icons.items()
                 if isinstance(size, str) and len(size) <= 5 and size.isascii() and size.isdigit()),
                key=lambda item: item[0], reverse=True)] if isinstance(icons, dict) else []
        else:
            legacy = data.get('tauri')
            bundle = data.get('bundle') or (legacy.get('bundle') if isinstance(legacy, dict) else None)
            options = bundle.get('icon', []) if isinstance(bundle, dict) else []
        if isinstance(options, list):
            valid_options = [
                candidate for value in options
                if (candidate := valid(value, PurePosixPath(filename).parent.as_posix()))
            ]
            if valid_options:
                from github_logo_cache import choose_icon
                return choose_icon(valid_options) or valid_options[0]
    # An EXE's explicit PyInstaller icon or an installer's literal icon is
    # stronger evidence than unrelated logos and artwork in the same folder.
    installer_icons = set()
    product_names = set()
    from source_windows_recipe import inno_settings, installer_identity, _literal_defines, _expand_literal
    for name in sorted(path for path in names if path.lower().endswith('.iss'))[:100]:
        try:
            text = read(name).decode('utf-8-sig')
            setup = inno_settings(text)
            identity = installer_identity(text, setup, {})
            if identity.get('name'):
                product_names.add(''.join(char for char in identity['name'].casefold() if char.isalnum()))
            match = re.search(r'(?im)^SetupIconFile\s*=\s*([^;\r\n]+)', setup)
            if match:
                definitions, _ = _literal_defines(text, {})
                value = _expand_literal(match[1].strip(), definitions).strip('"')
                candidate = valid(value, PurePosixPath(name).parent.as_posix())
                if candidate:
                    installer_icons.add(candidate)
        except (OSError, ValueError, KeyError, TypeError, UnicodeError):
            continue
    spec_icons, primary_icons = set(), set()
    import ast
    from source_spec_paths import spec_path
    for name in sorted(path for path in names if path.lower().endswith('.spec'))[:100]:
        try:
            tree = ast.parse(read(name).decode('utf-8-sig'))
            nodes = list(ast.walk(tree))
            if len(nodes) > 30000:
                continue
            for node in nodes:
                if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name) or node.func.id != 'EXE':
                    continue
                keywords = {key.arg: key.value for key in node.keywords}
                if 'icon' not in keywords:
                    continue
                candidate = spec_path(keywords['icon'], tree, name, names)
                if candidate and PurePosixPath(candidate).suffix.lower() in FORMATS:
                    spec_icons.add(candidate)
                    product = keywords.get('name')
                    if isinstance(product, ast.Constant) and isinstance(product.value, str):
                        normalized = ''.join(char for char in product.value.casefold() if char.isalnum())
                        if normalized in product_names:
                            primary_icons.add(candidate)
        except (OSError, ValueError, KeyError, TypeError, UnicodeError, SyntaxError, RecursionError):
            continue
    # A conflicting explicit declaration must never silently fall through to
    # a weaker heuristic or to an unrelated package logo.
    for candidates in (primary_icons, installer_icons, spec_icons):
        if len(candidates) > 1:
            raise ValueError('Birden fazla çelişen açık uygulama simgesi tanımı bulundu; seçim gerekli.')
        if len(candidates) == 1:
            return next(iter(candidates))
    declared=set()
    for name in sorted(names):
        if name.endswith(('.csproj','.fsproj')):
            try:
                tree=ET.fromstring(read(name).decode('utf-8-sig'))
            except (ET.ParseError, OSError, ValueError, UnicodeError, KeyError):continue
            for node in tree.iter():
                if node.tag.rsplit('}',1)[-1]=='ApplicationIcon' and node.text:
                    value=node.text.strip().replace('\\','/')
                    candidate=valid(value,PurePosixPath(name).parent.as_posix())
                    if candidate:declared.add(candidate)
        elif name.lower().endswith('.rc'):
            try:
                text=read(name).decode('utf-8-sig')
            except (OSError, ValueError, KeyError, UnicodeError):
                continue
            for value in re.findall(r'(?im)^\s*\w+\s+ICON\s+(?:DISCARDABLE\s+)?"([^"\r\n]+)"',text):
                candidate=valid(value.replace('\\','/'),PurePosixPath(name).parent.as_posix())
                if candidate:declared.add(candidate)
    if len(declared)==1:return next(iter(declared))
    if len(declared)>1:
        raise ValueError('Birden fazla tanımlı uygulama simgesi var; Simge seç alanından seçim gerekli.')
    if declared_only:
        return None
    # A repository with multiple independently named product roots needs an
    # explicit component choice; icon ranking cannot establish ownership.
    artwork = icon_candidates(names)
    product_roots = {'desktop', 'api', 'backend', 'frontend', 'web', 'server',
                     'client', 'apps', 'packages', 'electron'}
    root_names = {PurePosixPath(name).parts[0].casefold() for name in artwork
                  if len(PurePosixPath(name).parts) > 2
                  and PurePosixPath(name).parts[0].casefold() in product_roots}
    if len(root_names) > 1:
        return None
    candidate = select_icon_candidate(names)
    if candidate:
        return candidate
    return None


def local_icon(source, *, component=""):
    from pathlib import Path
    from local_source_prepare import _path_has_link_component
    from electron_project import inspect_project
    root=Path(source)
    names=set()
    excluded={'.git','node_modules','.next','bin','obj','dist','build-output','__pycache__',
              '.venv','venv','vendor','.tox','.mypy_cache','.pytest_cache','target'}
    import os
    for current,dirs,files in os.walk(root,followlinks=False):
        dirs[:]=[name for name in dirs if name.casefold() not in excluded and not _path_has_link_component(Path(current)/name)]
        for name in files:
            path=Path(current)/name
            if not _path_has_link_component(path):names.add(path.relative_to(root).as_posix())
        if len(names)>20000:raise ValueError('Simge kaynak taraması 20.000 dosyayı aşıyor.')
    def read(name):
        path=root/name
        if path.stat().st_size>512*1024:raise ValueError('Simge tarifi dosyası çok büyük.')
        return path.read_bytes()
    if component:
        result = discover_component(names, read, component)
    else:
        result = discover(names, read, inspect_project(root))
    return root/result if result else None


def discover_component(names, read, component):
    """Identify artwork for one explicit app root, without borrowing sibling icons.

    ``read`` receives repository-relative paths. The nested manifest's local
    paths are evaluated relative to the chosen application root.
    """
    prefix = PurePosixPath(component)
    if (not isinstance(component, str) or not component or prefix.is_absolute()
            or any(part in ('..', '.') or part.lower() in IGNORED_COMPONENTS
                   for part in prefix.parts)):
        raise ValueError('Geçersiz uygulama bileşeni yolu.')
    mapped = {}
    for name in names:
        path = PurePosixPath(name)
        if path.is_absolute() or '..' in path.parts:
            continue
        try:
            relative = path.relative_to(prefix).as_posix()
        except ValueError:
            continue
        if relative != '.' and relative not in mapped:
            mapped[relative] = name
    return ((prefix / found).as_posix() if
            (found := discover(mapped.keys(), lambda name: read(mapped[name])))
            else None)
