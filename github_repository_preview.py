"""Read-only, bounded project identity preview from a linked GitHub repository.

No clone, no source execution, no stored credentials, no publishing.
"""
import base64
import json
import re
import shutil
import subprocess
import tomllib
from pathlib import PurePosixPath

from release_center_profiles import validate_repository

MAX_FILE_BYTES = 128 * 1024
MAX_TREE_ENTRIES = 20000


def _api(endpoint, *, timeout=10):
    """Read GitHub metadata, using authenticated gh where available.

    Public repositories also work without the gh CLI. HTTP fallback is
    restricted to api.github.com, bounded in size/time, and sends no secrets.
    """
    if shutil.which('gh'):
        try:
            proc = subprocess.run(['gh', 'api', endpoint], capture_output=True,
                                  text=True, check=True, timeout=timeout,
                                  creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            return json.loads(proc.stdout)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError,
                json.JSONDecodeError):
            # Public API fallback is safe. Private repositories still require
            # valid gh authentication, and will fail closed here.
            pass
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
            raw = response.read(1024 * 1024 + 1)
            if len(raw) > 1024 * 1024:
                raise ValueError('GitHub metadata boyut sınırını aşıyor')
            return json.loads(raw.decode('utf-8'))
    except (HTTPError, URLError, TimeoutError, OSError, UnicodeError,
            json.JSONDecodeError) as exc:
        raise ValueError('GitHub bilgileri okunamadı; depo erişimini ve bağlantıyı kontrol edin') from exc


def _safe_name(value):
    return isinstance(value, str) and bool(value) and len(value) <= 256 and not any(
        x in value for x in ('\\', '\x00', '..', '?', '#', '&', '%', ':')) and not PurePosixPath(value).is_absolute()


def _read_manifest(repository, commit, path):
    if not _safe_name(path):
        raise ValueError('Güvensiz proje bilgi dosyası yolu')
    payload = _api(f'repos/{repository}/contents/{path}?ref={commit}')
    if not isinstance(payload, dict) or payload.get('type') != 'file' or payload.get('encoding') != 'base64':
        raise ValueError('Proje bilgi dosyası beklenen biçimde değil')
    try:
        raw = base64.b64decode(payload['content'], validate=False)
        if len(raw) > MAX_FILE_BYTES:
            raise ValueError('Proje bilgi dosyası boyut sınırını aşıyor')
        from source_manifest_readers import decode_manifest
        data = decode_manifest(path, raw)
    except (KeyError, ValueError, UnicodeError, TypeError) as exc:
        raise ValueError('Proje bilgi dosyası okunamadı') from exc
    if not isinstance(data, (dict, str)):
        raise ValueError('Proje bilgi dosyası okunamadı')
    return data


def _string(value):
    return value.strip()[:256] if isinstance(value, str) else ''


def _author(data):
    author = data.get('author', '')
    return _string(author.get('name', '')) if isinstance(author, dict) else _string(author)


def _identity_from_files(repository, paths, read):
    """Derive optional hints; never assert build readiness from repository metadata."""
    config = read('packpilot-package.json') if 'packpilot-package.json' in paths else read('pilotage-package.json') if 'pilotage-package.json' in paths else {}
    package = read('package.json') if 'package.json' in paths else {}
    builder = read('electron-builder.json') if 'electron-builder.json' in paths else {}
    pyproject = read('pyproject.toml') if 'pyproject.toml' in paths else {}
    python_project = pyproject.get('project', {}) if isinstance(pyproject, dict) else {}
    if not isinstance(python_project, dict):
        python_project = {}
    if not isinstance(config, dict) or not isinstance(package, dict) or not isinstance(builder, dict):
        raise ValueError('Proje manifesti geçersiz')
    deps = set()
    for group in ('dependencies', 'devDependencies'):
        if isinstance(package.get(group), dict):
            deps.update(package[group])
    if 'next' in deps and ('electron' in deps or 'electron-builder' in deps):
        technology = 'Next.js + Electron'
    elif 'electron' in deps or 'electron-builder' in deps:
        technology = 'Electron'
    elif 'next' in deps:
        technology = 'Next.js'
    elif 'react' in deps:
        technology = 'React / Node.js'
    elif package:
        technology = 'Node.js'
    elif 'pyproject.toml' in paths or 'requirements.txt' in paths or 'main.py' in paths:
        technology = 'Python'
    elif any(p.endswith('.csproj') for p in paths):
        technology = '.NET'
    elif 'pom.xml' in paths or 'build.gradle' in paths or 'build.gradle.kts' in paths:
        technology = 'Java'
    elif 'CMakeLists.txt' in paths:
        technology = 'C / C++'
    else:
        technology = 'Belirlenemedi'
    owner = repository.split('/')[0]
    name = (_string(config.get('display_name')) or _string(config.get('name'))
            or _string(builder.get('productName'))
            or _string(package.get('productName')) or _string(package.get('name'))
            or _string(python_project.get('name'))
            or repository.split('/')[1])
    # The UI treats these values as suggestions, not reviewed publishing identity.
    version = (_string(config.get('version')) or _string(package.get('version'))
               or _string(python_project.get('version')))
    publisher = (_string(config.get('publisher')) or _string(config.get('owner'))
                 or _author(package) or owner)
    build_config = package.get('build', {}) if isinstance(package.get('build'), dict) else {}
    app_id = (_string(config.get('app_id')) or _string(builder.get('appId'))
              or _string(build_config.get('appId')))
    icon = (_string(config.get('icon')) or _string(builder.get('icon'))
            or _string(build_config.get('icon')))
    if not icon:
        for possible in ('desktop/assets/app.ico', 'assets/app.ico', 'icon.ico'):
            if possible in paths:
                icon = possible
                break
    if icon and (not _safe_name(icon) or icon not in paths):
        icon = ''
    # Manifest hints are read only; neither package scripts nor code are run.
    from source_profile_hints import declared_hints
    script_hints = declared_hints(package, paths)
    # An entrypoint is a suggestion only when a known declarative path exists.
    declared_main = _string(package.get('main'))
    if declared_main and _safe_name(declared_main) and declared_main in paths:
        entry = declared_main
    else:
        entry = next((candidate for candidate in ('main.py', 'src/main.py', 'app.py',
                         'src/index.js', 'src/main.ts', 'index.js') if candidate in paths), '')
    from source_manifest_profile import declared_profile
    supplemental = declared_profile(paths, lambda name: read(name))
    if supplemental.get('composite'):
        return {**supplemental, 'repository': repository, 'url': 'https://github.com/' + repository}
    # Use one common reader for technology-specific metadata and test candidates.
    # Always preserve existing GitHub-specific identity precedence below.
    return {'entry': script_hints.get('entry') or supplemental.get('entry', '') or (entry if not supplemental.get('technology') else ''), 'recipe': script_hints.get('recipe', '') or supplemental.get('recipe', ''),
            'name': name if name != repository.split('/')[1] else supplemental.get('name', name), 'version': version or supplemental.get('version', ''), 'technology': supplemental.get('technology', technology) if technology == 'Belirlenemedi' else technology,
            'publisher': supplemental.get('publisher', owner) if publisher == owner else publisher, 'app_id': app_id or supplemental.get('app_id', ''), 'icon': icon or supplemental.get('icon', ''),
            'repository': repository, 'url': 'https://github.com/' + repository,
            'test_recipe': supplemental.get('test_recipe', ''),
            **{key: value for key, value in supplemental.items()
               if key not in ('name', 'version', 'publisher', 'app_id', 'icon', 'entry', 'recipe', 'url', 'technology', 'test_recipe')}}


