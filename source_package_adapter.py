"""Fail-closed preference capability selection from observed source facts.

A UI technology label is not proof that an installer supports Inno options.
This module never grants build/sign/publish authorization.
"""

def supported_customization_adapter(source_profile):
    if not isinstance(source_profile, dict):
        return 'none'
    recipe = str(source_profile.get('recipe') or '').replace('\\', '/').lower()
    discovered = str(source_profile.get('_discovered_build_plan') or '')
    if discovered.startswith('PackPilot Setup · '):
        return 'inno-payload'
    # A source recipe is only an Inno customization candidate if a bounded,
    # read-only inspector has actually found the corresponding Setup recipe.
    # A generic build label, e.g. npm run dist, does not imply Inno support.
    if recipe.endswith('.iss') or discovered.startswith('Windows Setup · '):
        return 'inno'
    if source_profile.get('_composite'):
        return 'none'
    technology = str(source_profile.get('technology') or '').strip().casefold()
    if technology.startswith('python + ') or technology in {
        'python', 'python / windows', '.net', 'c/c++', 'c++', 'electron', 'next.js + electron',
    }:
        return 'inno'
    if technology == 'java' and source_profile.get('windows_package') == 'jpackage':
        return 'inno'
    return 'none'
