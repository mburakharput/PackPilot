"""Inspect reviewed recipes without executing repository scripts."""
from project_registry import registry_path
from pathlib import Path
from technology_detection import detect_project
from generic_build_plan import plan_candidate


def _inspect_recipe(source, registered):
    """Inspect only an optional recipe belonging to the user's saved project."""
    if isinstance(registered, str):
        from project_registry import load
        saved = load(registry_path())
        registered = next((item for item in saved
                           if item['id'] == registered and item['enabled']), None)
        if registered is None:
            raise ValueError('Uygulama Uygulamalarım üzerinden kaydedilmeli')
    recipe = registered.get('recipe') or {}
    entry = recipe.get('entry')
    if not entry:
        return [], []
    root = Path(source).expanduser().resolve()
    path = root / entry
    if (path.is_symlink() or getattr(path, 'is_junction', lambda: False)()
            or not path.is_file() or not path.resolve().is_relative_to(root)):
        return [], [entry]
    return [entry], []


def inspect(source, app):
    """Read-only inspection, with registered projects independent of legacy names.

    Candidate availability is not build, signing, or publication authorization.
    Historical profiles are exposed only for unregistered legacy jobs.
    """
    from project_registry import load
    source = Path(source)
    projects = load(registry_path())
    registered = next((item for item in projects
                       if item['id'] == app and item['enabled']), None)
    if registered is None:
        raise ValueError('Uygulama Uygulamalarım üzerinden kaydedilmeli')
    existing, missing = _inspect_recipe(source, registered)
    technology = detect_project(source)
    candidate = plan_candidate(source, source / '.paketleme-candidate')
    candidate_ready = bool(candidate.get('steps') and candidate.get('output_kind')
                           and not candidate.get('issues') and not candidate.get('selection_required'))
    # The actual guarded runner supports Python without a pre-existing .spec:
    # it creates the command from one verified entry inside the project.
    if not candidate_ready and technology['primary'] == 'python':
        try:
            from common_local_build import _registered_generic_plan
            candidate_ready = _registered_generic_plan(
                source, app, '0.0.0', source.parent / '.packpilot-candidate-preview') is not None
        except (OSError, ValueError):
            candidate_ready = False
    profile = {
        'app': app,
        'label': registered['name'],
        'engine': technology['primary'],
        'engine_candidates': technology['engine_candidates'],
        'build_entrypoint': (registered.get('recipe') or {}).get('entry'),
        'installer_recipe': (technology['installer_recipes'][0]
                             if technology['installer_recipes'] else None),
        'known_profile': False,
        'build_route_authorized': False,
        'release_enabled': False,
        'problems': ['Genel derleme ve yayın kanıtı bağımsız olarak doğrulanmalı'],
    }
    return {'app': app, 'kind': registered['kind'],
            'files': existing, 'missing': missing,
            'technology': technology, 'detected_candidate_plan': candidate,
            'generic_candidate_available': candidate_ready,
            'profile': profile, 'build_enabled': False}

