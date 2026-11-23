"""R380 source tree framing separates file content from the next file header."""
from verified_source_snapshot import source_content_identity


def test_embedded_fake_header_does_not_collide_with_two_files(tmp_path):
    first = tmp_path / 'first'
    second = tmp_path / 'second'
    first.mkdir()
    second.mkdir()
    # The v1 stream was F\0 + relative + \0 + unframed contents,
    # so the byte sequence below could impersonate another file header.
    (first / 'a').write_bytes(b'alphaF\0./b\0omega')
    (second / 'a').write_bytes(b'alpha')
    (second / 'b').write_bytes(b'omega')
    assert source_content_identity(first) != source_content_identity(second)


def test_file_boundary_changes_digest(tmp_path):
    root = tmp_path / 'source'
    root.mkdir()
    (root / 'one').write_bytes(b'abcdef')
    initial = source_content_identity(root)
    (root / 'one').write_bytes(b'abc')
    (root / 'two').write_bytes(b'def')
    assert source_content_identity(root) != initial
