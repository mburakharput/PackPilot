"""Report missing Windows link privileges as unsupported capability, not success."""
import os
from pathlib import Path
import pytest


@pytest.fixture(autouse=True)
def windows_symlink_capability(request, tmp_path):
    needs_link = ('symlink' in request.node.name or request.node.name in {
        'test_empty_output_and_links_are_rejected', 'test_python_link_is_rejected'})
    if os.name != 'nt' or not needs_link:
        return
    target = tmp_path / '.symlink-capability-target'
    link = tmp_path / '.symlink-capability-link'
    target.write_bytes(b'probe')
    try:
        link.symlink_to(target)
    except OSError as exc:
        if getattr(exc, 'winerror', None) == 1314:
            pytest.skip('Windows symbolic-link privilege is unavailable; run this security test with link support')
        raise
    finally:
        link.unlink(missing_ok=True)
        target.unlink(missing_ok=True)
