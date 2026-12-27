"""Adapters and natural build/test contracts for other programming languages.

Implements Roadmap Phase 5: PHP, Ruby, Zig, Elixir, Delphi, Lazarus, Haskell,
Lua, and Nim. Only outputs that are genuine Windows executables are eligible
for common Inno Setup packaging.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from packpilot_core.errors import AdapterError
from packpilot_core.modules.path_safety import has_reparse_or_link, reject_reparse_path


@dataclass(frozen=True)
class LanguageAdapterSpec:
    language: str
    display_name: str
    markers: tuple[str, ...]
    required_tools: tuple[str, ...]
    test_command: tuple[str, ...]
    build_command: tuple[str, ...]
    output_kind: str
    produces_windows_exe: bool


OTHER_LANGUAGE_SPECS: dict[str, LanguageAdapterSpec] = {
    'php': LanguageAdapterSpec(
        language='php',
        display_name='PHP',
        markers=('composer.json',),
        required_tools=('php', 'composer'),
        test_command=('composer', 'test'),
        build_command=('composer', 'install', '--no-dev', '--prefer-dist'),
        output_kind='php-package-archive',
        produces_windows_exe=False,
    ),
    'ruby': LanguageAdapterSpec(
        language='ruby',
        display_name='Ruby',
        markers=('Gemfile',),
        required_tools=('ruby', 'bundle'),
        test_command=('bundle', 'exec', 'rspec'),
        build_command=('bundle', 'install', '--deployment'),
        output_kind='ruby-bundle-archive',
        produces_windows_exe=False,
    ),
    'zig': LanguageAdapterSpec(
        language='zig',
        display_name='Zig',
        markers=('build.zig',),
        required_tools=('zig',),
        test_command=('zig', 'build', 'test'),
        build_command=('zig', 'build', '-Doptimize=ReleaseSafe'),
        output_kind='native-binary',
        produces_windows_exe=True,
    ),
    'elixir': LanguageAdapterSpec(
        language='elixir',
        display_name='Elixir',
        markers=('mix.exs',),
        required_tools=('elixir', 'mix'),
        test_command=('mix', 'test'),
        build_command=('mix', 'release'),
        output_kind='otp-release-archive',
        produces_windows_exe=False,
    ),
    'delphi': LanguageAdapterSpec(
        language='delphi',
        display_name='Delphi',
        markers=('*.dproj',),
        required_tools=('msbuild',),
        test_command=(),
        build_command=('msbuild', '/p:Configuration=Release'),
        output_kind='windows-executable-candidate',
        produces_windows_exe=True,
    ),
    'lazarus': LanguageAdapterSpec(
        language='lazarus',
        display_name='Lazarus / Free Pascal',
        markers=('*.lpi',),
        required_tools=('lazbuild',),
        test_command=(),
        build_command=('lazbuild', '--build-mode=Release'),
        output_kind='windows-executable-candidate',
        produces_windows_exe=True,
    ),
    'haskell': LanguageAdapterSpec(
        language='haskell',
        display_name='Haskell',
        markers=('*.cabal', 'stack.yaml'),
        required_tools=('cabal',),
        test_command=('cabal', 'test'),
        build_command=('cabal', 'build'),
        output_kind='native-binary',
        produces_windows_exe=True,
    ),
    'lua': LanguageAdapterSpec(
        language='lua',
        display_name='Lua',
        markers=('*.rockspec',),
        required_tools=('lua', 'luarocks'),
        test_command=(),
        build_command=('luarocks', 'make'),
        output_kind='lua-rock-archive',
        produces_windows_exe=False,
    ),
    'nim': LanguageAdapterSpec(
        language='nim',
        display_name='Nim',
        markers=('*.nimble',),
        required_tools=('nim', 'nimble'),
        test_command=('nimble', 'test'),
        build_command=('nimble', 'build', '-d:release'),
        output_kind='native-binary',
        produces_windows_exe=True,
    ),
}


def _find_marker(root: Path, patterns: tuple[str, ...]) -> str | None:
    for pattern in patterns:
        if '*' in pattern:
            matches = [
                p for p in sorted(root.glob(pattern))
                if p.is_file() and not has_reparse_or_link(p)
            ]
            if matches:
                return matches[0].name
        else:
            candidate = root / pattern
            if candidate.exists() and candidate.is_file() and not has_reparse_or_link(candidate):
                return pattern
    return None


def plan_other_language(source: str | Path) -> dict[str, Any]:
    """Read-only candidate build plan for Phase 5 languages (fail closed)."""
    root = reject_reparse_path(Path(source).expanduser().absolute())
    if not root.is_dir():
        raise AdapterError('Dil analizi için geçerli bir klasör gerekli.')

    matches: list[tuple[LanguageAdapterSpec, str]] = []
    for spec in OTHER_LANGUAGE_SPECS.values():
        marker = _find_marker(root, spec.markers)
        if marker is not None:
            matches.append((spec, marker))

    if not matches:
        return {
            'language': None,
            'steps': [],
            'output_kind': None,
            'inno_setup_eligible': False,
            'candidate_only': True,
            'release_eligible': False,
            'issues': ['Desteklenen ek dil proje işareti bulunamadı.'],
        }

    if len(matches) > 1:
        return {
            'language': 'multiple',
            'steps': [],
            'output_kind': None,
            'inno_setup_eligible': False,
            'candidate_only': True,
            'release_eligible': False,
            'selection_required': True,
            'candidates': [spec.language for spec, _ in matches],
            'issues': ['Birden fazla dil proje işareti bulundu; tekil seçim gerekli.'],
        }

    spec, marker = matches[0]
    build_cmd = list(spec.build_command)
    if spec.language in {'delphi', 'lazarus'}:
        build_cmd = [build_cmd[0], str(root / marker), *build_cmd[1:]]

    return {
        'language': spec.language,
        'display_name': spec.display_name,
        'evidence': marker,
        'required_tools': list(spec.required_tools),
        'test_steps': [list(spec.test_command)] if spec.test_command else [],
        'steps': [build_cmd],
        'output_kind': spec.output_kind,
        'inno_setup_eligible': spec.produces_windows_exe,
        'candidate_only': True,
        'release_eligible': False,
        'issues': [],
    }
