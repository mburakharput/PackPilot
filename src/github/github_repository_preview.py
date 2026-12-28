"""Read-only, bounded project identity preview from a linked GitHub repository.

No clone, no source execution, no stored credentials, no publishing.
"""
import base64
import json
import re
import shutil
import subprocess
import time
from contextvars import ContextVar
from functools import lru_cache
from source_profile_core import resolve_card_profile
import tomllib
from pathlib import PurePosixPath

from release_center_profiles import validate_repository

MAX_FILE_BYTES = 128 * 1024
MAX_TREE_ENTRIES = 20000
# The card has no fixed manifest-count ceiling. Remote calls are limited by the
# whole-operation deadline and a cumulative decoded metadata byte budget instead.
CARD_METADATA_BYTE_BUDGET = 2 * 1024 * 1024
CARD_INITIAL_BATCH = 8  # Scheduling batch size, NOT a maximum read count.
CARD_REFINE_BATCH = 4   # Resolve again after each small group of new evidence.
# Bound the whole preview, not only each individual GitHub request.
PREVIEW_TOTAL_TIMEOUT = 18
_preview_deadline = ContextVar('github_preview_deadline', default=None)


def _bounded_timeout(timeout):
    deadline = _preview_deadline.get()
    if deadline is None:
        return timeout
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise ValueError('GitHub proje incelemesi zaman aşımına uğradı. Bağlantıyı kontrol edip yeniden deneyin.')
    return max(0.01, min(timeout, remaining))


def _api(endpoint, *, timeout=10):
    """Read GitHub metadata, using authenticated gh where available.

    Public repositories also work without the gh CLI. HTTP fallback is
    restricted to api.github.com, bounded in size/time, and sends no secrets.
    """
    timeout = _bounded_timeout(timeout)
    if shutil.which('gh'):
        try:
            proc = subprocess.run(['gh', 'api', endpoint], capture_output=True,
                                  text=True, encoding='utf-8', errors='strict',
                                  check=True, timeout=timeout,
                                  creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            if not isinstance(proc.stdout, str) or not proc.stdout.strip():
                raise ValueError('GitHub kaynak API yanıtı boş; depo erişimi ve gh oturumunu kontrol edin')
            return json.loads(proc.stdout)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError,
                ValueError, UnicodeError, json.JSONDecodeError):
            # Public API fallback is safe. Private repositories still require
            # valid gh authentication, and will fail closed here.
            pass
    timeout = _bounded_timeout(timeout)  # Do not reset the overall budget for fallback.
    from urllib.request import Request, urlopen
    from urllib.error import HTTPError, URLError
    from urllib.parse import quote
    # endpoint is constructed from a validated owner/repo and fixed API paths.
    if not isinstance(endpoint, str) or not endpoint.startswith('repos/') or any(
            ch in endpoint for ch in ('\\', '#', '\r', '\n')):
        raise ValueError('GitHub API yolu geçersiz')
    # The URL host is fixed, never determined by repository content.
    url = 'https://api.github.com/' + quote(endpoint, safe='/?=&%.-_')
    try:
        request = Request(url, headers={
            'Accept': 'application/vnd.github+json',
            'User-Agent': 'PackagePilotage-ReadOnlyPreview',
        })
        with urlopen(request, timeout=timeout) as response:
            if response.geturl().split('/')[2].lower() != 'api.github.com':
                raise ValueError('GitHub API yönlendirmesi güvenli değil')
            raw = response.read(4 * 1024 * 1024 + 1)
            if len(raw) > 4 * 1024 * 1024:
                raise ValueError('GitHub metadata boyut sınırını aşıyor')
            return json.loads(raw.decode('utf-8'))
    except (HTTPError, URLError, TimeoutError, OSError, UnicodeError,
            json.JSONDecodeError) as exc:
        raise ValueError('GitHub bilgileri okunamadı; depo erişimini ve bağlantıyı kontrol edin') from exc


def _safe_name(value):
    return isinstance(value, str) and bool(value) and len(value) <= 256 and not any(
        x in value for x in ('\\', '\x00', '..', '?', '#', '&', '%', ':')) and not PurePosixPath(value).is_absolute()


