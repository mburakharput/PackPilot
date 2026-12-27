"""The four adapters share a semantic distinction between missing and unread."""
import pytest
from source_read_contract import TrackedManifestReader, DeferredReadError


def test_known_but_unread_is_not_a_missing_or_empty_manifest():
    def deferred(_):
        raise DeferredReadError('not fetched')
    reader = TrackedManifestReader({'project/package.json'}, deferred)
    with pytest.raises(DeferredReadError):
        reader('project/package.json')
    assert reader.summary()['project/package.json']['status'] == 'not_read'


def test_unknown_path_is_distinct_from_remote_failure():
    def failed(_):
        raise OSError('network interrupted')
    reader = TrackedManifestReader({'project/package.json'}, failed)
    with pytest.raises(KeyError):
        reader('missing.json')
    with pytest.raises(OSError):
        reader('project/package.json')
    assert reader.summary()['missing.json']['status'] == 'not_found'
    assert reader.summary()['project/package.json']['status'] == 'read_error'


def test_empty_but_successfully_decoded_manifest_is_available():
    reader = TrackedManifestReader({'package.json'}, lambda _: {})
    assert reader('package.json') == {}
    assert reader.summary()['package.json']['status'] == 'available'
