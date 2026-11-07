"""Inspect reviewed recipes without executing repository scripts."""
from pathlib import Path
from build_recipes import inspect_recipe
from catalog import VERIFIED_BUILD
from release_flow import kind_for
from technology_detection import detect_project
from application_profiles import inspect_profile
from generic_build_plan import plan_candidate


def _inspect_recipe(source, app):
    from build_recipes import RECIPES, inspect_recipe
    if app in RECIPES:
        return inspect_recipe(source, app)
    from project_registry import load
    projects = load(Path(__file__).parent / 'local-state' / 'projects.json')
    custom = next((item for item in projects if item['id'] == app and item['enabled']), None)
    if custom is None:
        raise ValueError('Kayıtlı uygulama profili bulunamadı')
    recipe = custom.get('recipe') or {}
    entry = recipe.get('entry')
    if not entry:
        return [], []
    path = Path(source) / entry
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(Path(source).resolve()):
        return [], [entry]
    return [entry], []


def inspect(source, app):
    source = Path(source)
    existing, missing = _inspect_recipe(source, app)
    build_enabled = app in VERIFIED_BUILD and not missing
    profile = inspect_profile(app, source)
    profile['build_route_authorized'] = build_enabled
    return {'app': app, 'kind': kind_for(app), 'files': existing, 'missing': missing,
            'technology': detect_project(source),
            'detected_candidate_plan': plan_candidate(source, source / '.paketleme-candidate'),
            'profile': profile,
            'build_enabled': build_enabled}
