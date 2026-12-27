"""Explicit Cargo sidecar for a root Electron Builder application.

The app declares its own resource mapping and accesses process.resourcesPath.
PackPilot never rewrites application code or installs/downloads native tools.
"""
from pathlib import Path
import shutil

STAGED = 'build/packpilot-rust'
DEST = 'rust-native'


def selected(root):
    from rust_windows_adapter import _rust_settings
    root = Path(root)
    return (root / 'Cargo.toml').is_file() and _rust_settings(root).get('artifact') == 'electron'


def try_selected(root):
    try:
        return selected(root)
    except (OSError, ValueError, TypeError):
        return False


def configure(root, output, plan):
    from rust_windows_adapter import read, _rust_settings, _bins, NAME, safe
    from path_safety import reject_reparse_path
    root = Path(root)
    settings = _rust_settings(root)
    package = read(root / 'package.json', as_json=True)
    cargo = read(root / 'Cargo.toml')
    if plan['engine'] != 'electron-builder' or 'workspace' in cargo:
        raise ValueError('Rust + Electron yalnız tek kök Cargo paketi ve Electron Builder ile destekleniyor.')
    lock = root / 'Cargo.lock'
    reject_reparse_path(lock, allow_missing=True)
    if not lock.is_file():
        raise ValueError('Rust + Electron için Cargo.lock gerekli.')
    from rust_windows_adapter import cargo_source_inputs
    cargo_source_inputs(root, [root / 'Cargo.toml'])
    conf = package.get('build', {})
    if not isinstance(conf, dict) or not isinstance(conf.get('extraResources'), list):
        raise ValueError('Rust + Electron package.json build.extraResources bildirimi gerekli.')
    mapping = [x for x in conf['extraResources'] if isinstance(x, dict) and x.get('from') == STAGED]
    if mapping != [{'from': STAGED, 'to': DEST}]:
        raise ValueError('Rust + Electron kaynak eşlemesi build/packpilot-rust → rust-native olmalı.')
    if any(root.glob('electron-builder.*')):
        raise ValueError('Rust + Electron için tek package.json içi Electron Builder yapılandırması gerekli.')
    if conf.get('directories', {}).get('output', 'dist') != 'dist' or conf.get('directories', {}).get('app', '.') != '.':
        raise ValueError('Rust + Electron standart kök ve dist çıktı düzeni gerekli.')
    pkg = cargo.get('package', {})
    name = pkg.get('name')
    version = pkg.get('version')
    if not isinstance(name, str) or not NAME.fullmatch(name) or not isinstance(version, str) or package.get('version') != version:
        raise ValueError('Rust ve Electron paket ad/sürüm bildirimi uyuşmuyor.')
    kind = settings.get('electron_kind', 'exe')
    target = output / 'cargo-target'
    command = ['cargo', 'build', '--locked', '--release', '--manifest-path', str(root / 'Cargo.toml'), '--package', name]
    if kind == 'exe':
        rows = _bins(root, root / 'Cargo.toml', cargo)
        requested = settings.get('electron_target')
        rows = [row for row in rows if not requested or row['name'] == requested]
        if len(rows) != 1:
            raise ValueError('Rust + Electron için tek veya açık seçilmiş Cargo bin hedefi gerekli.')
        row = rows[0]
        native = row['name'] + '.exe'
        command += ['--bin', row['name']]
        if row['features']:
            command += ['--features', ','.join(row['features'])]
    elif kind == 'node':
        lib = cargo.get('lib', {})
        name = lib.get('name', name.replace('-', '_'))
        deps = cargo.get('dependencies', {})
        dep_names = {str(v.get('package', k) if isinstance(v, dict) else k) for k,v in deps.items()}
        if not isinstance(name, str) or not NAME.fullmatch(name) or 'cdylib' not in lib.get('crate-type', []) or not dep_names.intersection({'napi','neon'}):
            raise ValueError('Electron Node modülü için NAPI/Neon cdylib gerekli.')
        if not safe(root, lib.get('path', 'src/lib.rs')).is_file():
            raise ValueError('Electron Node modülü kaynak dosyası eksik.')
        native = name + '.dll'
        command += ['--lib']
    else:
        raise ValueError('electron_kind yalnız exe veya node olabilir.')
    command += ['--target-dir', str(target)]
    plan['steps'].insert(1, command)
    plan['rust_electron'] = {'native': native, 'kind': kind, 'version': version}
    plan['engine'] = 'Rust + Electron / electron-builder'
    plan['extra_tools'] = ['rustc']
    plan['composite'] = True
    plan['components'] = ['Cargo', 'electron-builder']
    return plan


def stage(root, work, detail):
    from path_safety import reject_reparse_path
    from build_receipt import verify_windows_pe
    from rust_windows_adapter import verify_dll
    target = work / 'cargo-target'
    reject_reparse_path(target)
    name = detail['native']
    matches = [p for p in [target/'release'/name, *(d/'release'/name for d in target.iterdir() if d.is_dir())] if p.is_file()]
    if len(matches) != 1:
        raise ValueError('Rust + Electron tek taze yerel çıktı gerekli.')
    reject_reparse_path(matches[0])
    if detail['kind'] == 'node':
        verify_dll(matches[0])
        name = matches[0].stem + '.node'
    else:
        from rust_windows_adapter import verify_native_binary
        verify_native_binary(matches[0])
    folder = root / STAGED
    reject_reparse_path(folder, allow_missing=True)
    folder.mkdir(parents=True, exist_ok=False)
    shutil.copy2(matches[0], folder / name)
    return folder / name


def verify_packaged(root, native):
    from electron_windows_adapter import unpacked_payloads
    from build_receipt import sha256
    from packaging_contract import pe_architecture
    from path_safety import reject_reparse_path
    payloads = unpacked_payloads(root)
    if len(payloads) != 1:
        raise ValueError('Rust + Electron tek unpacked Windows çıktısı gerekli.')
    folder, exe = payloads[0]
    packed = folder / 'resources' / DEST / native.name
    reject_reparse_path(packed)
    if not packed.is_file() or sha256(packed) != sha256(native):
        raise ValueError('Rust yerel çıktısı Electron paketinde birebir bulunamadı.')
    if pe_architecture(packed) != pe_architecture(exe):
        raise ValueError('Rust ve Electron Windows mimarileri uyuşmuyor.')
    return {'native_sha256': sha256(native), 'native_name': native.name, 'architecture': pe_architecture(exe)}
