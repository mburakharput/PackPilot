"""Bounded non-executing manifest decoders for shared local/ZIP/GitHub profiles."""
import json
import tomllib
from pathlib import PurePosixPath

MAX_BYTES = 128 * 1024


def relevant_manifests(paths):
    names = {'packpilot-package.json', 'pilotage-package.json', 'package.json', 'pyproject.toml', 'manifest.json',
             'electron-builder.json', 'pom.xml', 'gradle.properties', 'RELEASE-INFO.json',
             'CMakeLists.txt', 'VERSION', 'VERSION.txt', 'Cargo.toml', 'go.mod', 'pubspec.yaml', 'Directory.Build.props', 'Directory.Build.targets', 'build.gradle', 'build.gradle.kts'}
    names.update(p for p in paths if isinstance(p, str) and
                 p.lower().endswith(('.csproj', '.fsproj', '.vbproj', '.spec', '.iss')))
    return names


def decode_manifest(name, raw):
    if len(raw) > MAX_BYTES:
        raise ValueError('Metadata dosyası boyut sınırını aşıyor')
    text = raw.decode('utf-8-sig')
    if name.endswith('.toml'):
        return tomllib.loads(text)
    if name in ('CMakeLists.txt', 'VERSION', 'VERSION.txt', 'go.mod', 'pubspec.yaml', 'build.gradle', 'build.gradle.kts') or name.lower().endswith(
            ('.xml', '.csproj', '.fsproj', '.vbproj', '.props', '.targets', '.spec', '.iss', '.ps1')):
        return text
    if name.endswith('.properties'):
        return {key.strip(): value.strip() for line in text.splitlines()
                if '=' in line and not line.lstrip().startswith(('#', '!'))
                for key, value in [line.split('=', 1)]}
    return json.loads(text)


def local_profile(root, paths):
    from pathlib import Path
    from source_manifest_profile import declared_profile
    from local_source_prepare import _path_has_link_component
    root = Path(root)
    allowed = relevant_manifests(paths)
    def read(name):
        if name not in allowed or name not in paths:
            raise KeyError(name)
        target = root / name
        if _path_has_link_component(target) or not target.is_file() or target.stat().st_size > MAX_BYTES:
            raise ValueError('Unsafe manifest')
        return decode_manifest(name, target.read_bytes())
    return declared_profile(paths, read)
