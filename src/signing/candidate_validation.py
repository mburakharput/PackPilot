"""Common, read-only candidate verification across build technologies.

This module does NOT execute downloaded code, sign a package, or authorize a release.
A successful result is an integrity observation of an *existing* build output.
"""
from __future__ import annotations
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)

import hashlib
import json
import os
from pathlib import Path

from build_receipt import verify_windows_pe


class CandidateValidationError(ValueError):
    """A candidate failed a prerequisite, output, or integrity requirement."""


from rust_special_adapter import KINDS as RUST_SPECIAL_KINDS

TECHNOLOGY_KINDS = {
    'python': ('python-executable-candidate', 'python-briefcase-candidate', 'python-cxfreeze-candidate'),
    'electron': ('electron-installer-candidate',),
    'electron-app': ('electron-app-image-candidate',),
    'nextjs': ('web-build-candidate',),
    'node': ('web-build-candidate',),
    'dotnet': ('dotnet-publish-directory-candidate',),
    'cpp': ('cpp-build-directory-candidate',),
    'go': ('go-build-directory-candidate',),
    'flutter': ('flutter-windows-directory-candidate',),
    'rust': ('rust-windows-payload-candidate', 'rust-library-archive-candidate', 'rust-wasm-archive-candidate', *sorted(RUST_SPECIAL_KINDS)),
    'java': ('java-package-candidate',),
    'php': ('php-package-archive',),
    'ruby': ('ruby-bundle-archive',),
    'zig': ('native-binary',),
    'elixir': ('otp-release-archive',),
    'delphi': ('windows-executable-candidate',),
    'lazarus': ('windows-executable-candidate',),
    'haskell': ('native-binary',),
    'lua': ('lua-rock-archive',),
    'nim': ('native-binary',),
    'unity': ('game-export',),
    'godot': ('game-export',),
    'unreal': ('game-export',),
    'gamemaker': ('game-export',),
}


def _files_in(root: Path) -> list[Path]:
    """Do not follow junctions/symlinks or include artifacts outside root."""
    root = Path(root)
    if not root.is_dir() or root.is_symlink() or (hasattr(root, 'is_junction') and root.is_junction()):
        raise CandidateValidationError('Geçerli ve bağlantısız çıktı klasörü gerekli.')
    files = []
    for current, dirs, names in os.walk(root, followlinks=False):
        base = Path(current)
        for name in dirs + names:
            path = base / name
            if path.is_symlink() or (hasattr(path, 'is_junction') and path.is_junction()):
                raise CandidateValidationError('Çıktıda bağlantı/junction bulundu: ' + name)
        for name in names:
            item = base / name
            if item.is_file():
                files.append(item)
    return sorted(files, key=lambda path: path.relative_to(root).as_posix().casefold())


def _digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open('rb') as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            value.update(chunk)
    return value.hexdigest()


def _nonempty(path):
    if path.stat().st_size <= 0:
        raise CandidateValidationError('Boş çıktı dosyası: ' + path.name)


