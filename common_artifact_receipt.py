"""Application/repository-bound build evidence shared by both project types."""
from build_receipt import receipt, verify_receipt
from github_sync import REPOSITORIES
from release_flow import kind_for
from catalog import SELF_APP


def create(path, app, version, *, before_sha256=None, commit=None, kind=None):
    data = receipt(path, app, version, kind=kind or kind_for(app), before_sha256=before_sha256)
    result = {**data, 'schema': 1, 'source_repository': None if app == SELF_APP else REPOSITORIES[app]}
    if commit is not None:
        import re
        if not isinstance(commit, str) or not re.fullmatch(r'[0-9a-f]{40}', commit):
            raise ValueError('Kaynak commit kimliği geçersiz')
        result['source_commit'] = commit
    return result


def verify(path, data):
    if 'source_kind' in data or 'source_sha256' in data:
        from source_provenance import describe
        describe(data)
    app = data.get('app')
    expected_repository = None if app == SELF_APP else REPOSITORIES.get(app)
    if data.get('schema') != 1 or data.get('source_repository') != expected_repository:
        raise ValueError('Paket kaynak deposu uyuşmuyor')
    verify_receipt(path, data)
    return data
