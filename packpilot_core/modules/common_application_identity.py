"""Bind a durable source app_id to a registered app and its updater contract.

Registry IDs (including legacy gh-* slugs), app_ids, and release-repository IDs
are separate namespaces. Never infer an updater signing trust root from a name.
"""
from dataclasses import dataclass


# Historical, already-shipped source identities.
# This is a compatibility binding, not a rule deriving an app_id from a repo.
LEGACY_UPDATER_BINDINGS = {
    ('gh-mburakharput-packpilot', 'gh-mburakharput-packpilot'): 'packpilot',
    ('gh-mburakharput-mediasist', '56a9ea1b-5e25-4c9b-acf3-b576dda217d8'): 'mediasist',
}


@dataclass(frozen=True)
class ApplicationIdentity:
    registry_id: str
    app_id: str
    source_repository: str
    updater_contract: str | None


def declared_app_id(project):
    """Read a recorded source identity; never guess from display/repo names."""
    recorded = project.get('app_id')
    facts = project.get('source_facts')
    inferred = facts.get('app_id') if isinstance(facts, dict) else None
    preview = project.get('source_preview')
    preview_id = preview.get('app_id') if isinstance(preview, dict) else None
    values = [value for value in (recorded, inferred, preview_id)
              if isinstance(value, str) and value.strip()]
    if len(set(values)) > 1:
        raise ValueError('Kayıtlı app_id ile kaynak kimliği uyuşmuyor')
    value = values[0] if values else None
    return value if isinstance(value, str) and value.strip() else None


def contract_for(registry_id, app_id=None, *, records=None):
    """Resolve a known updater *asset* contract, not signing authorization.

    Any nonmatching persisted source app_id vetoes fallback to registry_id.
    Unrecognized applications must provide independently verified universal
    signing profiles; no new updater contract is invented here.
    """
    from common_updater_compatibility import ASSET_PREFIX
    if records is None:
        from project_registry import load, registry_path
        records = load(registry_path())
    project = next((p for p in records if p['id'] == registry_id and p['enabled']), None)
    if project is None:
        return None
    pinned = declared_app_id(project)
    if pinned and app_id and pinned != app_id:
        raise ValueError('Setup app_id kayıtlı uygulama kimliğiyle uyuşmuyor')
    effective = pinned or app_id
    if effective in ASSET_PREFIX:
        return effective
    if (registry_id, effective) in LEGACY_UPDATER_BINDINGS:
        if registry_id == 'gh-mburakharput-mediasist' and (
                pinned != effective or project.get('repository', '').casefold() != 'mburakharput/mediasist'):
            return None
        return LEGACY_UPDATER_BINDINGS[(registry_id, effective)]
    # Legacy registered profiles have no source app_id; retain the existing
    # asset naming convention only for those profiles, not unknown app_ids.
    if effective is None and registry_id in ASSET_PREFIX:
        return registry_id
    return approved_binding_contract(project, effective)


def approved_binding_contract(project, effective_app_id):
    """Return a KNOWN asset contract only for an explicit, recorded operator approval.

    The approval is pinned to this exact registered application, source
    repository and app_id. Any change to either invalidates it (fail closed).
    It selects release asset/tag naming only; it never grants signing trust:
    the release flow still verifies the manifest against the independently
    chosen trusted public key.
    """
    from common_updater_compatibility import ASSET_PREFIX
    binding = project.get('updater_binding')
    if not isinstance(binding, dict) or binding.get('approved') is not True:
        return None
    contract = binding.get('contract')
    if contract not in ASSET_PREFIX or not effective_app_id:
        return None
    if binding.get('app_id') != effective_app_id:
        return None
    recorded_repo = str(binding.get('repository') or '').casefold()
    if not recorded_repo or recorded_repo != str(project.get('repository') or '').casefold():
        return None
    return contract


def find_identity(project_url, app_id=None, *, records=None):
    """Resolve by verified registry fields, rejecting ambiguous/conflicting IDs."""
    from generic_exe import repository
    if records is None:
        from project_registry import load, registry_path
        records = load(registry_path())
    try:
        repo = repository(str(project_url or '').strip().rstrip('/')).casefold()
    except ValueError:
        repo = ''
    by_source = [p for p in records if p['enabled'] and p['source_type'] == 'github'
                 and p['repository'].casefold() == repo] if repo else []
    by_identity = []
    if isinstance(app_id, str) and app_id:
        by_identity = [p for p in records if p['enabled'] and declared_app_id(p) == app_id]
    if len(by_source) > 1 or len(by_identity) > 1:
        raise ValueError('Birden fazla uygulama aynı kimliği kullanıyor')
    if by_source and by_identity and by_source[0]['id'] != by_identity[0]['id']:
        raise ValueError('Kaynak deposu ile app_id farklı uygulamalara ait')
    found = (by_source or by_identity)
    if not found:
        return None
    project = found[0]
    recorded = declared_app_id(project)
    if recorded and app_id and recorded != app_id:
        raise ValueError('Paketin app_id değeri kayıtlı uygulamayla uyuşmuyor')
    # The receipt identity is accepted only as an association with this
    # registered source. It does not provision an updater signing key.
    effective = recorded or app_id or project['id']
    contract = contract_for(project['id'], app_id, records=records)
    return ApplicationIdentity(project['id'], effective, project['repository'], contract)
