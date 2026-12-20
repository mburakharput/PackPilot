"""Shared test outcome classification for the existing UI workflows.

These are navigation observations, not cryptographic build/publication proof.
"""
from enum import Enum

ROUTES = (
    'expert-source', 'expert-config', 'expert-customize', 'expert-test',
    'expert-build', 'expert-package', 'expert-sign', 'expert-release',
)
TITLES = ('Kaynak', 'Proje', 'Paket ayarı', 'Test', 'Derleme', 'Paketleme', 'İmza', 'Yayın')


class TestState(str, Enum):
    MISSING = 'missing'
    PASSED = 'passed'
    FAILED = 'failed'
    CANCELLED = 'cancelled'
    DEFERRED = 'deferred'


def classify_test(value, *, legacy=False):
    # bool is an int subclass: False == 0 must never count as exit code zero.
    if value is None:
        return TestState.MISSING
    if type(value) is int:
        return {0: TestState.PASSED, 130: TestState.CANCELLED}.get(value, TestState.FAILED)
    if type(value) is str and value == 'compiled-test-required':
        return TestState.DEFERRED
    if legacy and (value is True or getattr(value, 'passed', None) is True):
        return TestState.PASSED
    return TestState.FAILED


def bound_test_state(receipt, context, commit, *, legacy=False):
    if (not isinstance(receipt, tuple) or len(receipt) != 3
            or receipt[:2] != (context, commit)):
        return TestState.MISSING
    return classify_test(receipt[2], legacy=legacy)


def normalize_exit_code(value):
    """Process results must be actual ints; False and 0.0 are not success."""
    return value if type(value) is int else 1


def process_succeeded(value):
    return type(value) is int and value == 0


def stage_progress(evidence):
    """Navigation observations must be explicit booleans, not truthy data."""
    return tuple(evidence.get(route) is True for route in ROUTES)


def navigation_allowed(evidence, current, destination, *, busy=False):
    if current not in ROUTES or destination not in ROUTES:
        return True
    start, end = ROUTES.index(current), ROUTES.index(destination)
    if end <= start:
        return True
    return not busy and all(evidence.get(route) is True for route in ROUTES[start:end])


def matching_release_receipt(messages, *, app, version, draft, target=None,
                             require_target=False):
    """Match the LAST worker receipt only. Never search past a bad receipt.

    This is a presentation/handoff observation, not publication authority.
    Live callers must supply the already approved repository and tag.
    """
    import json
    if type(draft) is not bool or not all(isinstance(v, str) and v.strip() for v in (app, version)):
        return None
    if target is None:
        if require_target:
            return None
    elif (not isinstance(target, (tuple, list)) or len(target) != 2
          or not all(isinstance(v, str) and v.strip() for v in target)):
        return None
    prefix = 'UNIVERSAL_RELEASE_VERIFIED='
    for line in reversed(messages):
        if not isinstance(line, str) or not line.startswith(prefix):
            continue
        try:
            receipt = json.loads(line[len(prefix):])
        except (TypeError, ValueError):
            return None
        if (isinstance(receipt, dict) and receipt.get('verified') is True
                and receipt.get('draft') is draft
                and (receipt.get('app'), receipt.get('version')) == (app, version)
                and (target is None or
                     (receipt.get('repository'), receipt.get('tag')) == tuple(target))):
            return receipt
        return None
    return None


def release_draft_approval(receipt):
    """Extract a nonempty approval prompt only from the already matched draft."""
    if not isinstance(receipt, dict) or receipt.get('verified') is not True or receipt.get('draft') is not True:
        return None
    text = receipt.get('approval_text')
    return text if isinstance(text, str) and text.strip() else None
