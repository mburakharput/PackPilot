"""Bounded, fail-closed customization of an approved source-owned Inno recipe.

Only a private, copied source workspace may be passed. Never edit user source.
"""
import json
import re
import shutil
from pathlib import Path

from local_source_prepare import _path_has_link_component
from package_customization_rules import DEFAULTS
from source_windows_recipe import discover, inno_settings, _literal_defines


def _set_key(content, key, value):
    pattern = rf'(?im)^({re.escape(key)}\s*=\s*)[^;\r\n]+'
    content, count = re.subn(pattern, lambda m: m[1] + value, content, count=1)
    if count != 1:
        raise ValueError(f'Inno Setup {key} alanı bulunmadı; özelleştirme yapılamaz.')
    return content


def _section(content, name):
    match = re.search(r'(?ims)^(\[' + re.escape(name) + r'\]\s*\r?\n)(.*?)(?=^\[|\Z)', content)
    if not match:
        raise ValueError(f'Inno Setup [{name}] bölümü eksik.')
    return match


def _set_setup_key(content, key, value):
    setup = _section(content, 'Setup')
    body = setup[2]
    if re.search(rf'(?im)^{re.escape(key)}[ \t]*=', body):
        body = _set_key(body, key, value)
    else:
        body = f'{key}={value}\n' + body
    return content[:setup.start(2)] + body + content[setup.end(2):]


def _rewrite_ungated_shortcut(content, key, enabled):
    icons = _section(content, 'Icons')
    lines = icons[2].splitlines(keepends=True)
    location = ('autodesktop|commondesktop|userdesktop' if key == 'desktopicon' else
                'group|autoprograms|commonprograms|userprograms')
    matches = [index for index, line in enumerate(lines)
               if re.match(rf'(?i)^[ \t]*Name:[ \t]*"\{{(?:{location})\}}\\', line)
               and not re.search(r'(?i)\b(?:Tasks|Check|Components):', line)]
    if len(matches) != 1:
        raise ValueError(f'Inno Setup {key} kısayolu tekil olarak tanımlanmamış.')
    if not enabled:
        lines.pop(matches[0])
    return content[:icons.start(2)] + ''.join(lines) + content[icons.end(2):]


def _rewrite_task(content, key, enabled):
    if not re.search(r'(?im)^\[Tasks\][ \t]*$', content):
        return _rewrite_ungated_shortcut(content, key, enabled)
    match = _section(content, 'Tasks')
    lines = match[2].splitlines(keepends=True)
    hits = [i for i, line in enumerate(lines) if re.search(rf'(?i)\bName:\s*"?{key}"?(?:\s*;|\s*$)', line)]
    if not hits:
        return _rewrite_ungated_shortcut(content, key, enabled)
    if len(hits) != 1:
        raise ValueError(f'Inno Setup {key} kısayol görevi açıkça tanımlanmamış.')
    i = hits[0]
    if enabled:
        lines[i] = re.sub(r'(?i)(;[ \t]*Flags:[ \t]*)unchecked\b[ \t]*', r'\1', lines[i])
        lines[i] = re.sub(r'(?i);[ \t]*Flags:[ \t]*(?=\r?\n?$)', '', lines[i])
    else:
        # Opt-out: remove shortcut creation rule rather than depending on prior
        # task selections from an earlier installation.
        icons = _section(content, 'Icons')
        icon_lines = icons[2].splitlines(keepends=True)
        affected = [j for j, line in enumerate(icon_lines) if re.search(rf'(?i)\bTasks:\s*{key}\b', line)]
        if len(affected) != 1:
            raise ValueError(f'Inno Setup {key} kısayol satırı açıkça tanımlanmamış.')
        icon_lines.pop(affected[0])
        content = content[:icons.start(2)] + ''.join(icon_lines) + content[icons.end(2):]
        match = _section(content, 'Tasks')
        lines = match[2].splitlines(keepends=True)
        hits = [j for j, line in enumerate(lines) if re.search(rf'(?i)\bName:\s*"?{key}"?(?:\s*;|\s*$)', line)]
        lines.pop(hits[0])
    return content[:match.start(2)] + ''.join(lines) + content[match.end(2):]


