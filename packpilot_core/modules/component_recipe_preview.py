"""Static source-owned recipe hints in a component-local namespace."""
import json
from pathlib import PurePosixPath


def recipe_hints(paths, read):
    from expert_recipe_preview import windows_version_facts, _test_hint
    from packpilot_core.services.powershell_script_inspector import discover_build_script_paths
    scripts = discover_build_script_paths(paths)
    result = {}
    if len(scripts) == 1:
        script = scripts[0]
        installers = sorted(path for path in paths if path.lower().endswith('.iss')
                            and PurePosixPath(path).parent == PurePosixPath(script).parent)
        try:
            text = read(script)
        except (KeyError, ValueError, OSError, UnicodeError, TypeError):
            text = ''
        try:
            installer = read(installers[0]) if len(installers) == 1 else ''
        except (KeyError, ValueError, OSError, UnicodeError, TypeError):
            installer = ''
        if isinstance(text, str) and isinstance(installer, str):
            facts = windows_version_facts(text, installer)
            result['_version_editable'] = facts['version_editable']
            result['_build_script_path'] = script
            result['_build_script_parameters'] = facts.get('script_parameters', [])
            if facts.get('skip_installer_parameter'):
                result['_build_script_skip_installer'] = facts['skip_installer_parameter']
            if facts['source_version']:
                result['version'] = facts['source_version']
            if len(installers) == 1:
                result['_discovered_build_plan'] = 'Windows Setup · ' + script + ' + ' + installers[0]
            elif not installers and ('RELEASE-INFO.json' not in paths or 'windows-build.json' in paths):
                result['_discovered_build_plan'] = 'PackPilot Setup · ' + script
                result['recipe'] = script
    try:
        package = read('package.json') if 'package.json' in paths else None
    except (KeyError, ValueError, OSError, UnicodeError, TypeError):
        package = None
    if isinstance(package, dict):
        package = json.dumps(package)
    test = _test_hint(paths, package)
    if test:
        result['_discovered_test_plan'] = test
        result['test_recipe'] = test
    return result
