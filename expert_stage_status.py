"""Translate independently verified Expert Mode evidence to the eight progress dots."""

ROUTES = ('expert-source', 'expert-config', 'expert-customize', 'expert-test',
          'expert-build', 'expert-package', 'expert-sign', 'expert-release')


def progress_status(evidence):
    """A stage is green only if its own verified, context-bound evidence exists."""
    return tuple(bool(evidence.get(route, False)) for route in ROUTES)