def _rewrite_language(content, language):
    aliases, messages = {
        'tr': ('tr|turkish', r'compiler:Languages\Turkish.isl'),
        'en': ('en|english', 'compiler:Default.isl'),
    }[language]
    selected = f'Name: "{language}"; MessagesFile: "{messages}"\n'
    if re.search(r'(?im)^\[Languages\][ \t]*$', content):
        section = _section(content, 'Languages')
        lines = section[2].splitlines(keepends=True)
        rows = [line for line in lines if re.match(rf'(?i)^[ \t]*Name:[ \t]*"(?:{aliases})"', line)]
        if len(rows) > 1 or any(line.lstrip().startswith('#') for line in lines):
            raise ValueError('Kurulum dili dinamik veya birden çok kez tanımlı.')
        if rows:
            selected = rows[0].rstrip('\r\n') + '\n'
        removed = {match[1].casefold() for line in lines if line not in rows
                   if (match := re.match(r'(?i)^[ \t]*Name:[ \t]*"([^"]+)"', line))}
        content = content[:section.start(2)] + selected + '\n' + content[section.end(2):]
        for section_name in ('Messages', 'CustomMessages'):
            if removed and re.search(rf'(?im)^\[{section_name}\][ \t]*$', content):
                messages = _section(content, section_name)
                active = [line for line in messages[2].splitlines(keepends=True)
                          if not ((qualifier := re.match(r'^[ \t]*([\w-]+)\.', line))
                                  and qualifier[1].casefold() in removed)]
                content = content[:messages.start(2)] + ''.join(active) + content[messages.end(2):]
    else:
        content += '\n[Languages]\n' + selected
    content = _set_setup_key(content, 'UsePreviousLanguage', 'no')
    content = _set_setup_key(content, 'ShowLanguageDialog', 'no')
    return content


def _rewrite_launch(content, enabled):
    match = _section(content, 'Run')
    lines = match[2].splitlines(keepends=True)
    hits = [i for i, line in enumerate(lines) if re.search(r'(?i)\bFlags:\s*.*\bpostinstall\b', line)]
    if len(hits) != 1:
        raise ValueError('Inno Setup sonunda çalıştırma satırı güvenle belirlenemedi.')
    if not enabled:
        lines.pop(hits[0])
    else:
        lines[hits[0]] = re.sub(r'(?i)\bunchecked\b', '', lines[hits[0]])
    return content[:match.start(2)] + ''.join(lines) + content[match.end(2):]


def apply(source, plan, preferences, environment, *, retarget_output=True):
    """Return a re-discovered plan and environment; prove every selected override."""
    from package_customization_rules import validate_settings
    errors = validate_settings(preferences, adapter='inno')
    if errors:
        raise ValueError('Paket ayarları uygulanamıyor: ' + '; '.join(errors))
    source = Path(source).resolve()
    path = source / plan['installer']
    if _path_has_link_component(path) or not path.is_file():
        raise ValueError('Özelleştirme tarifi güvenli değil.')
    content = path.read_text(encoding='utf-8-sig')
    env = dict(environment)
    changed = {}
    values = {k: preferences.get(k, v) for k, v in DEFAULTS.items()}
    if values['setup_name']:
        basename = safe_setup_basename(values['setup_name'], plan['name'], plan['version'])
        setup = inno_settings(content)
        raw = re.search(r'(?im)^OutputBaseFilename\s*=\s*([^;\r\n]+)', setup)
        definitions, origins = _literal_defines(content, env)
        macro = re.fullmatch(r'\{#([A-Za-z_][A-Za-z0-9_]*)\}', raw[1].strip()) if raw else None
        env_name = origins.get(macro[1]) if macro else None
        if env_name:
            env[env_name] = basename
        else:
            # retarget_release materializes the basename as a literal so the
            # PowerShell recipe cannot override it with a stale GetEnv value.
            # Keep any existing version-bound output parameter in sync too.
            previous_basename = Path(plan['artifact']).stem
            for key, value in (plan.get('release_version_overrides') or {}).items():
                if key in env and env[key] == previous_basename:
                    env[key] = basename
        content = _set_key(content, 'OutputBaseFilename', basename)
        changed['setup_name'] = basename + '.exe'
    if values['installation'] != 'default':
        raw = re.search(r'(?im)^AppName\s*=\s*([^;\r\n]+)', inno_settings(content))
        if not raw:
            raise ValueError('Inno Setup AppName tanımlı değil.')
        root = '{autopf}' if values['installation'] == 'program-files' else '{localappdata}'
        content = _set_key(content, 'DefaultDirName', root + '\\' + ('{#AppName}' if raw[1].strip() == '{#AppName}' else plan['name']))
        scope = 'admin' if values['installation'] == 'program-files' else 'lowest'
        content = _set_setup_key(content, 'PrivilegesRequired', scope)
        changed['installation'] = values['installation']
    if values['setup_language'] != 'recipe':
        content = _rewrite_language(content, values['setup_language'])
        changed['setup_language'] = values['setup_language']
    if values['compression'] != 'recipe':
        content = _set_key(content, 'Compression', values['compression'])
        changed['compression'] = values['compression']
    if values['icon']:
        icon = Path(values['icon']).expanduser()
        if _path_has_link_component(icon) or not icon.is_file() or icon.suffix.lower() != '.ico' or icon.stat().st_size > 1024 * 1024:
            raise ValueError('Kurulum simgesi mevcut, bağlantısız, 1 MB altında ICO dosyası olmalı.')
        target = path.parent / 'packpilot-custom-setup.ico'
        if target.exists() or target.is_symlink():
            raise ValueError('Özel kurulum simgesinin hedef yolu zaten mevcut.')
        # .ico is copied only into the private source work tree.
        shutil.copyfile(icon, target)
        content = _set_setup_key(content, 'SetupIconFile', target.name)
        changed['icon'] = target.name
    for field, task in (('desktop_shortcut','desktopicon'), ('start_shortcut','startmenuicon')):
        if values[field] != 'recipe':
            content = _rewrite_task(content, task, values[field] == 'yes')
            changed[field] = values[field]
    if any(values[k] != 'recipe' for k in ('desktop_shortcut','start_shortcut')):
        # A prior installation must not silently override the new explicit defaults.
        content = _set_setup_key(content, 'UsePreviousTasks', 'no')
    if values['launch_after_install'] != 'recipe':
        content = _rewrite_launch(content, values['launch_after_install'] == 'yes')
        changed['launch_after_install'] = values['launch_after_install']
    if content != path.read_text(encoding='utf-8-sig'):
        path.write_text(content, encoding='utf-8')
    refreshed = discover(source, environment=env)
    if refreshed['version'] != plan['version'] or refreshed['app_id'] != plan['app_id']:
        raise ValueError('Paket özelleştirmesi uygulama kimliğini veya sürümünü değiştirdi.')
    for key in ('installation', 'compression', 'icon'):
        if key in changed:
            setup = inno_settings(content)
            field = {'installation':'DefaultDirName', 'compression':'Compression', 'icon':'SetupIconFile'}[key]
            if not re.search(rf'(?im)^{field}\s*=', setup):
                raise ValueError('Özelleştirme doğrulaması başarısız: ' + key)
    if plan.get('source_artifact'):
        refreshed['source_artifact'] = plan['source_artifact']
    refreshed['release_target_version'] = plan.get('release_target_version', plan['version'])
    if retarget_output and refreshed['artifact'] != plan['artifact']:
        from source_windows_recipe import retarget_script_output
        refreshed = retarget_script_output(source, refreshed, plan['artifact'])
    print('PACKAGE_CUSTOMIZATION_APPLIED=' + json.dumps(changed, ensure_ascii=False), flush=True)
    return refreshed, env


