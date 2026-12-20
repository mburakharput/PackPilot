"""Report reviewed and blocked recipes honestly; never invent absent build scripts."""
from github_sync import REPOSITORIES
from common_build_adapter import inspect


def inspect_source(source, app, version):
    from test_recipes import describe
    result = inspect(source, app)
    try:
        result['test_recipe'] = describe(source, app, version)
        result['test_available'] = True
    except (ValueError, OSError) as exc:
        result.update(test_available=False, test_problem=str(exc))
    result['ready_for_build'] = result['build_enabled'] and result['test_available']
    from technology_capability import static_capabilities
    result['capability_assessment'] = static_capabilities(
        result.get('technology'), result.get('detected_candidate_plan'), result.get('test_recipe'))
    result['windows_installation_verified'] = False
    return result


def inspect_job(path):
    from common_job_workspace import validate
    path, owner = validate(path)
    return inspect_source(path / 'source', owner['app'], owner['version'])


def audit(checkouts):
    return {app: inspect_source(checkouts[app], app, '0.0.0') if app in checkouts else
            {'app': app, 'build_enabled': False, 'reason': 'Yerel kaynak bulunamadı'}
            for app in REPOSITORIES}
