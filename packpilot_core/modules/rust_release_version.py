"""Retarget only the selected Rust distribution's metadata in an owned build copy.

No commands, dependency resolution, or edits to application/test code.  Lockfile
changes are limited to the selected local package and explicit references to it.
Call before test/build evidence is captured, never on a user source directory.
"""
import copy
import hashlib
import json
import re
import tomllib
from pathlib import Path

from path_safety import reject_reparse_path

SEMVER = re.compile(r'(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?\Z')
LIMIT = 32 * 1024 * 1024


def _text(path):
    reject_reparse_path(path)
    if not path.is_file() or path.stat().st_nlink != 1 or path.stat().st_size > LIMIT:
        raise ValueError('Rust sürüm dosyası güvenli değil: ' + path.name)
    return path.read_bytes().decode('utf-8-sig')


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Sürüm JSON dosyasında yinelenen alan: ' + key)
        result[key] = value
    return result


def _json(path):
    data = json.loads(_text(path), object_pairs_hook=_unique)
    if not isinstance(data, dict):
        raise ValueError('Sürüm JSON dosyası nesne olmalı: ' + path.name)
    return data


def _replace_toml_version(text, section, value):
    """Conservative textual edit, checked against the complete parsed document."""
    before = tomllib.loads(text)
    expected = copy.deepcopy(before)
    table = expected
    for item in section.split('.'):
        table = table[item]
    table['version'] = value
    header = re.compile(r'(?m)^\s*\[' + re.escape(section) + r'\]\s*(?:#.*)?$')
    match = header.search(text)
    if not match:
        raise ValueError('Rust sürüm tablosu açık biçimde belirtilmeli: ' + section)
    tail = text[match.end():]
    next_header = re.search(r'(?m)^\s*\[', tail)
    end = match.end() + (next_header.start() if next_header else len(tail))
    body = text[match.end():end]
    # Dotted inheritance and inline inheritance tables are both accepted.
    pattern = r'(?m)^([ \t]*)version(?:[ \t]*\.[ \t]*workspace)?[ \t]*=[ \t]*(?:"[^"\r\n]*"|\x27[^\x27\r\n]*\x27|\{[^\r\n}]*\}|true)([ \t]*(?:#[^\r\n]*)?)(?=\r?$)'
    changed, count = re.subn(pattern, lambda m: m[1] + 'version = ' + json.dumps(value) + m[2], body)
    if count != 1:
        raise ValueError('Rust sürüm alanı güvenli biçimde değiştirilemedi: ' + section)
    result = text[:match.end()] + changed + text[end:]
    if tomllib.loads(result) != expected:
        raise ValueError('Rust sürüm değişikliği başka TOML alanlarını etkiliyor.')
    return result


def _lock_version(text, name, old, new):
    before = tomllib.loads(text)
    if old == new:
        return text
    packages = before.get('package', [])
    indices = [i for i, p in enumerate(packages) if p.get('name') == name and p.get('version') == old and 'source' not in p]
    if len(indices) != 1:
        raise ValueError('Cargo.lock seçili yerel paketi tekil olarak içermiyor: ' + name)
    if any(p.get('name') == name and p.get('version') == new for p in packages):
        raise ValueError('Cargo.lock hedef paket sürümü çakışıyor: ' + name)
    expected = copy.deepcopy(before)
    expected['package'][indices[0]]['version'] = new
    exact = name + ' ' + old
    for package in expected['package']:
        if 'dependencies' in package:
            package['dependencies'] = [name + ' ' + new if d == exact else d for d in package['dependencies']]
    parts = re.split(r'(?m)(?=^\[\[package\]\][ \t]*(?:#.*)?\r?$)', text)
    found = 0
    for i in range(1, len(parts)):
        block = parts[i]
        pkg = tomllib.loads(block)['package'][0]
        if pkg.get('name') == name and pkg.get('version') == old and 'source' not in pkg:
            block, count = re.subn(r'(?m)^(version[ \t]*=[ \t]*)"' + re.escape(old) + r'"', lambda m: m[1] + json.dumps(new), block)
            found += count
        # Only full strings, not registry-qualified or other dependency versions.
        block = block.replace(json.dumps(exact), json.dumps(name + ' ' + new))
        parts[i] = block
    result = ''.join(parts)
    if found != 1 or tomllib.loads(result) != expected:
        raise ValueError('Cargo.lock sürüm dönüşümü güvenli olarak doğrulanamadı.')
    return result


