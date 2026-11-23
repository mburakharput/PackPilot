"""Publishing cannot silently strand installed updater clients."""
import pytest
from release_policy_compatibility import assess, require_compatible


def test_unchanged_legacy_repository_continues_without_migration():
    policy = {'repository': 'owner/Software-Releases'}
    result = require_compatible(policy, 'owner/software-releases')
    assert result['compatible'] and not result['migration_required']


def test_renamed_repo_with_matching_authenticated_ids_is_accepted():
    policy = {'repository': 'old/Software-Releases', 'repository_id': 1001}
    assert require_compatible(policy, 'new/Releases', target_repository_id=1001)['compatible']


def test_new_repo_id_rejected_even_if_name_is_same():
    policy = {'repository': 'owner/Releases', 'repository_id': 1001}
    with pytest.raises(ValueError, match='ID'):
        require_compatible(policy, 'owner/Releases', target_repository_id=1002)


def test_legacy_clients_are_not_migrated_by_editing_local_selection():
    policy = {'repository': 'owner/Software-Releases'}
    with pytest.raises(ValueError, match='Eski güncelleyici'):
        require_compatible(policy, 'owner/NewRelease', target_repository_id=555)


def test_no_unsafe_id_guess_when_one_side_is_missing():
    policy = {'repository': 'owner/OldName', 'repository_id': 123}
    with pytest.raises(ValueError):
        require_compatible(policy, 'owner/NewName')


def test_wrong_id_type_rejected():
    with pytest.raises(ValueError, match='kimliği'):
        assess({'repository': 'owner/Old'}, 'owner/New', target_repository_id=True)


def test_old_pinned_id_requires_new_id_even_with_same_display_name():
    policy = {'repository': 'owner/Current', 'repository_id': 123}
    with pytest.raises(ValueError):
        require_compatible(policy, 'owner/Current')