# These are *directory hints*, not technology-specific identity rules. Every
# discovered file is ultimately passed to the exact local/ZIP readers.
_DISCOVERY_DIRS = frozenset({
    'app', 'apps', 'desktop', 'client', 'server', 'frontend', 'backend',
    'packages', 'projects', 'modules', 'services', 'src-tauri',
    'android', 'ios', 'windows', 'macos', 'linux', 'web', 'extension',
    'extensions', 'browser', 'installer', 'install', 'packaging',
    'assets', 'public', 'resources', 'config', 'configs', 'projectsettings',
    '.github', 'src', 'lib',
})
_DISCOVERY_SKIP = frozenset({
    '.git', 'node_modules', 'vendor', 'dist', 'build', 'target',
    '.next', '.nuxt', '.venv', 'venv', '__pycache__', 'coverage',
    '.gradle', '.idea', '.vs', '.dart_tool', 'bin', 'obj',
})
MAX_PROBE_DIRS = 12


def _repository_paths(repository, commit, *, component=None, root_tree=None, root_files=None):
    """Bounded, technology-agnostic Git tree discovery for the card.

    Never walk a list of subtrees serially. Probe up to two promising source
    directories; request one complete tree only when the scoped inventory
    provides no trustworthy identity. Partial inventories are identified.
    """
    from source_components import validate_component, discover_components
    base = f'repos/{repository}/git/trees/'
    if component is not None:
        validate_component(component)
    root = root_tree if root_tree is not None else _api(base + commit)
    if not isinstance(root, dict) or root.get('truncated') or not isinstance(root.get('tree'), list):
        raise ValueError('Depo kök ağacı eksik')
    entries = root['tree']
    if len(entries) > MAX_TREE_ENTRIES:
        raise ValueError('Depo ağacı çok büyük')
    paths = {e['path'] for e in entries if isinstance(e, dict)
             and e.get('type') == 'blob' and e.get('mode', '100644') in ('100644', '100755')
             and _safe_name(e.get('path'))}
    directories = [e for e in entries if isinstance(e, dict) and e.get('type') == 'tree'
                   and _safe_name(e.get('path')) and e['path'].casefold() not in _DISCOVERY_SKIP]
    if not directories:
        return paths, False
    # An explicit root product is enough for a first *card*, not for
    # proving the repository contains only one application.
    if root_files and component is None:
        return paths, True
    first = component.split('/')[0] if component else None
    preferred = [e for e in directories if e['path'] == first] if first else []
    candidates = [e for e in directories if e['path'].casefold() in _DISCOVERY_DIRS and e not in preferred]
    targets = (preferred + candidates)[:2]
    for entry in targets:
        sha = entry.get('sha', '')
        if not isinstance(sha, str) or not re.fullmatch(r'[a-fA-F0-9]{40}', sha):
            continue
        try:
            subtree = _api(base + sha + '?recursive=1', timeout=5)
        except (ValueError, AssertionError, KeyError):
            continue
        if not isinstance(subtree, dict) or subtree.get('truncated') or not isinstance(subtree.get('tree'), list):
            continue
        for node in subtree['tree']:
            if isinstance(node, dict) and node.get('type') == 'blob' and node.get('mode', '100644') in ('100644', '100755'):
                name = entry['path'] + '/' + str(node.get('path', ''))
                if _safe_name(name) and not any(part.casefold() in _DISCOVERY_SKIP for part in PurePosixPath(name).parts[:-1]):
                    paths.add(name)
                    if len(paths) > MAX_TREE_ENTRIES:
                        raise ValueError('Depo ağacı çok büyük')
    if component and not any(p.startswith(component.rstrip('/') + '/') for p in paths):
        # Explicit component cannot silently resolve to another application.
        raise ValueError('Seçili bileşenin bilgi dosyaları bulunamadı')
    if not discover_components(paths) and not any(p in paths for p in ('manifest.webmanifest', 'Info.plist', 'AndroidManifest.xml')):
        result = _api(base + commit + '?recursive=1', timeout=7)
        if not isinstance(result, dict) or result.get('truncated') or not isinstance(result.get('tree'), list) or len(result['tree']) > MAX_TREE_ENTRIES:
            raise ValueError('Depo ağacı eksik veya çok büyük')
        paths = {e['path'] for e in result['tree'] if isinstance(e, dict)
                 and e.get('type') == 'blob' and e.get('mode', '100644') in ('100644', '100755')
                 and _safe_name(e.get('path')) and not any(part.casefold() in _DISCOVERY_SKIP for part in PurePosixPath(e['path']).parts[:-1])}
        return paths, False
    return paths, len(targets) < len(directories)