def selected_context(root, selected_recipe=None):
    from rust_windows_adapter import inspect, read, safe
    from rust_special_adapter import detect, identity
    root = Path(root).absolute()
    mode = detect(root)
    if mode:
        manifest, doc, name, _, cfg = identity(root, mode)
        recipe = manifest.relative_to(root).as_posix() + '#' + mode + ':' + name
        if selected_recipe not in (None, '', recipe):
            raise ValueError('Seçilen Rust hedefi kaynakta yok.')
        return manifest, manifest.with_name('Cargo.lock'), cfg, recipe, name
    rows_mode = mode
    from rust_electron_adapter import try_selected
    if not mode and try_selected(root):
        manifest = root / 'Cargo.toml'
        pkg_name = tomllib.loads(_text(manifest)).get('package', {}).get('name')
        if not isinstance(pkg_name, str):
            raise ValueError('Rust + Electron kök Cargo paketi gerekli.')
        recipe = 'Cargo.toml#electron:' + pkg_name
        return manifest, root / 'Cargo.lock', None, recipe, pkg_name
    rows, lock, cfg = inspect(root)
    if selected_recipe:
        rows = [row for row in rows if row['recipe'] == selected_recipe]
    if len(rows) != 1:
        raise ValueError('Sürüm yönetimi için tek Cargo hedefi seçilmeli.')
    row = rows[0]
    return safe(root, row['manifest']), lock, cfg, row['recipe'], row['package']


_REQ = re.compile(r'([=^~]?)\s*(\d+)\.(\d+)\.(\d+)\Z')
_DEP_TABLES = ('dependencies', 'dev-dependencies', 'build-dependencies')
_SKIP_DIRS = {'target', 'node_modules', '.git', '.hg', '.svn'}


def _req_matches(requirement, target):
    """Exact decision for simple full-version requirements; None when unsupported."""
    found = _REQ.fullmatch(requirement.strip())
    if not found or not re.fullmatch(r'\d+\.\d+\.\d+', target):
        return None
    op, wanted = found[1], tuple(int(found[i]) for i in (2, 3, 4))
    got = tuple(int(x) for x in target.split('.'))
    if op == '=':
        return got == wanted
    if got < wanted:
        return False
    if op == '~':
        return got[:2] == wanted[:2]
    if wanted[0]:
        return got[0] == wanted[0]
    if wanted[1]:
        return got[:2] == wanted[:2]
    return got == wanted


def _internal_dependency_edits(root, manifest, name, old, target):
    """Rewrite only path-dependency version requirements on the selected package that
    would stop matching the new version. Requirements that still match stay untouched."""
    import tomlkit
    edits = {}
    manifests = []
    for current, dirs, files in __import__('os').walk(root):
        dirs[:] = [d for d in dirs if d not in _SKIP_DIRS]
        if 'Cargo.toml' in files:
            manifests.append(Path(current) / 'Cargo.toml')
    for path in manifests:
        if path == manifest:
            continue
        text = _text(path)
        try:
            document = tomlkit.parse(text)
        except Exception as exc:
            raise ValueError('Cargo.toml okunamadı: ' + path.relative_to(root).as_posix()) from exc
        tables = []

        def collect(table):
            for key in _DEP_TABLES:
                if isinstance(table.get(key), dict):
                    tables.append(table[key])
        collect(document)
        if isinstance(document.get('workspace'), dict):
            collect(document['workspace'])
        for platform in (document.get('target') or {}).values():
            if isinstance(platform, dict):
                collect(platform)
        changed = False
        for table in tables:
            for key, spec in table.items():
                if not isinstance(spec, dict) or 'path' not in spec or 'version' not in spec:
                    continue
                if (spec.get('package') or key) != name:
                    continue
                dependency_root = (path.parent / str(spec['path'])).resolve()
                if dependency_root != manifest.parent.resolve():
                    continue
                requirement = str(spec['version'])
                matches = _req_matches(requirement, target)
                if matches is None:
                    raise ValueError('Çalışma alanı bağımlılık sürüm kısıtı güvenle dönüştürülemiyor: '
                                     + path.relative_to(root).as_posix() + ' → ' + name + ' ' + requirement)
                if matches:
                    continue
                prefix = '=' if requirement.strip().startswith('=') else ''
                replacement = prefix + target
                if not _req_matches(replacement, target):
                    raise ValueError('Çalışma alanı sürüm kısıtı dönüştürülemedi: ' + name)
                spec['version'] = replacement
                changed = True
        if changed:
            updated = tomlkit.dumps(document)
            tomllib.loads(updated)
            edits[path] = updated
    return edits


