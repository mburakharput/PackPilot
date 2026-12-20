"""Discover and approve a conventional source-owned Windows Setup recipe."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from local_source_prepare import _path_has_link_component

SCRIPT_PATHS = ('installer/build-windows.ps1', 'build-windows.ps1')


def inno_settings(text):
    setup = re.search(r'(?ims)^\[Setup\][ \t]*\r?\n(.*?)(?=^\[|\Z)', text)
    return setup[1] if setup else ''


def _literal_defines(text, environment=None):
    """Read simple ISPP literals and GetEnv + empty-value fallback, without execution.

    Conditional fallback declarations are considered only for the precise
    `#if Variable == ""` / `#endif` form. Unrelated conditional blocks are
    ignored; unknown expressions are never evaluated.
    """
    environment = os.environ if environment is None else environment
    definitions = {}
    origins = {}
    active = [True]
    conditional = []
    for line in text.splitlines():
        line = line.strip()
        matched = re.fullmatch(r'#if\s+(\w+)\s*==\s*""', line)
        if matched:
            conditional.append(('known', matched[1]))
            active.append(active[-1] and definitions.get(matched[1], '') == '')
            continue
        # Inno Setup's conventional ``#ifndef AppVersion`` fallback is a
        # declarative literal guard. Evaluate only the presence of an already
        # known macro; never run arbitrary preprocessor expressions. This is
        # common for Windows apps whose version lives only in installer/*.iss.
        guard = re.fullmatch(r'#(ifndef|ifdef)\s+([A-Za-z_][A-Za-z0-9_]*)', line)
        if guard:
            kind, name = guard.groups()
            defined = name in definitions
            conditional.append((kind, name))
            active.append(active[-1] and (not defined if kind == 'ifndef' else defined))
            continue
        if re.match(r'#if(?:def|ndef)?\b', line):
            conditional.append(('unknown', ''))
            active.append(False)
            continue
        if line == '#else' and conditional:
            kind, name = conditional[-1]
            parent = active[-2]
            if kind == 'known':
                active[-1] = parent and definitions.get(name, '') != ''
            elif kind == 'ifndef':
                active[-1] = parent and name in definitions
            elif kind == 'ifdef':
                active[-1] = parent and name not in definitions
            else:
                active[-1] = False
            continue
        if line == '#endif' and conditional:
            conditional.pop()
            active.pop()
            continue
        if not active[-1]:
            continue
        match = re.fullmatch(r'#define\s+(\w+)\s+"([^"\r\n]{0,160})"', line)
        if match:
            definitions[match[1]] = match[2]
            continue
        match = re.fullmatch(r'#define\s+(\w+)\s+GetEnv\("([A-Za-z_][A-Za-z0-9_]*)"\)', line)
        if match:
            var, key = match.groups()
            definitions[var] = str(environment.get(key, ''))
            origins[var] = key
    return definitions, origins


def _expand_literal(value, definitions):
    """Expand safe ISPP string macros without executing preprocessor code."""
    for _ in range(8):
        updated = re.sub(r'\{#(\w+)\}',
                         lambda m: definitions.get(m[1], m[0]), value)
        if updated == value:
            break
        value = updated
    if '{#' in value or '{' in value or '}' in value:
        raise ValueError('Windows tarifinde dinamik Inno makrosu otomatik çözümlenemedi: ' + value[:100])
    return value


def installer_identity(text, setup, environment=None):
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    setup = setup.replace('\r\n', '\n').replace('\r', '\n')
    definitions, _ = _literal_defines(text, environment)

    def setting(key):
        value = re.search(rf'(?im)^{key}[ \t]*=[ \t]*([^;\r\n]+)', setup)
        if not value:
            return ''
        try:
            return _expand_literal(value[1].strip(), definitions)
        except ValueError:
            return ''

    raw_app_id = re.search(r'(?im)^AppId[ \t]*=[ \t]*(\{\{[a-fA-F0-9-]{36}\})[ \t]*$', setup)
    app_id = re.fullmatch(r'\{\{([a-fA-F0-9-]{36})\}', raw_app_id[1]) if raw_app_id else None
    return {'name': setting('AppName'), 'publisher': setting('AppPublisher'),
            'version': setting('AppVersion'), 'app_id': app_id[1] if app_id else ''}


def discover(source, *, environment=None):
    """Discover a source-owned script and matching installer, independently of app name.

    This function never runs scripts, resolves dynamic Inno functions, or trusts
    a previously compiled artifact. Ambiguous recipes are rejected.
    """
    source = Path(source).resolve()
    from packpilot_core.services.powershell_script_inspector import (
        CANONICAL_SCRIPT_PATHS, discover_build_scripts, inspect_powershell_parameters,
        declared_version_parameter_from_info, parameter_names,
        supports_prepare_only, supports_skip_installer,
    )
    scripts = discover_build_scripts(source)
    if not scripts:
        return None
    if len(scripts) != 1:
        raise ValueError('Birden fazla Windows derleme betiği bulundu.')
    script = scripts[0]
    script_rel = script.relative_to(source).as_posix()
    is_canonical_root_script = script_rel.casefold() in {c.casefold() for c in CANONICAL_SCRIPT_PATHS}
    installers = sorted(script.parent.glob('*.iss'))
    if not installers:
        return None
    if len(installers) != 1:
        if not is_canonical_root_script:
            return None
        raise ValueError('Windows betiğinin yanında birden fazla Inno Setup tarifi bulundu.')
    installer = installers[0]
    for path in (script, installer):
        if _path_has_link_component(path) or path.stat().st_size > 128 * 1024:
            raise ValueError('Windows derleme dosyası güvenli biçimde okunamadı.')
    settings = installer.read_text(encoding='utf-8-sig')
    setup = inno_settings(settings)
    if not setup:
        if not is_canonical_root_script:
            return None
        raise ValueError('Inno Setup dosyasında [Setup] bölümü bulunamadı.')
    output = re.findall(r'(?im)^OutputDir[ \t]*=[ \t]*([^;\r\n]+)', setup)
    name = re.findall(r'(?im)^OutputBaseFilename[ \t]*=[ \t]*([^;\r\n]+)', setup)
    if len(output) != 1 or len(name) != 1:
        if not is_canonical_root_script:
            # Nested packaging scripts (e.g. desktop-next/packaging/build-rust-windows.ps1)
            # commonly pass /O and /F to ISCC on the command line rather than hardcoding
            # OutputDir/OutputBaseFilename in [Setup]. Do not abort native adapters or tests.
            return None
        raise ValueError('Windows tarifi açık bir çıktı klasörü ve EXE adı belirtmeli.')
    environment = dict(os.environ if environment is None else environment)
    definitions, origins = _literal_defines(settings, environment)
    script_text = script.read_text(encoding='utf-8-sig')
    identity = installer_identity(settings, setup, environment)
    version_macro = re.search(r'(?im)^AppVersion[ \t]*=[ \t]*\{#(\w+)\}[ \t]*(?:;[^\n]*)?$', setup)
    if version_macro and version_macro[1] in origins and not identity['version']:
        from generic_windows_setup import resolve_version
        source_version = literal_script_version(script_text)
        if not source_version:
            try:
                source_version = resolve_version(source, '')
            except ValueError:
                pass
        if source_version:
            environment[origins[version_macro[1]]] = source_version
            identity = installer_identity(settings, setup, environment)
    basename_macro = re.fullmatch(r'\{#(\w+)\}', name[0].strip())
    if basename_macro and basename_macro[1] in origins and not definitions.get(basename_macro[1]):
        stem = re.sub(r'[^\w.-]+', '-', identity['name']).strip('.-')[:65] or 'Windows'
        version_label = identity['version']
        suffix = '-' + version_label if re.fullmatch(r'[\w.-]{1,24}', version_label) else ''
        environment[origins[basename_macro[1]]] = stem + suffix + '-Setup'
    definitions, origins = _literal_defines(settings, environment)
    filename = _expand_literal(name[0].strip(), definitions)
    folder = _expand_literal(output[0].strip(), definitions)
    if not re.fullmatch(r'[\w.-]{1,100}', filename):
        raise ValueError('Windows tarifi EXE adı güvenli bir dosya adı olmalı.')
    if not re.fullmatch(r'[\w. /\\-]{1,160}', folder) or ':' in folder:
        raise ValueError('Windows tarifi için çıktı klasörü kaynak içinde sabit bir yol olmalı.')
    raw_folder = installer.parent / folder.replace('\\', '/')
    artifact = Path(os.path.abspath(raw_folder / (filename + '.exe')))
    if not artifact.is_relative_to(source) or _path_has_link_component(raw_folder):
        raise ValueError('Windows tarifi çıktı dosyası kaynak klasörünün içinde olmalı.')
    if artifact.exists():
        raise ValueError('Windows tarifi taze Setup üretmeli. Kaynakta aynı adlı hazır çıktı var.')
    plan = {'script': script.relative_to(source).as_posix(),
            'installer': installer.relative_to(source).as_posix(),
            'artifact': artifact.relative_to(source).as_posix(),
            **installer_identity(settings, setup, environment)}
    # Freeze the environment values used to choose the exact Setup filename.
    plan['recipe_environment'] = {key: environment.get(key, '') for key in origins.values()}
    # Literal file content is pinned to the approved source snapshot. These
    # hashes are evidence, never hard-coded application-specific allowlists.
    ps_info = inspect_powershell_parameters(script_text)
    version_parameter = declared_version_parameter_from_info(ps_info)
    if version_parameter:
        plan['version_parameter'] = version_parameter
    plan['script_parameters'] = parameter_names(ps_info)
    plan['script_parser'] = ps_info['parser']
    plan['has_cmdlet_binding'] = bool(ps_info.get('has_cmdlet_binding'))
    skip_installer_param = supports_skip_installer(ps_info)
    if skip_installer_param:
        plan['skip_installer_parameter'] = skip_installer_param
    if supports_prepare_only(ps_info):
        plan['prepare_only'] = True
    setup_script = script.with_name('build-setup.ps1')
    if version_parameter and setup_script.is_file() and not _path_has_link_component(setup_script):
        plan['separate_setup'] = True
    plan['recipe_sha256'] = {
        rel: hashlib.sha256((source / rel).read_bytes()).hexdigest()
        for rel in (plan['script'], plan['installer'])
    }
    return plan




def retarget_release(source, plan, requested_version, environment=None):
    """Bind the user's release version to an isolated source-owned Inno recipe.

    Prefer supported GetEnv parameters (no source changes). When a parameter is
    static, rewrite only exact Inno [Setup] keys in the temporary work copy.
    Refuse unsupported expressions; never edit the original selected source.
    Return (new pinned discovery plan, environment overrides).
    """
    from generic_windows_setup import valid_version

    version = str(requested_version).strip()
    if not valid_version(version):
        raise ValueError('Hedef sürüm geçersiz; Windows için 2-4 sayısal bölüm gereklidir.')
    source = Path(source).resolve()
    installer = source / plan['installer']
    if _path_has_link_component(installer):
        raise ValueError('Windows sürüm tarifi bağlantı içeremez.')
    content = installer.read_text(encoding='utf-8-sig')
    setup = inno_settings(content)
    definitions, origins = _literal_defines(content, environment)
    def setup_value(name):
        found = re.search(rf'(?im)^{name}[ \t]*=[ \t]*([^;\r\n]+)', setup)
        return found[1].strip() if found else None
    version_literal = setup_value('AppVersion')
    basename_literal = setup_value('OutputBaseFilename')
    if not version_literal or not basename_literal:
        raise ValueError('Kaynak Windows tarifinde sürüm veya çıktı adı alanı eksik.')

    base_env = dict(os.environ if environment is None else environment)
    overrides = {}
    def origin_of(value):
        matched = re.fullmatch(r'\{#([A-Za-z_][A-Za-z0-9_]*)\}', value)
        return origins.get(matched[1]) if matched else None

    version_env = origin_of(version_literal)
    basename_env = origin_of(basename_literal)
    if version_env:
        overrides[version_env] = version
    # The source-owned PowerShell runner may reset exported variables before
    # calling ISCC. Pin the actual [Setup] directive as well, in this PRIVATE
    # copy, so a script-side fallback cannot silently resurrect source version.
    pattern = r'(?im)^(AppVersion[ \t]*=[ \t]*)[^;\r\n]+'
    content, count = re.subn(pattern, lambda m: m[1] + version, content, count=1)
    if count != 1:
        raise ValueError('Kaynak Setup sürümü güvenle değiştirilemedi.')

    # Keep explicit installer resource-version metadata aligned with the
    # requested label; Windows PE fixed file versions are four-part numeric.
    # Inno calculates these automatically when the directives are absent.
    from generic_windows_setup import version_numbers
    numeric_version = '.'.join(str(x) for x in version_numbers(version))
    for metadata_field in ('VersionInfoVersion', 'VersionInfoProductVersion'):
        raw_metadata = setup_value(metadata_field)
        if raw_metadata:
            if re.fullmatch(r'\d+(?:\.\d+){1,3}', raw_metadata) or raw_metadata == '{#AppVersion}':
                # An unchanged source-version macro could otherwise leave the
                # compiled PE version at the old value despite AppVersion pinning.
                pattern = rf'(?im)^({metadata_field}[ \t]*=[ \t]*)[^;\r\n]+'
                content, count = re.subn(pattern, lambda m: m[1] + numeric_version, content, count=1)
                if count != 1:
                    raise ValueError('Kurulum kaynak sürüm alanı güvenle güncellenemedi: ' + metadata_field)
            else:
                raise ValueError('Kurulum PE sürümü dinamik veya desteklenmeyen biçimde: ' + metadata_field)
    appver = setup_value('AppVerName')
    old_label = str(plan.get('version') or '').strip()
    if appver and '{#AppVersion}' in appver:
        content = re.sub(r'(?im)^(AppVerName[ \t]*=[ \t]*)[^;\r\n]+',
                         lambda m: m[1] + appver.replace('{#AppVersion}', version),
                         content, count=1)
    elif appver and old_label and old_label in appver and '{#' not in appver:
        new_label = appver.replace(old_label, version)
        content = re.sub(r'(?im)^(AppVerName[ \t]*=[ \t]*)[^;\r\n]+',
                         lambda m: m[1] + new_label, content, count=1)

    old_name = Path(plan['artifact']).stem
    old_version = str(plan.get('version', '')).strip()
    if old_version and old_version.casefold() in old_name.casefold():
        output_name = re.sub(re.escape(old_version), lambda m: version, old_name, flags=re.I)
    else:
        output_name = old_name
    if not re.fullmatch(r'[\w.-]{1,100}', output_name):
        raise ValueError('Hedef Setup adı güvenli değil.')
    if basename_env:
        overrides[basename_env] = output_name
    # Materialize the approved filename even for GetEnv-driven recipes: the
    # script might overwrite the environment before launching Inno Setup.
    pattern = r'(?im)^(OutputBaseFilename[ \t]*=[ \t]*)[^;\r\n]+'
    content, count = re.subn(pattern, lambda m: m[1] + output_name, content, count=1)
    if count != 1:
        raise ValueError('Kaynak Setup dosya adı güvenle değiştirilemedi.')

    modified = content != installer.read_text(encoding='utf-8-sig')
    if modified:
        installer.write_text(content, encoding='utf-8')
    resolved_env = {**base_env, **overrides}
    refreshed = discover(source, environment=resolved_env)
    if refreshed['version'] != version:
        raise ValueError('Kaynak Setup sürümü hedef sürüme uyarlanamadı.')
    if refreshed['name'] != plan['name'] or refreshed['app_id'] != plan['app_id']:
        raise ValueError('Sürüm uyarlaması uygulama kimliğini değiştirdi.')
    refreshed['source_artifact'] = plan['artifact']
    refreshed['release_target_version'] = version
    refreshed['release_version_overrides'] = overrides
    print('SOURCE_RECIPE_VERSION_BOUND=' + json.dumps({
        'target': version, 'source_version': plan['version'],
        'output': refreshed['artifact'], 'method': 'environment' if not modified and bool(overrides) else 'isolated-source',
    }, ensure_ascii=False), flush=True)
    refreshed = retarget_script_output(source, refreshed, plan['artifact'])
    return refreshed, overrides


def retarget_script_output(source, plan, prior_artifact):
    """Retarget only *literal* previously detected Setup names in a PS runner.

    Never replace unrelated versions, source manifests, test assertions, or
    computed PowerShell expressions. Unsupported dynamic recipes remain the
    original script, and failure still gates release.
    """
    if plan.get('prepare_only') or plan.get('separate_setup'):
        return plan
    script = Path(source).resolve() / plan['script']
    if _path_has_link_component(script):
        raise ValueError('Windows betiği bağlantı içeremez.')
    old_stem = Path(prior_artifact).stem
    new_stem = Path(plan['artifact']).stem
    if old_stem.casefold() == new_stem.casefold():
        return plan
    content = script.read_text(encoding='utf-8-sig')
    # Only quoted, exact former EXE basenames (not arbitrary version tokens).
    pattern = re.compile(r'(?i)([\"\'])(%s\.exe)\1' % re.escape(old_stem))
    replaced, count = pattern.subn(lambda match: match[1] + new_stem + '.exe' + match[1], content)
    if count == 0:
        print('SOURCE_SCRIPT_OUTPUT_DYNAMIC=Kaynak betiğindeki eski çıktı yolu sabit bir dosya adı değil; betik güvenle değiştirilmedi.', flush=True)
        return plan
    script.write_text(replaced, encoding='utf-8')
    plan = dict(plan)
    plan['recipe_sha256'] = dict(plan['recipe_sha256'])
    plan['recipe_sha256'][plan['script']] = hashlib.sha256(script.read_bytes()).hexdigest()
    print('SOURCE_SCRIPT_OUTPUT_RETARGETED=' + json.dumps({'file': plan['script'], 'old': old_stem+'.exe', 'new': new_stem+'.exe', 'count': count}, ensure_ascii=False), flush=True)
    return plan


def retarget_identity(source, plan, requested_name, requested_publisher, environment=None):
    """Bind the selected installer display name and publisher in a PRIVATE copy.

    Only exact [Setup] directives are changed. The app GUID, installer source
    paths and signing certificate identity are never modified. Missing or
    unsupported directives fail closed before tests/builds begin.
    """
    source = Path(source).resolve()
    installer = source / plan['installer']
    if _path_has_link_component(installer):
        raise ValueError('Windows kimlik tarifi bağlantı içeremez.')
    name = str(requested_name or plan.get('name') or '').strip()
    publisher = str(requested_publisher or plan.get('publisher') or '').strip()
    for label, value in (('Uygulama adı', name), ('Yayıncı', publisher)):
        if not 1 <= len(value) <= 100 or any(c in value for c in '\r\n\x00{};'):
            raise ValueError(label + ' Windows Setup için geçersiz.')
    content = installer.read_text(encoding='utf-8-sig')
    original = content
    setup = inno_settings(content)
    if not setup:
        raise ValueError('Windows Setup kimlik alanları okunamadı.')
    for field, target in (('AppName', name), ('AppPublisher', publisher)):
        if target == plan.get('name' if field == 'AppName' else 'publisher'):
            continue
        matches = re.findall(r'(?im)^' + field + r'[ \t]*=[ \t]*[^\r\n]*$', setup)
        if len(matches) != 1:
            raise ValueError(field + ' kaynak tarifinde tekil değil; güvenli uyarlama yapılamaz.')
        pattern = r'(?im)^(' + field + r'[ \t]*=[ \t]*)[^\r\n]*$'
        content, count = re.subn(pattern, lambda m: m[1] + target, content, count=1)
        if count != 1:
            raise ValueError(field + ' kaynak tarifinde değiştirilemedi.')
    # Keep standard Windows uninstall and resource metadata consistent when
    # they contain an exact literal copied from the former source identity.
    setup_after = inno_settings(content)
    for directive, before, after in (
        ('UninstallDisplayName', plan.get('name', ''), name),
        ('DefaultGroupName', plan.get('name', ''), name),
        ('VersionInfoCompany', plan.get('publisher', ''), publisher),
    ):
        if not before or before == after:
            continue
        literal = re.search(r'(?im)^' + directive + r'[ \t]*=[ \t]*([^\r\n]+)$', setup_after)
        if literal and literal[1].strip() == before:
            content = re.sub(r'(?im)^(' + directive + r'[ \t]*=[ \t]*)[^\r\n]+$',
                             lambda m: m[1] + after, content, count=1)
    if plan.get('name') and plan['name'] != name:
        setup_after = inno_settings(content)
        appver = re.search(r'(?im)^AppVerName[ \t]*=[ \t]*([^\r\n]+)$', setup_after)
        if appver and appver[1].startswith(plan['name'] + ' '):
            content = re.sub(r'(?im)^(AppVerName[ \t]*=[ \t]*)[^\r\n]+$',
                             lambda m: m[1] + name + appver[1][len(plan['name']):], content, count=1)
    if content != original:
        installer.write_text(content, encoding='utf-8')
    refreshed = discover(source, environment=environment)
    if (refreshed['name'] != name or refreshed['publisher'] != publisher or
            refreshed['app_id'] != plan['app_id'] or refreshed['version'] != plan['version']):
        raise ValueError('Kurulum paketi kimliği istenen değerlere uyarlanamadı.')
    if plan.get('source_artifact'):
        refreshed['source_artifact'] = plan['source_artifact']
    refreshed['release_target_version'] = plan.get('release_target_version', plan['version'])
    refreshed['release_version_overrides'] = dict(plan.get('release_version_overrides') or {})
    if content != original:
        print('SOURCE_RECIPE_IDENTITY_BOUND=' + json.dumps({'name': name, 'publisher': publisher}, ensure_ascii=False), flush=True)
    return refreshed

def approve(plan, fingerprint, response, check_cancel, *, sleep=time.sleep):
    if response is None:
        raise ValueError('Windows derleme tarifi uygulama üzerinden açık onay gerektiriyor.')
    token = hashlib.sha256(json.dumps([plan, fingerprint], sort_keys=True).encode()).hexdigest()
    print('SOURCE_RECIPE_APPROVAL=' + json.dumps({**plan, 'token': token}, ensure_ascii=True), flush=True)
    while True:
        check_cancel()
        if _path_has_link_component(response):
            raise ValueError('Derleme onayı yolu bağlantı içeremez.')
        if response.is_file():
            with response.open('rb') as stream:
                data = stream.read(1025)
            response.unlink()
            if len(data) > 1024 or json.loads(data) != {'recipe_approval': token}:
                raise ValueError('Windows derleme tarifi onaylanmadı.')
            return
        sleep(.2)


def find_tools():
    from generic_windows_setup import installer_compiler

    powershell = shutil.which('powershell.exe')
    if not powershell:
        raise ValueError('Windows derleme tarifi için PowerShell gerekli.')
    return {'PowerShell': powershell, 'Inno Setup': installer_compiler('setup')}



def _supports_skip_tests(script):
    """Recognize an explicit PowerShell switch, never rewrite source scripts."""
    try:
        contents = script.read_text(encoding='utf-8-sig')
    except (OSError, UnicodeError):
        return False
    from packpilot_core.services.powershell_script_inspector import (
        inspect_powershell_parameters, supports_skip_tests,
    )
    return bool(supports_skip_tests(inspect_powershell_parameters(contents)))


def _check_source_signing_config(source, script):
    """Fail before a long build if a source-owned updater needs an unset key.

    Do not fabricate a key, bypass signature checks, or copy private material.
    """
    cfg = source / 'release-config.json'
    if not cfg.is_file() or _path_has_link_component(cfg):
        return
    try:
        data = json.loads(cfg.read_text(encoding='utf-8-sig'))
        script_text = script.read_text(encoding='utf-8-sig')
    except (OSError, UnicodeError, json.JSONDecodeError):
        return
    if not isinstance(data, dict) or 'signing_public_key' not in data:
        return
    # Only gate source scripts that themselves demand a configured key.
    if 'signing_public_key' not in script_text and 'Ed25519' not in script_text:
        return
    raw = data.get('signing_public_key')
    if not isinstance(raw, str) or not re.fullmatch(r'[a-fA-F0-9]{64}', raw) or raw == '0'*64:
        raise ValueError(
            'Kaynak projenin release-config.json dosyasında Ed25519 açık anahtarı tanımlı değil. '
            'Kapalı anahtarı kaynak klasörüne koymayın. Önce gerçek yayın anahtarını güvenilir '
            'imza ayarlarıyla eşleştirin; paket imzası denetimi atlanmadı.')

# Source-owned PowerShell recipes commonly use `git -C $Root archive ...`,
# `& git -C "$Root" archive ...` or assign the output to a variable.  The
# r116 detector anchored to `git archive` at the beginning of a line and
# therefore missed these ordinary invocations, after a successful Setup build.
# Recognize the *specific* archive subcommand, not arbitrary Git usage.
_GIT_ARCHIVE_CALL = re.compile(
    r"(?i)(?<![\w.\-])git(?:\.exe)?\s+"
    r"(?:(?:-C\s+(?:\"[^\"\r\n]+\"|'[^'\r\n]+'|\S+)\s+)|"
    r"(?:-c\s+(?:\"[^\"\r\n]+\"|'[^'\r\n]+'|\S+)\s+))*"
    r"archive\b"
)


def _needs_snapshot_git(script):
    """Detect common literal Git archive invocations, without executing a script.

    Quoted PowerShell comments are not fully parsed; we intentionally avoid
    treating comment-only lines as executable commands. This heuristic is
    limited to literal `git` / `git.exe`, not dynamic command names.
    """
    try:
        script_text = script.read_text(encoding='utf-8-sig')
    except (OSError, UnicodeError):
        return False
    return any(_GIT_ARCHIVE_CALL.search(line) for line in script_text.splitlines()
               if line.strip() and not line.lstrip().startswith('#'))


def _prepare_local_archive_snapshot(source, script=None):
    """Make an explicitly synthetic *local* Git snapshot for source-only ZIPs.

    No remote, source repository history or signing material is invented. Git's
    archive command can then archive the actual already-approved source snapshot.
    This is created in the disposable workspace, never in the user's source.
    """
    # r121: Do not guess from PowerShell text whether the source-owned script
    # invokes Git directly, through an alias, helper script, or variable.
    # Establish the local repository capability before launching ANY approved
    # source-owned Windows recipe. This never changes the user's source tree.
    git_dir = source / '.git'
    if git_dir.exists() or git_dir.is_symlink():
        print('SOURCE_GIT_SNAPSHOT_SKIPPED=Çalışma kopyasında Git meta verisi zaten var.', flush=True)
        return False
    git = shutil.which('git')
    if not git:
        print('SOURCE_GIT_SNAPSHOT_UNAVAILABLE=Git bulunamadı; Git gerektiren kaynak tarifi başarısız olabilir.', flush=True)
        if script is not None and _needs_snapshot_git(script):
            raise ValueError('Kaynak betiği git archive kullanıyor; Git kurulu değil.')
        return False
    if _path_has_link_component(source):
        raise ValueError('Git kaynak anlık görüntüsünde bağlantılı yol kullanılamaz.')
    # All commands run in the exclusively owned source workspace. No hooks,
    # signing, user credential helpers or global Git settings are permitted.
    empty_config = 'NUL' if os.name == 'nt' else '/dev/null'
    isolated_env = {**os.environ, 'GIT_CONFIG_NOSYSTEM': '1',
                    'GIT_CONFIG_GLOBAL': empty_config, 'GIT_TERMINAL_PROMPT': '0',
                    'GIT_NO_REPLACE_OBJECTS': '1'}
    hooks = source / '.packpilot-disabled-hooks'
    def invoke(*args):
        subprocess.run([git, '-c', 'core.hooksPath=' + str(hooks),
                        '-c', 'core.autocrlf=false', '-c', 'commit.gpgsign=false',
                        *args], cwd=source, env=isolated_env, check=True,
                        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=180)
    try:
        invoke('init', '--quiet')
        invoke('config', '--local', 'core.autocrlf', 'false')
        # A recipe may run git archive in a fresh process with system CRLF defaults.
        # Keep the exact already-verified policy bytes irrespective of text filters.
        attributes = git_dir / 'info' / 'attributes'
        with attributes.open('x', encoding='ascii', newline='\n') as stream:
            stream.write('/release-config.json -text -filter -ident -export-subst -export-ignore\n')
        invoke('add', '--all', '--force')
        invoke('-c', 'user.name=PackPilot Temporary Snapshot',
               '-c', 'user.email=packpilot-snapshot@invalid.local',
               'commit', '--quiet', '--allow-empty', '-m',
               'PACKPILOT TEMPORARY SOURCE SNAPSHOT - NOT ORIGINAL HISTORY')
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError('Geçici kaynak Git anlık görüntüsü oluşturulamadı: ' + str(exc)[:250]) from exc
    print('SOURCE_GIT_SNAPSHOT=Kaynak tarifi öncesinde yerel ve geçici Git anlık görüntüsü hazırlandı; '
          'özgün depo geçmişi değildir ve uzak depoya gönderilmez.', flush=True)
    return True


def _preserve_failed_setup(artifact, recovery_dir):
    """Backwards-compatible wrapper for the shared non-release recovery gate."""
    from artifact_recovery import recover
    return recover(artifact, recovery_dir, stage='source-recipe-postbuild')


def _script_parameters(script_text):
    from packpilot_core.services.powershell_script_inspector import _extract_param_block_static
    _, params = _extract_param_block_static(script_text)
    return params


def declared_version_parameter(script_text):
    from packpilot_core.services.powershell_script_inspector import (
        inspect_powershell_parameters, declared_version_parameter_from_info,
    )
    return declared_version_parameter_from_info(inspect_powershell_parameters(script_text))


def installer_application(source, installer):
    """Identify the payload executable by a launch/shortcut target or a single EXE."""
    content = installer.read_text(encoding='utf-8-sig')
    targets = set()
    for section in ('Icons', 'Run'):
        block = re.search(rf'(?ims)^\[{section}\][ \t]*\r?\n(.*?)(?=^\[|\Z)', content)
        if block:
            targets.update(re.findall(r'(?im)^[ \t]*(?![ \t]*;)[^\r\n]*?\bFilename:[ \t]*"\{app\}\\([\w .()+-]+\.exe)"', block[1]))
    roots = (source / 'dist', source / 'build-windows' / 'desktop')
    candidates = {item for root in roots if root.is_dir() and not _path_has_link_component(root)
                  for item in root.glob('*') if item.suffix.lower() == '.exe'
                  and item.is_file() and not _path_has_link_component(item)}
    matched = {item for item in candidates if any(item.name.casefold() == name.casefold() for name in targets)}
    chosen = matched or candidates
    return next(iter(chosen)) if len(chosen) == 1 else None


def literal_script_version(script_text):
    """Read a literal declared version without running project PowerShell."""
    from generic_windows_setup import valid_version

    script_text = re.sub(r'<#.*?#>', '', script_text, flags=re.S)
    values = re.findall(
        r'''(?im)(?:^[ \t]*|[,(][ \t]*)(?:\[(?:string|version)\][ \t]*)?\$(?:ReleaseVersion|AppVersion|Version)[ \t]*=[ \t]*["']([^"'\r\n]+)["']''',
        script_text)
    for parameter in _script_parameters(script_text):
        match = re.match(r'''(?is)^\s*(?:\[[^\]]*\]\s*)*\$Version\s*=\s*["']([^"'\r\n]+)["']''',
                         parameter)
        if match:
            values.append(match[1])
    versions = {value for value in values if valid_version(value)}
    return versions.pop() if len(versions) == 1 else ''


def target_version_argument(source, plan, requested_version):
    """Require source-owned scripts to opt in to changing the application version."""
    version_param = str(plan.get('version_parameter') or '')
    if not requested_version or (requested_version == plan['version'] and not plan.get('prepare_only')
                                 and version_param.casefold() != 'version'):
        return None
    from generic_windows_setup import valid_version

    if not valid_version(requested_version):
        raise ValueError('Hedef Windows sürümü geçersiz.')
    script = (Path(source) / plan['script']).read_text(encoding='utf-8-sig')
    if not declared_version_parameter(script):
        raise ValueError(
            f'Bu Windows derleme betiği hedef sürümü desteklemiyor '
            f'({plan["version"] or "belirsiz"} → {requested_version}). '
            'Betiğe -Version parametresi ekleyin veya kaynak sürümünü kullanın.')
    return requested_version


def build(source, plan, env, *, run, tools, preverified_tests=False, signing_config=None, signing_app=None, recovery_dir=None, package_version=None, target_version=None, original_installer=None, approved_setup=None, portable_only=False):
    from build_receipt import verify_windows_pe

    # Revalidate the approved recipe immediately before launching its script.
    for relative, digest in plan.get('recipe_sha256', {}).items():
        path = source / relative
        if (_path_has_link_component(path) or not path.is_file()
                or hashlib.sha256(path.read_bytes()).hexdigest() != digest):
            raise ValueError('Onaylanan derleme tarifi değişti: ' + relative)
    for key, discovered in plan.get('recipe_environment', {}).items():
        if env.get(key, '') != discovered:
            raise ValueError('Derleme tarifi ortam değişkeni keşiften sonra değişti: ' + key)
    script_path = source / plan['script']
    # Compare the real source-owned installer identity with the delivery version
    # before invoking expensive compilers. A prerelease suffix alone is reported
    # explicitly because release channels may deliberately differ.
    if package_version and plan.get('version'):
        requested = str(package_version).strip().lstrip('vV')
        recipe = str(plan['version']).strip().lstrip('vV')
        base_pattern = r'^(\d+\.\d+\.\d+)'
        requested_base = re.match(base_pattern, requested)
        recipe_base = re.match(base_pattern, recipe)
        if requested_base and recipe_base and requested_base[1] != recipe_base[1]:
            raise ValueError('Paket sürümü ile Windows tarifi ana sürümü uyuşmuyor: '
                             + requested + ' / ' + recipe)
        if requested.casefold() != recipe.casefold():
            print('SOURCE_RECIPE_VERSION_VARIANT=Teslim sürümü ' + requested +
                  '; kaynak Setup sürümü ' + recipe +
                  '. Yayın öncesi sürüm kimliği ayrıca doğrulanmalı.', flush=True)
    if signing_config and signing_app:
        from source_signing_bridge import bind_public_key
        # Capture the exact pre-bind source bytes; record only a verified public
        # key transformation, never exempt the whole config from integrity.
        signing_cfg = source / 'release-config.json'
        before_signing_cfg = signing_cfg.read_bytes() if signing_cfg.is_file() else None
        if bind_public_key(source, signing_config, signing_app):
            from generic_job_evidence import record_controlled_signing_key_binding
            record_controlled_signing_key_binding(source, before_signing_cfg)
            print('SOURCE_SIGNING_PUBLIC_KEY_BOUND=Onaylanan yerel Ed25519 açık anahtarı geçici kaynak kopyasına aktarıldı.', flush=True)
    _check_source_signing_config(source, script_path)
    artifact = source / plan['artifact']
    if artifact.exists() or _path_has_link_component(artifact):
        raise ValueError('Derleme çıktısının yolu taze ve bağlantısız olmalı.')
    command = [tools['PowerShell'], '-NoProfile', '-NonInteractive', '-ExecutionPolicy',
               'RemoteSigned', '-File', str(script_path)]
    prepare_switch = plan.get('prepare_only', False)
    prepare_only = prepare_switch or plan.get('separate_setup', False)
    installer_path = source / plan['installer']
    if original_installer is not None:
        original_plan, original_bytes = original_installer
        original_artifact = source / original_plan['artifact']
        if (original_plan['script'] != plan['script']
                or original_plan['installer'] != plan['installer']
                or original_plan['recipe_sha256'][plan['script']] != plan['recipe_sha256'][plan['script']]
                or hashlib.sha256(original_bytes).hexdigest() != original_plan['recipe_sha256'][plan['installer']]
                or original_artifact.exists() or _path_has_link_component(original_artifact)):
            raise ValueError('Özgün derleme tarifi veya çıktı yolu doğrulanamadı.')
    if prepare_only:
        if target_version is None:
            raise ValueError('Paketleme için uygulama sürümü gerekli.')
        if prepare_switch:
            command.append('-PackPilotPrepareOnly')
    version_method = 'source-fixed'
    if target_version is not None:
        if target_version != package_version or target_version != plan['version']:
            raise ValueError('Derleme betiği, kurucu ve teslim için hedef sürüm aynı olmalı.')
        param_name = plan.get('version_parameter', 'PackPilotTargetVersion')
        command.extend(('-' + param_name, target_version))
        version_method = '-' + param_name
    skip_installer_used = False
    if portable_only and plan.get('skip_installer_parameter'):
        command.append('-' + plan['skip_installer_parameter'])
        skip_installer_used = True
    skip_tests_used = False
    if preverified_tests and _supports_skip_tests(script_path):
        command.append('-SkipTests')
        skip_tests_used = True
        print('SOURCE_RECIPE_TESTS_REUSED=Önceki doğrulanmış kaynak testleri kullanılıyor; betiğin -SkipTests seçeneği etkin.', flush=True)
    elif preverified_tests:
        print('SOURCE_RECIPE_TESTS_MAY_REPEAT=Derleme betiği -SkipTests sunmuyor; testlerin tekrarı güvenle engellenemiyor.', flush=True)
    print('SOURCE_BUILD_SCRIPT_DETECTED=' + json.dumps({
        'script': plan['script'],
        'parameters': plan.get('script_parameters', []),
        'parser': plan.get('script_parser', 'static-parser'),
        'has_cmdlet_binding': bool(plan.get('has_cmdlet_binding', False)),
        'version_parameter': plan.get('version_parameter'),
        'skip_installer_parameter': plan.get('skip_installer_parameter'),
    }, ensure_ascii=False), flush=True)
    print('SOURCE_BUILD_SCRIPT_INVOCATION=' + json.dumps({
        'script': plan['script'],
        'version_method': version_method,
        'target_version': target_version,
        'skip_installer_used': skip_installer_used,
        'skip_tests_used': skip_tests_used,
    }, ensure_ascii=False), flush=True)
    try:
        build_env = {**env, 'PATH': str(Path(tools['Inno Setup']).parent) + os.pathsep + env.get('PATH', '')}
        if original_installer is not None:
            customized_bytes = installer_path.read_bytes()
            installer_path.write_bytes(original_bytes)
            build_env.update(original_plan['recipe_environment'])
        try:
            if not prepare_only or _needs_snapshot_git(script_path):
                _prepare_local_archive_snapshot(source, script_path)
            run(command, source, env=build_env, timeout=2400)
        finally:
            if original_installer is not None:
                if _path_has_link_component(installer_path):
                    raise ValueError('Kaynak betiği kurulum tarifini bağlantıyla değiştirdi.')
                installer_path.write_bytes(customized_bytes)
    except Exception as error:
        # Reconcile only an observed Inno success followed by a known obsolete
        # release-evidence path. Other compiler/script failures still fail.
        from subprocess import CalledProcessError
        if isinstance(error, CalledProcessError) and target_version is None and original_installer is None:
            from source_postbuild_bridge import reconcile_output_path_failure
            try:
                reconciliation = reconcile_output_path_failure(
                    source, plan, artifact, getattr(error, 'packpilot_lines', ()),
                    exit_code=error.returncode)
            except Exception as why:
                print('SOURCE_POSTBUILD_RECONCILIATION_REJECTED=' + str(why)[:240], flush=True)
            else:
                if recovery_dir is not None:
                    from common_job_workspace import validate as validate_job
                    from recovery_storage import write as write_record
                    safe_job, _ = validate_job(recovery_dir)
                    write_record(safe_job / 'source-build-reconciliation.json',
                                 reconciliation, exclusive=True)
                print('SOURCE_POSTBUILD_RECONCILED=' + json.dumps(reconciliation, ensure_ascii=False), flush=True)
                print('SOURCE_RECIPE_SETUP_VERIFIED=' + str(artifact), flush=True)
                return artifact
        # The source script may fail in a post-build action. Report the real
        # artifact, but never treat that failed recipe as a publishable success.
        if artifact.is_file() and not _path_has_link_component(artifact):
            try:
                verify_windows_pe(artifact)
            except (OSError, ValueError):
                print('SOURCE_RECIPE_SETUP_UNVERIFIED=Setup dosyası bulundu ancak PE doğrulaması geçmedi.', flush=True)
            else:
                print('SOURCE_RECIPE_SETUP_BUILT=Windows Setup doğrulandı; kaynak betiğinin sonraki adımı başarısız. ' 
                      'İşlem tamamlanmadı ve yayınlanabilir paket oluştuğu varsayılmıyor.', flush=True)
                print('SOURCE_RECIPE_POSTBUILD_FAILED=Setup üretiminden sonraki betik adımı başarısız.', flush=True)
                if recovery_dir is not None:
                    try:
                        saved = _preserve_failed_setup(artifact, Path(recovery_dir))
                    except (OSError, ValueError) as error:
                        print('SOURCE_RECIPE_SETUP_PRESERVE_FAILED=' + str(error)[:200], flush=True)
                    else:
                        print('SOURCE_RECIPE_SETUP_PRESERVED=' + str(saved) +
                              ' (yalnızca hata kanıtı; imzalı veya yayımlanabilir değil)', flush=True)
        raise
    if prepare_only or original_installer is not None or approved_setup is not None:
        replace_intermediate = not prepare_only and (original_installer is None or artifact == original_artifact)
        if _path_has_link_component(artifact) or (artifact.exists() and not replace_intermediate):
            raise ValueError('Hazırlık betiği kurucu üretmemeli. Kurucuyu PackPilot derler.')
        for relative, digest in plan['recipe_sha256'].items():
            path = source / relative
            if _path_has_link_component(path) or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise ValueError('Hazırlık sırasında onaylanan paket tarifi değişti: ' + relative)
        recipe_bytes = installer_path.read_bytes()
        if approved_setup is not None:
            from approved_setup import bind_identity
            recipe_bytes = bind_identity(recipe_bytes.decode('utf-8-sig'), approved_setup).encode('utf-8-sig')
        with tempfile.NamedTemporaryFile(dir=installer_path.parent, prefix='packpilot-', suffix='.iss',
                                         delete=False) as derived:
            derived.write(recipe_bytes)
        derived_path = Path(derived.name)
        derived_icon = derived_path.with_suffix('.ico')
        try:
            if not re.search(r'(?im)^SetupIconFile[ \t]*=', inno_settings(recipe_bytes.decode('utf-8-sig'))):
                application = installer_application(source, installer_path)
                if application is not None:
                    from inno_package_customization import _set_setup_key
                    from windows_icon import extract_executable_icon
                    if extract_executable_icon(application, derived_icon):
                        derived_path.write_text(_set_setup_key(recipe_bytes.decode('utf-8-sig'),
                                                              'SetupIconFile', derived_icon.name),
                                                encoding='utf-8-sig')
            if replace_intermediate and artifact.exists():
                verify_windows_pe(artifact)
                artifact.unlink()
            run([str(tools['Inno Setup']), str(derived_path)], source, env=env, timeout=2400)
        finally:
            derived_path.unlink(missing_ok=True)
            derived_icon.unlink(missing_ok=True)
    if _path_has_link_component(artifact) or not artifact.is_file():
        raise ValueError('Onaylanan Windows tarifi beklenen Setup dosyasını üretmedi.')
    verify_windows_pe(artifact)
    if target_version is not None or original_installer is not None:
        from source_postbuild_bridge import verify_setup_version_information
        verify_setup_version_information(artifact, plan)
    print('SOURCE_RECIPE_SETUP_VERIFIED=' + str(artifact), flush=True)
    return artifact
