"""Preparation consumes source evidence; execution keeps its independent gates."""
from collections.abc import Mapping
from copy import deepcopy
from pathlib import PurePosixPath

TOOLS = {'Python': 'python', 'PyInstaller': 'python', 'Nuitka': 'python',
         'Inno Setup': 'iscc', 'CMake': 'cmake', 'MSBuild': 'dotnet',
         'Maven': 'maven', 'Gradle': 'gradle', 'Cargo': 'cargo', 'Go': 'go',
         'Electron Builder': 'node', 'Electron Forge': 'node', 'jpackage': 'jpackage'}


def preparation_plan(contract):
    if (not isinstance(contract, Mapping) or contract.get('schema') != 2
            or contract.get('execution_authorized') is not False
            or not isinstance(contract.get('source_token'), str)):
        return None
    groups = contract.get('groups', {})
    dependencies, tools, recipes = set(), set(), {}
    for group in ('dependencies', 'build', 'installer', 'architecture'):
        for claim in groups.get(group, ())[:120]:
            value, source = claim.get('value', ''), claim.get('source', '').split('#')[0]
            if group == 'dependencies' and value:
                dependencies.add(value)
            if value in TOOLS:
                tools.add(TOOLS[value])
            path = PurePosixPath(source)
            if (group in ('build', 'installer') and source and not path.is_absolute()
                    and ':' not in source and '\\' not in source and '..' not in path.parts
                    and path.suffix.lower() in ('.ps1', '.spec', '.csproj', '.fsproj', '.vbproj', '.iss', '.nsi', '.wxs')):
                recipes[source] = {'path': source, 'rule': claim.get('rule', ''),
                                   'component': claim.get('component', contract.get('component')),
                                   'execution_authorized': False}
    return {'schema': 1, 'source_token': contract['source_token'],
            'context': deepcopy(contract.get('context')), 'component': contract.get('component'),
            'commit': contract.get('commit', ''), 'revision': contract.get('revision'),
            'identity': deepcopy(contract.get('identity', {})),
            'declared_dependencies': sorted(dependencies), 'tools_to_check': sorted(tools),
            'recipe_suggestions': [recipes[path] for path in sorted(recipes)],
            'conflict_count': contract.get('conflict_count', 0),
            'execution_authorized': False, 'publish_authorized': False,
            'required_checks': ('source-snapshot', 'safe-paths', 'recipe-conflicts', 'tools',
                                'tests', 'package-approval', 'signature', 'publication-approval')}


def apply_missing_identity(profile, contract):
    """Fill missing source suggestions only; user packaging choices stay separate."""
    result = dict(profile)
    plan = preparation_plan(contract)
    if plan is None:
        return result
    for key in ('name', 'version', 'publisher', 'app_id', 'url'):
        if not result.get(key) and isinstance(plan['identity'].get(key), str):
            result[key] = plan['identity'][key]
    return result


def validate_plan_binding(plan, current):
    """A matching preview is still not authorization to execute its suggestions."""
    if not isinstance(plan, Mapping) or not isinstance(current, Mapping):
        return False
    return (plan.get('execution_authorized') is False
            and current.get('execution_authorized') is False
            and bool(plan.get('source_token')) and plan['source_token'] == current.get('source_token')
            and all(plan.get(key) == current.get(key) for key in ('context', 'component', 'revision', 'commit')))