def prepare(root, target, selected_recipe=None):
    """Prepare target metadata, return exact hash ledger of changed files."""
    from generic_windows_setup import valid_version
    from rust_windows_adapter import tauri_frontend_root
    from rust_special_adapter import detect
    root = Path(root).absolute()
    manifest, lock, cfg, recipe, name = selected_context(root, selected_recipe)
    manifest_text = _text(manifest)
    pkg = tomllib.loads(manifest_text)['package']
    old = pkg.get('version')
    inherited = isinstance(old, dict) and old.get('workspace') is True
    if inherited:
        old = tomllib.loads(_text(lock.with_name('Cargo.toml')))['workspace']['package']['version']
    if not isinstance(old, str):
        raise ValueError('Cargo kaynak sürümü belirlenemedi.')
    if not valid_version(target) or not SEMVER.fullmatch(target) or any(part.isdigit() and len(part) > 1 and part.startswith('0') for part in target.split('+')[0].partition('-')[2].split('.')):
        raise ValueError('Cargo/Tauri hedef sürümü üç bileşenli SemVer olmalı (örn. 0.1.2).')
    changes = {}
    def add(path, text):
        reject_reparse_path(path)
        if not path.is_relative_to(root):
            raise ValueError('Rust sürüm dosyası kaynak kökü dışında.')
        if _text(path) != text:
            changes[path] = text
    if old != target:
        add(manifest, _replace_toml_version(manifest_text, 'package', target))
        add(lock, _lock_version(_text(lock), name, old, target))
        for dependent, dependent_text in _internal_dependency_edits(root, manifest, name, old, target).items():
            add(dependent, dependent_text)
    _text(lock)  # Even a no-op retarget requires a normal lockfile.
    mode = detect(root)
    frontend = None
    version_changed = old != target
    if cfg:
        frontend = tauri_frontend_root(root, cfg)
        from rust_windows_adapter import tauri_config_files, _read_tauri_file, tauri_version_reference, _strict_json_object
        for config in tauri_config_files(cfg):
            obj = _read_tauri_file(config)
            before = copy.deepcopy(obj)
            fields = []
            if 'version' in obj:
                fields.append(())
            if isinstance(obj.get('package'), dict) and 'version' in obj['package']:
                fields.append(('package',))
            for section in fields:
                table = obj['package'] if section else obj
                current = table['version']
                if current is None:  # RFC7396 override deletion; do not replace it with a value.
                    continue
                reference = tauri_version_reference(root, config, current)
                if reference is None:
                    table['version'] = target
                else:
                    ref_obj = _json(reference)
                    if ref_obj['version'] != target:
                        ref_obj['version'] = target
                        add(reference, json.dumps(ref_obj, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
                        version_changed = True
            if obj != before:
                version_changed = True
                if config.suffix.lower() == '.toml':
                    try:
                        import tomlkit
                    except ImportError as exc:
                        raise ValueError('Tauri TOML sürüm dönüşümü için tomlkit içeren tam PackPilot kurulumu gerekli.') from exc
                    document = tomlkit.parse(_text(config))
                    for section in fields:
                        old_table = before['package'] if section else before
                        new_table = obj['package'] if section else obj
                        if old_table['version'] != new_table['version']:
                            (document['package'] if section else document)['version'] = target
                    updated = tomlkit.dumps(document)
                    if tomllib.loads(updated) != obj:
                        raise ValueError('Tauri TOML sürüm dönüşümü diğer alanları etkiliyor.')
                else:
                    # Standard JSON is also valid JSON5. Keep the existing filename and all values.
                    updated = json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
                    if _strict_json_object(updated) != obj:
                        raise ValueError('Tauri sürüm dönüşümü doğrulanamadı.')
                add(config, updated)
    elif mode in ('napi', 'neon'):
        frontend = root
    elif not mode:
        from rust_electron_adapter import try_selected
        if try_selected(root):
            frontend = root
    elif mode == 'maturin' and version_changed:
        path = root / 'pyproject.toml'
        text = _text(path)
        pyproject = tomllib.loads(text)
        if 'version' in pyproject.get('project', {}):
            if not re.fullmatch(r'\d+\.\d+\.\d+', target):
                raise ValueError('Maturin sürümü için PEP 440 uyumlu sayısal hedef gerekli.')
            add(path, _replace_toml_version(text, 'project', target))
    if frontend is not None:
        package = frontend / 'package.json'
        if package.exists():
            obj = _json(package)
            before = copy.deepcopy(obj)
            if 'version' in obj:
                obj['version'] = target
            if obj != before:
                add(package, json.dumps(obj, ensure_ascii=False, indent=2) + '\n')
            npm_lock = frontend / 'package-lock.json'
            if npm_lock.exists():
                data = _json(npm_lock)
                previous = copy.deepcopy(data)
                if 'version' in data:
                    data['version'] = target
                if isinstance(data.get('packages'), dict) and isinstance(data['packages'].get(''), dict):
                    entry = data['packages']['']
                    if 'version' in entry:
                        entry['version'] = target
                if data != previous:
                    add(npm_lock, json.dumps(data, ensure_ascii=False, indent=2) + '\n')
    # All transforms planned and semantically checked before any write.
    ledger = {}
    for path, content in changes.items():
        before = path.read_bytes()
        after = content.encode('utf-8')
        path.write_bytes(after)
        ledger[path.relative_to(root).as_posix()] = {
            'before_sha256': hashlib.sha256(before).hexdigest(),
            'after_sha256': hashlib.sha256(after).hexdigest()}
    result = {'source_version': old, 'target_version': target, 'recipe': recipe, 'files': ledger}
    print('RUST_RELEASE_VERSION=' + json.dumps(result, ensure_ascii=False), flush=True)
    return result


def verify_existing_exe_version(executable, target):
    """Plain Cargo may have no PE version resource. Never overwrite a wrong one."""
    import pefile
    from source_postbuild_bridge import verify_setup_version_information
    pe = pefile.PE(str(executable))
    try:
        # A present version resource must be verifiable before common branding.
        resources = getattr(getattr(pe, 'DIRECTORY_ENTRY_RESOURCE', None), 'entries', [])
        present = any(r.id == 16 for r in resources)
    finally:
        pe.close()
    if present:
        verify_setup_version_information(executable, {'version': target}, app_executable=True)
