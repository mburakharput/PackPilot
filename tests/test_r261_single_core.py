"""All user-facing transports reuse one canonical rules implementation."""
from pathlib import Path

import source_profile_core as core
import source_profile_pipeline as legacy_profile
import source_product_variants as legacy_variants
import source_card_manifest_schedule as legacy_schedule


def test_one_implementation_identity_and_variants():
    assert legacy_profile.resolve_card_profile is core.resolve_card_profile
    assert legacy_variants.product_variants is core.product_variants
    assert legacy_variants.select_product_icon is core.select_product_icon
    assert legacy_schedule.card_manifest_priority is core.card_manifest_priority
    assert legacy_schedule.identity_backfill_candidates is core.identity_backfill_candidates


def test_transport_uses_canonical_entrypoint():
    root = Path(__file__).resolve().parents[1]
    for name in ('src/github/github_repository_preview.py', 'src/packaging/archive_metadata.py',
                 'src/packaging/source_manifest_readers.py'):
        text = (root / name).read_text(encoding='utf-8')
        assert 'from source_profile_core import resolve_card_profile' in text
    github = (root / 'src/github/github_repository_preview.py').read_text(encoding='utf-8')
    assert 'from source_profile_core import card_manifest_priority' in github
    assert 'from source_profile_core import identity_backfill_candidates' in github


def test_manifest_scheduling_is_source_neutral():
    names = ['desktop/electron-builder.yml', 'package.json',
             'desktop/package.json', 'frontend/package.json']
    assert core.card_manifest_priority(names) == core.card_manifest_priority(reversed(names))
