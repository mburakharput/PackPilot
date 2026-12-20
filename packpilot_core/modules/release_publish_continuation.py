"""Display-only availability of a verified draft's explicit publication action.

The publication handler must revalidate the actual package receipt, signature,
repository, tag and explicit approval. This module cannot authorize publication.
"""
from pathlib import PureWindowsPath


def can_offer_verified_publish(context, inspected, artifact):
    """Show the continuation only for this inspected EXE and bound draft proof."""
    if not isinstance(context, dict) or not isinstance(inspected, dict):
        return False
    if not isinstance(artifact, str) or not artifact.lower().endswith('.exe'):
        return False
    if context.get('published') is True:
        return False
    if context.get('artifact') != artifact or inspected.get('name') != PureWindowsPath(artifact).name:
        return False
    digest = inspected.get('sha256')
    if not isinstance(digest, str) or len(digest) != 64 or any(c not in '0123456789abcdefABCDEF' for c in digest):
        return False
    if context.get('artifact_sha256') != digest:
        return False
    approval = context.get('universal_approval')
    return bool(
        isinstance(approval, str) and approval.strip()
        or (context.get('draft_verified') is True and context.get('job'))
    )