def _complete_card_inventory(repository, commit, *, component=None, root_tree=None, complete_tree=False):
    """One commit-bound inventory for every technology, without downloading sources.

    A partial root/subtree listing is never silently treated as a complete
    repository. Git tree recursion lists *paths*, not their contents. Only
    relevant small manifest contents are fetched later. A truncated or
    overlarge tree can use the existing bounded discovery as a visibly partial
    fallback instead of fabricating identity facts.
    """
    from source_components import validate_component
    if component is not None:
        validate_component(component)
    base = f'repos/{repository}/git/trees/{commit}'
    root = root_tree if root_tree is not None else _api(base)
    if not isinstance(root, dict) or root.get('truncated') or not isinstance(root.get('tree'), list):
        raise ValueError('Depo kök ağacı eksik')
    directories = [node for node in root['tree'] if isinstance(node, dict)
                   and node.get('type') == 'tree' and _safe_name(node.get('path'))]
    if complete_tree or not directories:
        # The caller already supplied GitHub's non-truncated recursive tree.
        # Querying it again doubles latency on every nontrivial repository.
        nodes = root['tree']
    else:
        try:
            full = _api(base + '?recursive=1', timeout=9)
        except ValueError:
            # API size/timeout failures are not a claim of complete inventory.
            return _repository_paths(repository, commit, component=component,
                                     root_tree=root)
        if not isinstance(full, dict) or not isinstance(full.get('tree'), list):
            raise ValueError('Depo ağacı eksik')
        if full.get('truncated') or len(full['tree']) > MAX_TREE_ENTRIES:
            return _repository_paths(repository, commit, component=component,
                                     root_tree=root)
        nodes = full['tree']
    if len(nodes) > MAX_TREE_ENTRIES:
        raise ValueError('Depo ağacı çok büyük')
    paths = set()
    for node in nodes:
        if not isinstance(node, dict) or node.get('type') != 'blob':
            continue
        name = node.get('path')
        if (node.get('mode', '100644') not in ('100644', '100755') or
                not _safe_name(name) or
                any(part.casefold() in _DISCOVERY_SKIP
                    for part in PurePosixPath(name).parts[:-1])):
            continue
        paths.add(name)
    if component and not any(p.startswith(component.rstrip('/') + '/') for p in paths):
        raise ValueError('Seçili bileşenin bilgi dosyaları bulunamadı')
    return paths, False



class ManifestReadError(ValueError):
    """Safe file-scoped GitHub manifest error; never include CLI stderr or URLs."""

    def __init__(self, path, kind):
        self.path = path if _safe_name(path) else '(invalid path)'
        self.kind = kind
        super().__init__(f'GitHub manifest {kind}: {self.path}')


def _read_manifest(repository, commit, path):
    if not _safe_name(path):
        raise ManifestReadError(path, 'path')
    from urllib.parse import quote
    try:
        payload = _api(f'repos/{repository}/contents/{quote(path, safe="/")}?ref={commit}')
    except Exception as exc:
        # Retain underlying HTTP/timeout causes for the diagnostic classifier,
        # but never expose raw API/CLI output to the user.
        raise ManifestReadError(path, 'fetch') from exc
    if (not isinstance(payload, dict) or payload.get('type') != 'file'
            or payload.get('encoding') != 'base64' or not isinstance(payload.get('content'), str)):
        raise ManifestReadError(path, 'format')
    try:
        raw = base64.b64decode(''.join(payload['content'].split()), validate=True)
    except (ValueError, TypeError, UnicodeError, base64.binascii.Error) as exc:
        raise ManifestReadError(path, 'decode') from exc
    if len(raw) > MAX_FILE_BYTES:
        raise ManifestReadError(path, 'size')
    try:
        from source_manifest_readers import decode_manifest
        data = decode_manifest(path, raw)
    except (KeyError, ValueError, UnicodeError, TypeError, OSError) as exc:
        raise ManifestReadError(path, 'parse') from exc
    if not isinstance(data, (dict, str)):
        raise ManifestReadError(path, 'format')
    return data


