"""GitHub Release Center service: SemVer suggestion, changelog, checklist, channels.

Preserves dynamic repository-ID resolution, Ed25519 schema-1 manifest
compatibility, ASCII hex signatures, and explicit user publication approval.
Never publishes without explicit operator confirmation.
"""
from __future__ import annotations

import re
from pathlib import PureWindowsPath
from typing import Any

from packpilot_core.errors import ReleaseError

VALID_CHANNELS = frozenset({'stable', 'beta', 'preview'})
VALID_ARCHS = frozenset({'x86', 'x64', 'arm64'})


def suggest_semver(current_version: str, commit_messages: list[str]) -> dict[str, Any]:
    """Suggest Major/Minor/Patch bump from verified commit messages."""
    match = re.fullmatch(r'(\d+)\.(\d+)\.(\d+)(?:\.\d+)?', str(current_version).strip())
    if not match:
        raise ReleaseError('Geçerli SemVer sürümü gerekli (ör. 1.3.24).')
    major, minor, patch = (int(match.group(1)), int(match.group(2)), int(match.group(3)))
    bump = 'patch'
    reasons: list[str] = []
    for msg in commit_messages:
        text = str(msg or '')
        if 'BREAKING CHANGE' in text or re.match(r'^[a-z]+(?:\([^)]+\))?!:', text):
            bump = 'major'
            reasons.append('Kırıcı değişiklik (breaking change) tespit edildi.')
            break
        if re.match(r'^feat(?:\([^)]+\))?:', text, re.I):
            bump = 'minor'
            reasons.append('Yeni özellik (feat) commitleri tespit edildi.')
    if bump == 'major':
        suggested = f'{major + 1}.0.0'
    elif bump == 'minor':
        suggested = f'{major}.{minor + 1}.0'
    else:
        suggested = f'{major}.{minor}.{patch + 1}'
        if not reasons:
            reasons.append('Hata düzeltme veya bakım değişiklikleri için yama sürümü önerildi.')
    return {
        'current': current_version,
        'bump': bump,
        'suggested': suggested,
        'alternatives': {
            'patch': f'{major}.{minor}.{patch + 1}',
            'minor': f'{major}.{minor + 1}.0',
            'major': f'{major + 1}.0.0',
        },
        'reasons': reasons,
    }


def generate_changelog_markdown(
    version: str,
    commits: list[dict[str, str]],
    *,
    channel: str = 'stable',
) -> str:
    """Build editable Turkish release notes from verified commits/PRs."""
    if channel not in VALID_CHANNELS:
        raise ReleaseError('Geçersiz yayın kanalı: ' + str(channel))
    channel_label = {'stable': 'Kararlı', 'beta': 'Beta', 'preview': 'Önizleme'}[channel]
    lines = [f'## Sürüm {version} ({channel_label})', '']
    if not commits:
        lines.append('- Bakım ve kararlılık iyileştirmeleri.')
        return '\n'.join(lines) + '\n'
    for item in commits:
        sha = str(item.get('sha', ''))[:7]
        subject = str(item.get('subject', '')).strip()
        if subject:
            prefix = f'`{sha}` ' if sha else ''
            lines.append(f'- {prefix}{subject}')
    return '\n'.join(lines) + '\n'


def evaluate_prerelease_checklist(
    *,
    source_verified: bool,
    secrets_clean: bool,
    tests_passed: bool,
    sha256_verified: bool,
    ed25519_verified: bool,
    key_continuity_verified: bool,
    schema1_compatible: bool,
    user_confirmed_publish: bool = False,
) -> dict[str, Any]:
    """Fail-closed pre-release checklist; final publish ALWAYS requires explicit user confirmation."""
    checks = {
        'source_verified': (source_verified is True),
        'secrets_clean': (secrets_clean is True),
        'tests_passed': (tests_passed is True),
        'sha256_verified': (sha256_verified is True),
        'ed25519_verified': (ed25519_verified is True),
        'key_continuity_verified': (key_continuity_verified is True),
        'schema1_compatible': (schema1_compatible is True),
    }
    blocking = [name for name, ok in checks.items() if not ok]
    ready_for_draft = not blocking
    ready_for_publish = ready_for_draft and (user_confirmed_publish is True)
    return {
        'checks': checks,
        'blocking': blocking,
        'ready_for_draft': ready_for_draft,
        'ready_for_publish': ready_for_publish,
        'publish_requires_explicit_approval': True,
    }


def build_channel_and_arch_metadata(
    *,
    schema1_manifest: dict[str, Any],
    channel: str = 'stable',
    architectures: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Attach optional multi-arch/channel metadata without breaking schema-1 updaters."""
    if channel not in VALID_CHANNELS:
        raise ReleaseError('Geçersiz güncelleme kanalı: ' + str(channel))
    if type(schema1_manifest.get('schema')) is not int or schema1_manifest['schema'] != 1:
        raise ReleaseError('Geriye uyumluluk için temel manifest şema 1 olmalı.')
    arch_map = {}
    for arch, info in (architectures or {}).items():
        if arch not in VALID_ARCHS:
            raise ReleaseError('Desteklenmeyen yayın mimarisi: ' + str(arch))
        if not isinstance(info, dict):
            raise ReleaseError('Mimari dosya kaydı geçersiz.')
        name, digest, size = info.get('name'), info.get('sha256'), info.get('size')
        if (not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._ -]*\.exe', name, re.IGNORECASE)
                or '..' in name or PureWindowsPath(name).is_reserved()
                or not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest)
                or type(size) is not int or size <= 0):
            raise ReleaseError('Güvenli EXE adı, SHA-256 ve pozitif boyut gerekli.')
        if any(x['name'].casefold() == name.casefold() for x in arch_map.values()):
            raise ReleaseError('Mimariler aynı dosya adını paylaşamaz.')
        arch_map[arch] = {'name': name, 'sha256': digest, 'size': size}
    return {
        'schema1_preserved': True,
        'channel': channel,
        'architectures': arch_map,
    }


def resolve_repository_by_id(
    registered_repo_id: int | str,
    remote_repositories: list[dict[str, Any]],
) -> dict[str, Any]:
    """Resolve current owner/name by immutable GitHub repository ID even after rename."""
    target_id = str(registered_repo_id).strip()
    if not re.fullmatch(r'[1-9][0-9]*', target_id) or not isinstance(remote_repositories, list):
        raise ReleaseError('Depo kimliği veya uzak liste geçersiz.')
    matches = [row for row in remote_repositories
               if isinstance(row, dict) and str(row.get('id')) == target_id]
    if len(matches) != 1:
        raise ReleaseError('Depo kimliği tekil olarak doğrulanamadı.')
    name = matches[0].get('full_name')
    if (not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9-]+/[A-Za-z0-9_.-]+', name)
            or name.split('/')[1] in {'.', '..'}):
        raise ReleaseError('Uzak depo adı geçersiz.')
    return {'id': target_id, 'full_name': name, 'resolved_by': 'repository_id'}
