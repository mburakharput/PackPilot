"""Selection profiles must not remove the complete regression/security suite."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from test_suites import QUICK, STANDARD_EXTRA, targets


def test_curated_profiles_are_nested_and_have_no_missing_files():
    quick = targets('quick')
    standard = targets('standard')
    full = targets('full')
    assert len(quick) < len(standard) < len(list((ROOT / 'tests').glob('test_*.py')))
    assert set(quick).issubset(standard)
    assert full == ['.']
    assert len(standard) == len(set(standard))
    assert all((ROOT / path).is_file() for path in standard)


def test_security_checks_are_always_in_quick_profile():
    for required in ('test_signature_verify.py', 'test_github_pr_merge.py',
                     'test_artifact_guard.py', 'test_r288_source_hygiene.py'):
        assert any(path.endswith(required) for path in QUICK)


def test_invalid_suite_fails_closed():
    import pytest
    with pytest.raises(ValueError):
        targets('none')


def test_automatic_actions_remain_disabled():
    workflow = (ROOT / '.github/workflows/manual-tests.yml').read_text(encoding='utf-8')
    assert 'workflow_dispatch:' in workflow
    assert 'push:' not in workflow
    assert 'pull_request:' not in workflow
    assert 'schedule:' not in workflow