def verify_candidate(root, technology: str, *, output_kind: str | None = None):
    """Inspect an output file or directory; returns SHA-256 evidence, never release approval.

    Accepted labels: python, electron, nextjs, node, dotnet. For Next.js,
    .next/BUILD_ID is build evidence, NOT proof of a Windows installer.
    """
    technology = technology.casefold()
    if technology not in TECHNOLOGY_KINDS:
        raise CandidateValidationError('Teknoloji için doğrulama adaptörü yok: ' + technology)
    expected = TECHNOLOGY_KINDS[technology]
    if output_kind is not None and output_kind not in expected:
        raise CandidateValidationError('Paket türü ve teknoloji uyuşmuyor.')
    root = Path(root)
    if root.is_symlink() or (hasattr(root, 'is_junction') and root.is_junction()):
        raise CandidateValidationError('Bağlantılı çıktı reddedildi.')
    if root.is_file():
        if technology not in ('python', 'electron') or root.suffix.casefold() != '.exe':
            raise CandidateValidationError('Tek dosya çıktısı yalnız Windows EXE olabilir.')
        _nonempty(root)
        verify_windows_pe(root)
        files = [root]
        relative = lambda p: p.name
    else:
        files = _files_in(root)
        relative = lambda p: p.relative_to(root).as_posix()
        if not files:
            raise CandidateValidationError('Paket çıktı klasörü boş.')
        if technology == 'rust' and output_kind in RUST_SPECIAL_KINDS:
            from rust_special_adapter import verify
            verify(root, files, output_kind)
        elif technology == 'rust' and output_kind == 'rust-library-archive-candidate':
            from rust_windows_adapter import verify_dll
            libraries = [p for p in files if p.suffix.lower() == '.dll' and p.parent == root]
            if not libraries:
                raise CandidateValidationError('Rust DLL çıktısı bulunamadı.')
            for library in libraries:
                verify_dll(library)
        elif technology == 'rust' and output_kind == 'rust-wasm-archive-candidate':
            modules = [p for p in files if p.suffix.lower() == '.wasm' and p.parent == root]
            if not modules:
                raise CandidateValidationError('Rust WASM çıktısı bulunamadı.')
            for module in modules:
                with module.open('rb') as stream:
                    if stream.read(8) != b'\x00asm\x01\x00\x00\x00':
                        raise CandidateValidationError('Geçersiz WASM modülü.')
        elif technology in ('python', 'electron', 'electron-app', 'dotnet', 'cpp', 'go', 'flutter', 'rust',
                            'zig', 'delphi', 'lazarus', 'haskell', 'nim'):
            exes = [path for path in files if path.suffix.casefold() == '.exe']
            if not exes:
                raise CandidateValidationError('Windows EXE çıktısı bulunamadı.')
            # Electron unpacked support binaries are not acceptable installers.
            if technology == 'electron':
                exes = [path for path in exes if not any(
                    part.casefold().endswith('-unpacked') for part in path.relative_to(root).parts)]
                if len(exes) != 1:
                    raise CandidateValidationError('Tek bir Electron kurulum EXE dosyası doğrulanamadı.')
            for exe in exes:
                if technology == 'rust':
                    from rust_windows_adapter import verify_native_binary
                    verify_native_binary(exe)
                else:
                    verify_windows_pe(exe)
        elif technology == 'java':
            import zipfile
            jars = [path for path in files if path.suffix.casefold() in {'.jar', '.war'}]
            if not jars:
                raise CandidateValidationError('Java JAR/WAR çıktısı bulunamadı.')
            for jar in jars:
                try:
                    with zipfile.ZipFile(jar) as archive:
                        if archive.testzip() is not None or not any(
                                name.endswith('.class') for name in archive.namelist()):
                            raise CandidateValidationError('Java arşivinde geçerli class bulunamadı.')
                except zipfile.BadZipFile as exc:
                    raise CandidateValidationError('Geçersiz Java arşivi.') from exc
        elif technology == 'nextjs':
            names = {relative(path) for path in files}
            if root.name == '.next':
                if 'BUILD_ID' not in names:
                    raise CandidateValidationError('Next.js BUILD_ID yok; tamamlanan build kanıtlanmadı.')
                _nonempty(root / 'BUILD_ID')
            elif not ('index.html' in names or 'server.js' in names):
                raise CandidateValidationError('Next.js çıktı dosyası (BUILD_ID/index.html/server.js) bulunamadı.')
        elif technology == 'node' and not any(
                path.suffix.casefold() in ('.js', '.html', '.mjs', '.cjs') for path in files):
            raise CandidateValidationError('Node/web derleme çıktısı bulunamadı.')

    evidence = []
    for path in files:
        evidence.append({'path': relative(path), 'size': path.stat().st_size, 'sha256': _digest(path)})
    fingerprint = hashlib.sha256(json.dumps(evidence, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()
    return {
        'schema': 1,
        'technology': technology,
        'output_kind': output_kind or expected[0],
        'verified': True,
        'candidate_only': True,
        'release_eligible': False,
        'signed': False,
        'published': False,
        'file_count': len(evidence),
        'files': evidence,
        'inventory_sha256': fingerprint,
    }


def preflight(source, technology):
    """Read-only minimal build preparation check; no dependencies installed."""
    source = Path(source)
    if not source.is_dir() or source.is_symlink():
        raise CandidateValidationError('Proje klasörü bulunamadı veya bağlantılı.')
    technology = technology.casefold()
    if technology not in TECHNOLOGY_KINDS:
        raise CandidateValidationError('Bu proje türünde ortak doğrulama tanımlı değil.')
    required = {
        'python': ('main.py', 'app.py', 'pyproject.toml', 'requirements.txt'),
        'electron': ('package.json',),
        'nextjs': ('package.json',),
        'node': ('package.json',),
        'dotnet': (),
        'cpp': ('CMakeLists.txt', 'meson.build', 'build.ninja'),
        'java': ('pom.xml', 'build.gradle', 'build.gradle.kts'),
        'go': ('go.mod',),
        'flutter': ('pubspec.yaml',),
        'rust': ('Cargo.toml', 'src-tauri/Cargo.toml'),
        'php': ('composer.json',),
        'ruby': ('Gemfile',),
        'zig': ('build.zig',),
        'elixir': ('mix.exs',),
        'delphi': (),
        'lazarus': (),
        'haskell': ('stack.yaml',),
        'lua': (),
        'nim': (),
        'unity': ('ProjectSettings/ProjectVersion.txt',),
        'godot': ('project.godot',),
        'unreal': (),
        'gamemaker': (),
    }[technology]
    if technology == 'rust':
        from rust_windows_adapter import plan
        checked = plan(source, source.parent / '.packpilot-rust-preview')
        return {'technology': technology, 'ready': bool(checked['steps']) and not checked['issues'],
                'evidence': checked['recipe_candidates'], 'release_eligible': False, 'issues': checked['issues']}
    if technology == 'dotnet':
        matches = sorted(p for pat in ('*.csproj', '*.fsproj', '*.vbproj')
                         for p in source.glob(pat) if p.is_file() and not p.is_symlink())
        ok = len(matches) == 1
        markers = [str(p.name) for p in matches]
    elif technology in ('delphi', 'lazarus', 'lua', 'nim', 'unreal', 'gamemaker'):
        glob_map = {'delphi': '*.dproj', 'lazarus': '*.lpi', 'lua': '*.rockspec',
                    'nim': '*.nimble', 'unreal': '*.uproject', 'gamemaker': '*.yyp'}
        matches = [p for p in source.glob(glob_map[technology]) if p.is_file() and not p.is_symlink()]
        ok = bool(matches)
        markers = [str(p.name) for p in matches]
    else:
        markers = [name for name in required if (source / name).is_file() and not (source / name).is_symlink()]
        if technology == 'haskell' and not markers:
            markers = [p.name for p in source.glob('*.cabal') if p.is_file() and not p.is_symlink()]
        if technology == 'cpp' and not markers:
            markers = [p.name for pat in ('*.sln', '*.vcxproj', '*.pro')
                       for p in source.glob(pat) if p.is_file() and not p.is_symlink()]
        ok = bool(markers)
        if technology in ('node', 'electron', 'nextjs'):
            locks = [name for name in ('package-lock.json', 'pnpm-lock.yaml', 'yarn.lock', 'bun.lock', 'bun.lockb')
                     if (source / name).is_file() and not (source / name).is_symlink()]
            ok = bool(markers) and len(locks) == 1
            if ok and technology == 'nextjs':
                try:
                    package = json.loads((source / 'package.json').read_text('utf-8'))
                    dependencies = {**package.get('dependencies', {}), **package.get('devDependencies', {})}
                    ok = 'next' in dependencies
                except (OSError, ValueError, TypeError):
                    ok = False
    return {'technology': technology, 'ready': ok, 'evidence': markers,
            'release_eligible': False,
            'issues': [] if ok else ['Teknoloji için gerekli kaynak/lockfile veya proje yapısı doğrulanamadı.']}


def main(argv=None):
    """Read-only CLI for a completed candidate: no build, install, or publish."""
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('technology', choices=sorted(TECHNOLOGY_KINDS))
    parser.add_argument('output', type=Path)
    parser.add_argument('--output-kind', choices=sorted({item for values in TECHNOLOGY_KINDS.values() for item in values}))
    arguments = parser.parse_args(argv)
    try:
        report = verify_candidate(arguments.output, arguments.technology, output_kind=arguments.output_kind)
    except (CandidateValidationError, OSError, ValueError) as exc:
        print(json.dumps({'verified': False, 'error': str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
