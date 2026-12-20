"""Source ownership for bounded Python and JavaScript observations."""
from pathlib import PurePosixPath
import re
from functools import lru_cache

PYTHON_MANIFESTS = {'pyproject.toml', 'setup.cfg', 'requirements.txt', 'Pipfile'}
JAVASCRIPT_MANIFESTS = {'package.json'}


def safe_python_requirement(value):
    return (isinstance(value, str) and value[:1].isalpha()
            and re.fullmatch(r"""[A-Za-z0-9_.,+!<>=~;\[\]() '"-]{1,200}""", value) is not None)


def component_root(source, paths):
    return component_owner(paths)(source)


def component_owner(paths):
    """One local index per inspection; never cache another source's ownership."""
    manifests = {PurePosixPath(name).parent for name in paths
                 if PurePosixPath(name).name in PYTHON_MANIFESTS | JAVASCRIPT_MANIFESTS}
    @lru_cache(maxsize=2048)
    def owner(source):
        path = PurePosixPath(str(source).split('#', 1)[0])
        for parent in path.parents:
            if parent in manifests:
                return parent
        return PurePosixPath('.')
    return owner


def same_component(item, signal_sources, paths, *, owner=None):
    owner = owner or component_owner(paths)
    root = owner(item.get('source', ''))
    return root in {owner(source) for source in signal_sources if source}
