"""Bounded, offline verification for an explicitly selected Python environment."""

PROBE = r'''
import json
import sys
from pathlib import Path
from importlib.metadata import version, PackageNotFoundError
from packaging.requirements import Requirement, InvalidRequirement

observed = {}
for number, raw in enumerate(Path(sys.argv[1]).read_text(encoding='utf-8-sig').splitlines(), 1):
    line = raw.split(' #', 1)[0].strip()
    if not line or line.startswith('#'):
        continue
    try:
        requirement = Requirement(line)
    except InvalidRequirement:
        raise SystemExit(f'Installed dependency mode rejects requirement line {number}')
    if requirement.url or requirement.extras:
        raise SystemExit(f'Installed dependency mode requires plain distribution bounds: {requirement.name}')
    if requirement.marker and not requirement.marker.evaluate():
        continue
    try:
        installed = version(requirement.name)
    except PackageNotFoundError:
        raise SystemExit(f'Missing installed dependency: {requirement.name}')
    if not requirement.specifier.contains(installed, prereleases=True):
        raise SystemExit(f'Incompatible installed dependency: {requirement.name} {installed}; expected {requirement.specifier}')
    observed[requirement.name] = installed
print('INSTALLED_DEPENDENCIES_VERIFIED=' + json.dumps(observed, sort_keys=True), flush=True)
'''
