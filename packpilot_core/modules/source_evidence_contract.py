"""Shared, display-only twelve-group contract for a selected source component.

No builds, signing, publishing, network, filesystem access or source execution.
It turns a fresh source-intelligence observation into an isolated bounded value
object suitable for Automatic, Expert and Release Center UI consumers.
"""
from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from pathlib import PurePosixPath
import hashlib
import json

GROUPS = ('identity', 'visuals', 'architecture', 'structure', 'dependencies',
          'quality', 'build', 'installer', 'security', 'source', 'release', 'rules')
MAX_PER_GROUP = 120
MAX_VALUE = 512
MAX_COMPONENT = 240


def _clean(value):
    if not isinstance(value, str):
        return ''
    return ''.join(c for c in value if c.isprintable() and c not in '<>')[:MAX_VALUE]


def _claims(items, *, component=None, wrapper=''):
    if not isinstance(items, (list, tuple)):
        return ()
    result = []
    for item in items[:MAX_PER_GROUP]:
        if not isinstance(item, Mapping):
            continue
        if component not in (None, '.'):
            source = item.get('source')
            if not isinstance(source, str) or any(char in source for char in ('\\', ':', '\x00')):
                continue
            source = PurePosixPath(source.split('#', 1)[0])
            scoped = source
            if wrapper and source.is_relative_to(PurePosixPath(wrapper)) and not source.is_relative_to(PurePosixPath(component)):
                scoped = source.relative_to(PurePosixPath(wrapper))
            if source.is_absolute() or '..' in source.parts or not scoped.is_relative_to(PurePosixPath(component)):
                continue
        # Allowlisted fields prevent internal, untrusted or mutable source data
        # from becoming a hidden action/parameter surface for downstream UI.
        safe = {key: _clean(item.get(key)) for key in
                ('field', 'value', 'source', 'rule', 'confidence', 'priority', 'component', 'source_component')
                if isinstance(item.get(key), str)}
        if safe:
            result.append(safe)
    return tuple(result)


def evidence_contract(snapshot, *, context=None, component=None, revision=0, commit=''):
    """Return a fresh component-scoped read-only snapshot, or None.

    Caller must enforce freshness against its own selected source context.
    This value conveys NO permission to perform any external side effect.
    """
    if not isinstance(snapshot, Mapping) or snapshot.get('execution_authorized') is not False:
        return None
    if component is not None and (not isinstance(component, str)
                                  or not component or len(component) > MAX_COMPONENT
                                  or '\\' in component or ':' in component
                                  or component.startswith('/')
                                  or component != '.' and any(part in ('.', '..', '') for part in component.split('/'))):
        return None
    actual_component = snapshot.get('component_root')
    if component is not None and (actual_component or '.') != component:
        return None
    if not isinstance(revision, int) or isinstance(revision, bool) or revision < 0:
        return None
    if not isinstance(commit, str) or commit and (len(commit) != 40 or any(c not in '0123456789abcdefABCDEF' for c in commit)):
        return None
    capabilities = snapshot.get('capabilities')
    source_groups = capabilities.get('groups') if isinstance(capabilities, Mapping) else None
    if not isinstance(source_groups, Mapping):
        return None
    scope = component if component is not None else actual_component
    wrapper = snapshot.get('source_wrapper', '')
    wrapper = wrapper if isinstance(wrapper, str) and not any(token in wrapper for token in ('..', ':', '\\')) and not wrapper.startswith('/') else ''
    groups = {key: _claims(source_groups.get(key), component=scope, wrapper=wrapper) for key in GROUPS}
    # The original catalogue exposes eleven capability groups. The twelfth
    # (rules) is backed by explicit identity/provenance evidence, not invented.
    groups['identity'] = _claims(snapshot.get('evidence'), component=scope, wrapper=wrapper) + groups['identity']
    groups['identity'] = groups['identity'][:MAX_PER_GROUP]
    citations = {(claim.get('source'), claim.get('rule')) for rows in groups.values() for claim in rows
                 if claim.get('source') and claim.get('rule')}
    groups['rules'] = tuple({'field': 'reader_rule', 'value': rule, 'source': source, 'rule': rule}
                            for source, rule in sorted(citations)[:MAX_PER_GROUP])
    identity = snapshot.get('identity')
    safe_identity = {str(k): _clean(v) for k, v in identity.items()
                     if isinstance(k, str) and isinstance(v, str)} if isinstance(identity, Mapping) else {}
    result = {
        'schema': 2,
        'context': deepcopy(context),
        'component': component if component is not None else actual_component,
        'revision': revision,
        'commit': commit.lower(),
        'technology': _clean(snapshot.get('technology')),
        'identity': safe_identity,
        'groups': groups,
        'group_counts': {key: len(groups[key]) for key in GROUPS},
        'conflict_count': min(99, len(snapshot.get('conflicts', ())))
                          if isinstance(snapshot.get('conflicts'), (list, dict)) else 0,
        'execution_authorized': False,
        'publish_authorized': False,
        'status': 'untrusted_static_preview',
    }
    result['source_token'] = hashlib.sha256(json.dumps(result, sort_keys=True, ensure_ascii=True,
                                                     separators=(',', ':')).encode()).hexdigest()
    return result


def evidence_group(contract, name):
    """Return isolated group claims; a consumer cannot mutate shared state."""
    if not isinstance(contract, Mapping) or name not in GROUPS:
        return []
    return deepcopy(list(contract.get('groups', {}).get(name, ())))