def preview_repository(repository, *, include_icon=False):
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
    tree = _api('repos/' + repository + '/git/trees/' + commit + '?recursive=1')
    if not isinstance(tree, dict) or tree.get('truncated') or not isinstance(tree.get('tree'), list) or len(tree['tree']) > MAX_TREE_ENTRIES:
        raise ValueError('Depo ağacı eksik veya çok büyük; metadata güvenli biçimde çıkarılamadı')
    paths = {e['path'] for e in tree['tree'] if isinstance(e, dict) and e.get('type') == 'blob'
             and e.get('mode', '100644') in ('100644', '100755') and _safe_name(e.get('path'))}
    from source_manifest_readers import relevant_manifests
    allowed = relevant_manifests(paths)
    def read(path):
        if path not in allowed or path not in paths:
            return {}
        return _read_manifest(repository, commit, path)
    result = _identity_from_files(repository, paths, read)
    from source_windows_recipe import SCRIPT_PATHS
    scripts = [name for name in SCRIPT_PATHS if name in paths]
    if len(scripts) == 1:
        script = scripts[0]
        installers = [path for path in paths if PurePosixPath(path).parent == PurePosixPath(script).parent
                      and PurePosixPath(path).suffix.lower() == '.iss']
        from expert_recipe_preview import windows_version_facts
        script_text = _read_manifest(repository, commit, script)
        installer_text = read(installers[0]) if len(installers) == 1 else ''
        result.update(windows_version_facts(script_text, installer_text))
        if installer_text:
            result['_discovered_build_plan'] = 'Windows Setup · ' + script + ' + ' + installers[0]
        elif not installers and ('RELEASE-INFO.json' not in paths or 'windows-build.json' in paths):
            result['_discovered_build_plan'] = 'PackPilot Setup · ' + script
    # A published release tag is a display-only hint when no project manifest
    # declares a version. Never promote a release tag into build metadata or
    # a version approved for signing/publishing.
    if not result.get('version'):
        try:
            latest = _api('repos/' + repository + '/releases/latest')
            tag = latest.get('tag_name', '') if isinstance(latest, dict) else ''
            if (isinstance(tag, str) and 1 <= len(tag) <= 64 and
                    re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._+\-]*', tag)):
                result['_release_version'] = tag
        except (OSError, ValueError, TypeError, KeyError):
            pass  # Repositories without published releases are common.
    if include_icon and result.get('icon') in paths:
        from expert_source_identity import ALLOWED
        icon = result['icon']
        if PurePosixPath(icon).suffix.lower() in ALLOWED:
            try:
                payload = _api(f'repos/{repository}/contents/{icon}?ref={commit}')
                if (payload.get('type') == 'file' and payload.get('encoding') == 'base64'
                        and 0 < payload.get('size', 0) <= 512 * 1024
                        and len(payload.get('content', '')) <= 750000):
                    image = base64.b64decode(payload['content'])
                    if len(image) == payload['size']:
                        result['_icon_bytes'] = image
            except (OSError, ValueError, TypeError, KeyError, AttributeError):
                pass  # Identity hints remain usable without a remote image preview.
    return {**result, 'branch': branch, 'commit_sha': commit.lower(),
            'private': bool(repo.get('private')), 'verified': False}