def preview_repository(repository, *, include_icon=False, component=None, on_progress=None):
    """Bound the complete read-only preview, including all manifest requests."""
    token = _preview_deadline.set(time.monotonic() + PREVIEW_TOTAL_TIMEOUT)
    try:
        return _preview_repository_impl(repository, include_icon=include_icon, component=component,
                                        on_progress=on_progress)
    finally:
        _preview_deadline.reset(token)


def _preview_repository_impl(repository, *, include_icon=False, component=None, on_progress=None):
    """Return source-derived suggestions bound to an immutable commit SHA."""
    repository = validate_repository(repository)
    repo = _api('repos/' + repository)
    if not isinstance(repo, dict) or repo.get('full_name', '').casefold() != repository.casefold():
        raise ValueError('GitHub deposu kimliği doğrulanamadı')
    branch = repo.get('default_branch')
    if not isinstance(branch, str) or not re.fullmatch(r'[A-Za-z0-9_.\-/]+', branch) or '..' in branch:
        raise ValueError('Varsayılan dal doğrulanamadı')
    # commits endpoint accepts branches containing '/', unlike constructing a /git/ref/ path.
    from urllib.parse import quote
    commit_data = _api('repos/' + repository + '/commits/' + quote(branch, safe=''))
    commit = commit_data.get('sha', '') if isinstance(commit_data, dict) else ''
    if not isinstance(commit, str) or not re.fullmatch(r'[a-fA-F0-9]{40}', commit):
        raise ValueError('Kaynak commit SHA doğrulanamadı')
    # One recursive *path inventory* first: no blob contents are transferred.
    # This is the only generic way to discover all identity manifests without
    # assuming application-specific directory names. Use bounded shallow
    # discovery only if GitHub cannot return a complete tree.
    try:
        inventory = _api(f'repos/{repository}/git/trees/{commit}?recursive=1', timeout=9)
    except (ValueError, AssertionError):
        inventory = None
    if (isinstance(inventory, dict) and not inventory.get('truncated')
            and isinstance(inventory.get('tree'), list)
            and len(inventory['tree']) <= MAX_TREE_ENTRIES):
        shallow = inventory
    else:
        shallow = _api(f'repos/{repository}/git/trees/{commit}')
    if not isinstance(shallow, dict) or shallow.get('truncated') or not isinstance(shallow.get('tree'), list):
        raise ValueError('Depo kök ağacı eksik')
    # GitHub may cache file access, but never decides product identity itself.
    # Use the same complete file inventory as local/ZIP whenever GitHub permits.
    # Root metadata alone is NOT enough: a nested manifest may own the actual
    # desktop product, version, icon or publisher.
    paths, partial_inventory = _complete_card_inventory(
        repository, commit, component=component, root_tree=shallow,
        complete_tree=(shallow is inventory and isinstance(inventory, dict)
                       and not inventory.get('truncated') and isinstance(inventory.get('tree'), list)
                       and len(inventory['tree']) <= MAX_TREE_ENTRIES))
    from source_components import discover_components
    components = discover_components(paths)
    from source_manifest_readers import relevant_manifests
    allowed = relevant_manifests(paths)
    # The UI requests an application card, not the complete 12-group deep scan.
    # Cap remote content fetches independently from the shared local parsers.
    # Only identity-bearing inputs are fetched; deeper evidence is available
    # later through the full source inspection workflow.
    from source_profile_core import card_manifest_priority
    prioritized = card_manifest_priority(paths)
    # Keep bounded card candidates, but do not discard authoritative identity
    # declarations merely because unrelated project files sorted ahead of them.
    # A very large monorepo can contain hundreds of perfectly valid but
    # unrelated manifests. Do not turn a source-selection card into hundreds
    # of sequential GitHub API requests; the full inventory is still known.
    # When a component is explicitly requested, its own manifests come first.
    if component:
        prefix = component.rstrip('/') + '/'
        prioritized = sorted(prioritized,
                             key=lambda name: (0 if name.startswith(prefix) else 1,
                                               len(PurePosixPath(name).parts), name.casefold()))
    # The source-neutral core owns the order of candidate declarations.  Start
    # with a small latency-friendly batch, then request more by missing field;
    # there is deliberately no 20+12 hard ceiling.  A missing field may not be
    # fabricated from a sibling application or the repository catalogue.
    from source_profile_core import identity_backfill_candidates
    from source_read_contract import DeferredReadError
    card = set(prioritized[:CARD_INITIAL_BATCH])
    for version_file in ('VERSION', 'metadata/VERSION.txt', 'VERSION.txt', 'requirements.txt'):
        if version_file in paths:
            card.add(version_file)
    extra_reqs = sorted(
        p for p in paths
        if '/' not in p and p.casefold().startswith('requirements-') and p.casefold().endswith('.txt')
        and not any(tok in p.casefold() for tok in ('test', 'dev', 'lint', 'doc'))
    )
    card.update(extra_reqs[:6])
    # Explicit builder declarations and the package they own are one product.
    builder_configs = [p for p in prioritized if PurePosixPath(p).name in
                       ('electron-builder.yml', 'electron-builder.yaml',
                        'electron-builder.json')]
    if len(builder_configs) == 1:
        card.add(builder_configs[0])
    manifest_failures = {}
    successfully_read = set()
    transfer = {'bytes': 0, 'read_count': 0, 'budget_exhausted': False}
    @lru_cache(maxsize=None)
    def fetch_card_manifest(path):
        # Cache only successful decoded manifests.  The immutable commit SHA
        # is part of this request's scope, so a new preview cannot use stale
        # content from a different source revision.
        if transfer['budget_exhausted']:
            raise DeferredReadError('metadata transfer budget exhausted')
        try:
            data = _read_manifest(repository, commit, path)
        except ManifestReadError as exc:
            manifest_failures[path] = exc.kind
            raise KeyError(path) from exc
        except Exception as exc:
            # A single unexpected parser failure must not lose good evidence
            # from other manifest files. Never persist raw exception text.
            manifest_failures[path] = 'unexpected'
            raise KeyError(path) from exc
        size = len(json.dumps(data, ensure_ascii=False, default=str).encode('utf-8'))
        if transfer['bytes'] + size > CARD_METADATA_BYTE_BUDGET:
            transfer['budget_exhausted'] = True
            raise DeferredReadError('metadata transfer budget exhausted')
        transfer['bytes'] += size
        transfer['read_count'] += 1
        successfully_read.add(path)
        return data

    def read(path):
        if path not in paths:
            raise KeyError(path)
        if path not in allowed:
            raise DeferredReadError('non-manifest content is deferred')
        if path not in card:
            raise DeferredReadError('manifest not yet scheduled')
        if _preview_deadline.get() is not None and time.monotonic() >= _preview_deadline.get():
            transfer['budget_exhausted'] = True
            raise DeferredReadError('preview deadline exhausted')
        return fetch_card_manifest(path)

    # Detect automatically owned desktop component only when its package has
    # actually been admitted; never let incomplete inventories cause guessing.
    automatic_component = None
    if component is None:
        from source_product_component import preferred_desktop_component
        packages = {p for p in paths if PurePosixPath(p).name == 'package.json'}
        if packages.issubset(card):
            automatic_component = preferred_desktop_component(paths, read)
        if automatic_component is not None:
            component = automatic_component

    result = resolve_card_profile(paths, read, component=component,
                                  allow_auto_component=(component is None))
    fields = ('name', 'version', 'publisher', 'app_id', 'icon')
    def notify(profile):
        if callable(on_progress):
            # UI clients see provisional source-derived hints only. They must
            # not enable confirmation or publishing until the final result.
            on_progress({key: profile.get(key, '') for key in
                         ('name', 'version', 'technology', 'publisher', 'app_id', 'icon')})
    notify(result)
    # Additional candidates are ranked by the same core used for local/ZIP/RAR.
    # Check missing fields after every small batch and cease requests as soon as
    # the identity is complete, the deadline expires or the byte limit is hit.
    # This is request-count-independent: large repositories can use >32 reads.
    seen = set(card)
    refinement_reads = 0
    while not transfer['budget_exhausted']:
        missing = {field for field in fields if not result.get(field)}
        if not missing:
            break
        from_core = identity_backfill_candidates(paths, already=seen,
                   component=component, missing=missing)
        # All identity-bearing manifest types can be needed, not just those
        # eligible for the old 12-file backfill. A nested package.json must
        # remain reachable after a crowded first batch.
        scoped = (lambda name: name.startswith(component.rstrip('/') + '/')) if component else (lambda name: True)
        extra_packages = ([p for p in prioritized if p not in seen and scoped(p)]
                          if {'name', 'version'} & missing else [])
        remaining = list(dict.fromkeys(from_core + extra_packages))
        if not remaining:
            break
        batch = remaining[:CARD_REFINE_BATCH]
        for path in batch:
            card.add(path)
            seen.add(path)
        if _preview_deadline.get() is not None and time.monotonic() >= _preview_deadline.get():
            transfer['budget_exhausted'] = True
            break
        result = resolve_card_profile(paths, read, component=component,
                                      allow_auto_component=(component is None))
        notify(result)
        refinement_reads += len(batch)
        # Resolve may not inspect a scheduled path (e.g. a config for an
        # unselected sibling). Avoid declaring that file downloaded when it
        # has not been fetched, and do not issue speculative requests.
    card_paths = frozenset(card)
    result.setdefault('name', '')
    for field in ('version', 'publisher', 'app_id', 'icon', 'technology'):
        result.setdefault(field, '')
    result['repository'] = repository
    result['url'] = 'https://github.com/' + repository
    result['kind'] = ('extension' if 'eklentisi' in str(result['technology']).casefold()
                      else 'windows')
    # Fetch limitation is explicit; a partial card is not a complete profile.
    # The initial application card does not need every CI, quality or release
    # declaration. Report partial *card identity* separately from the deep
    # 12-group inspection, so a huge tests folder is not a false card failure.
    from source_profile_core import card_manifest_priority
    identity_manifest_paths = set(card_manifest_priority(paths))
    missing_manifests = sorted(p for p in identity_manifest_paths
                               if p not in successfully_read)
    # A scheduled but unconsumed declaration does not count as read evidence.
    # An inaccessible or not-yet-obtained file cannot silently turn an
    # incomplete card into a fully verified product profile.

    result['_metadata_partial'] = bool(missing_manifests or partial_inventory or manifest_failures
                                       or result.get('_evidence_incomplete') or transfer['budget_exhausted'])
    result['_profile_complete'] = not result['_metadata_partial']
    result['_missing_manifest_count'] = len(missing_manifests)
    result['_manifest_read_failures'] = dict(sorted(manifest_failures.items()))
    result['_unread_manifest_paths'] = missing_manifests[:64]
    result['_card_manifest_reads'] = transfer['read_count']
    result['_card_metadata_bytes'] = transfer['bytes']
    result['_card_read_limit'] = 'time_and_bytes'
    result['_card_metadata_budget_bytes'] = CARD_METADATA_BYTE_BUDGET
    result['_card_budget_exhausted'] = transfer['budget_exhausted']
    result['_source_components'] = components
    if automatic_component:
        result['_auto_component'] = automatic_component
    # Installer recipes, CI/release metadata and latest GitHub releases belong
    # to the on-demand preparation stage, never to the source-selection card.
    if include_icon and result.get('icon') in paths:
        from expert_source_identity import ALLOWED
        icon = result['icon']
        if PurePosixPath(icon).suffix.lower() in ALLOWED:
            try:
                payload = _api(f'repos/{repository}/contents/{quote(icon, safe="/")}?ref={commit}')
                if (payload.get('type') == 'file' and payload.get('encoding') == 'base64'
                        and 0 < payload.get('size', 0) <= 512 * 1024
                        and len(payload.get('content', '')) <= 750000):
                    image = base64.b64decode(payload['content'])
                    from github_logo_cache import valid_image
                    if len(image) == payload['size'] and valid_image(image, PurePosixPath(icon).suffix):
                        result['_icon_bytes'] = image
            except (OSError, ValueError, TypeError, KeyError, AttributeError):
                pass  # Identity hints remain usable without a remote image preview.
    if 'eklentisi' in str(result.get('technology') or '').casefold() or result.get('recipe') == 'manifest.json':
        result['kind'] = 'extension'
    else:
        result['kind'] = 'windows'
    return {**result, 'branch': branch, 'commit_sha': commit.lower(),
            'private': bool(repo.get('private')), 'verified': False,
                '_inventory_partial': partial_inventory}