def rewrite_generated_template(content, settings):
    """Adapt PackPilot's own well-known setup template, prior to ISCC.

    A missing/changed template feature is an explicit failure, not an ignored
    preference. Source-owned recipes use the separate conservative apply().
    """
    from package_customization_rules import validate_settings
    errors = validate_settings(settings, adapter='inno')
    if errors:
        raise ValueError('Kurulum özelleştirmesi uygulanamadı: ' + '; '.join(errors))
    changes={}
    values={**DEFAULTS, **settings}
    if values['installation'] != 'default':
        root = '{autopf}' if values['installation']=='program-files' else '{localappdata}'
        content = _set_key(content, 'DefaultDirName', root + r'\{#AppName}')
        changes['installation']=values['installation']
    if values['setup_language'] != 'recipe':
        content = _rewrite_language(content, values['setup_language'])
        changes['setup_language'] = values['setup_language']
    if values['compression'] != 'recipe':
        content = _set_key(content, 'Compression', values['compression'])
        changes['compression']=values['compression']
    for field, task in (('desktop_shortcut','desktopicon'),('start_shortcut','startmenuicon')):
        if values[field] != 'recipe':
            content = _rewrite_task(content,task,values[field]=='yes')
            changes[field]=values[field]
    if any(values[k] != 'recipe' for k in ('desktop_shortcut','start_shortcut')):
        # A prior installation must not silently override the new explicit defaults.
        if re.search(r'(?im)^UsePreviousTasks\s*=', inno_settings(content)):
            content = _set_key(content, 'UsePreviousTasks', 'no')
    if values['launch_after_install'] != 'recipe':
        content=_rewrite_launch(content, values['launch_after_install']=='yes')
        changes['launch_after_install']=values['launch_after_install']
    return content,changes


def safe_setup_basename(pattern, name, version, architecture=None):
    """Expand installer name placeholders without guessing the payload bitness."""
    if not pattern:
        return None
    bit = {'x86': '32bit', 'x64': '64bit', 'arm64': '64bit'}.get(architecture, 'any')
    safe_name = re.sub(r'[^\w.-]+', '-', name).strip('.-')
    filename = pattern.replace('{version}', version).replace('{name}', safe_name).replace('{bit}', bit)
    filename=filename[:-4] if filename.lower().endswith('.exe') else filename
    from generic_exe import is_reserved
    if not re.fullmatch(r'[\w.-]{1,100}',filename) or filename.startswith('.') or filename.endswith('.') or is_reserved(filename + '.exe'):
        raise ValueError('Özel Setup adı güvenli değil. Boşluksuz bir dosya adı seçin.')
    return filename
