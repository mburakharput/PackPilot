"""Static game-engine project metadata. No engine, script or plugin is executed."""
import configparser
import json
from pathlib import PurePosixPath
import re

from source_intelligence_electron import _literal_object, config_object

MAX_PROJECTS = 80
GAME_NAMES = {'project.godot', 'export_presets.cfg', 'DefaultGame.ini',
              'ProjectSettings.asset', 'ProjectVersion.txt', 'manifest.json', 'packages-lock.json',
              'options_windows.yy'}


def game_manifest(path):
    name = PurePosixPath(path).name
    return (name in GAME_NAMES and (name != 'manifest.json' or path.endswith('Packages/manifest.json'))
            or path.lower().endswith(('.uproject', '.yyp')))


def _object(raw):
    if isinstance(raw, dict):
        return raw
    if not isinstance(raw, str) or len(raw) > 128 * 1024:
        return {}
    try:
        value = _literal_object(raw)
    except (ValueError, RecursionError, OverflowError):
        return {}
    return value if isinstance(value, dict) else {}


def _ini(raw):
    parser = configparser.ConfigParser(interpolation=None, strict=True)
    parser.optionxform = str
    if not isinstance(raw, str) or len(raw) > 128 * 1024:
        return parser
    # Godot has global format declarations before the first section.
    section = raw.find('[')
    try:
        if section >= 0:
            parser.read_string(raw[section:])
    except configparser.Error:
        return configparser.ConfigParser(interpolation=None)
    return parser


def _value(value):
    if not isinstance(value, str):
        return ''
    value = value.strip()
    if value.startswith('"'):
        try:
            value = json.loads(value)
        except ValueError:
            return ''
    if not isinstance(value, str) or any(token in value for token in ('${', '$(', '\x00')):
        return ''
    return value


def _emit(add, group, field, value, source, rule, confidence='declared'):
    value = _value(value)
    if value:
        add(group, field, value, source, rule, confidence)


def _path(base, value, files):
    value = _value(value).removeprefix('res://').replace('\\', '/')
    relative = PurePosixPath(value)
    if (not value or ':' in value or relative.is_absolute() or '..' in relative.parts):
        return ''
    target = (base / relative).as_posix()
    return target if target in files else ''


def _godot(path, files, get, add):
    document = _ini(get(path))
    if not document.has_section('application'):
        return
    add('architecture', 'framework', 'Godot', path, 'godot.project', 'declared')
    options = document['application']
    for key, field in (('config/name', 'declared_name'), ('config/version', 'declared_version'),
                       ('config/description', 'declared_description')):
        value = options.get(key, '').strip()
        if value.startswith('"'):
            _emit(add, 'architecture', field, value, path, 'godot.application.' + key)
    base = PurePosixPath(path).parent
    for key, group, field in (('config/icon', 'visuals', 'declared_icon'),
                              ('run/main_scene', 'architecture', 'entry')):
        target = _path(base, options.get(key), files)
        if target:
            add(group, field, target, path, 'godot.application.' + key, 'declared')
    presets = (base / 'export_presets.cfg').as_posix()
    if presets not in files:
        return
    exports = _ini(get(presets))
    for section in exports.sections()[:64]:
        if not re.fullmatch(r'preset\.\d+', section):
            continue
        options = exports[section]
        platform = _value(options.get('platform', ''))
        if not platform:
            continue
        _emit(add, 'build', 'platform', platform, presets, 'godot.export.platform')
        _emit(add, 'build', 'export_path', options.get('export_path'), presets, 'godot.export.path')
        if platform == 'Windows Desktop':
            add('build', 'windows_output_declared', True, presets, 'godot.export.windows', 'declared')
        settings = exports[section + '.options'] if exports.has_section(section + '.options') else {}
        if settings.get('codesign/enable') in ('true', 'false'):
            add('security', 'codesign_enabled', settings['codesign/enable'], presets, 'godot.export.codesign', 'declared')


def _unreal(path, files, get, add):
    document = _object(get(path))
    if not document or type(document.get('FileVersion')) is not int:
        return
    add('architecture', 'framework', 'Unreal Engine', path, 'unreal.project', 'declared')
    for key in ('EngineAssociation', 'Category', 'Description'):
        _emit(add, 'architecture', key, document.get(key), path, 'unreal.project.' + key)
    for key in ('Modules', 'Plugins'):
        records = document.get(key)
        if not isinstance(records, list):
            continue
        for record in records[:64]:
            if isinstance(record, dict):
                _emit(add, 'dependencies', key, record.get('Name'), path, 'unreal.project.' + key)
    config = (PurePosixPath(path).parent / 'Config/DefaultGame.ini').as_posix()
    if config not in files:
        return
    settings = _ini(get(config))
    section = '/Script/EngineSettings.GeneralProjectSettings'
    if not settings.has_section(section):
        return
    for key, field in (('ProjectName', 'declared_name'), ('ProjectVersion', 'declared_version'),
                       ('CompanyName', 'declared_publisher'), ('ProjectID', 'application_id'),
                       ('Description', 'declared_description')):
        _emit(add, 'architecture', field, settings[section].get(key), config, 'unreal.settings.' + key)


def _unity(path, files, get, add):
    raw = get(path)
    if not isinstance(raw, str):
        return
    # Only strip the fixed Unity YAML envelope; custom tags remain rejected.
    content = re.sub(r'(?m)^(?:%YAML 1\.1|%TAG !u! tag:unity3d.com,2011:|--- !u!129 &1)\s*\r?\n', '', raw)
    document = config_object('settings.yaml', content)
    player = document.get('PlayerSettings')
    if not isinstance(player, dict):
        return
    add('architecture', 'framework', 'Unity', path, 'unity.player-settings', 'declared')
    for key, field in (('productName', 'declared_name'), ('companyName', 'declared_publisher'),
                       ('bundleVersion', 'declared_version')):
        _emit(add, 'architecture', field, player.get(key), path, 'unity.player.' + key)
    identities = player.get('applicationIdentifier')
    if isinstance(identities, dict):
        for platform, app_id in list(identities.items())[:16]:
            _emit(add, 'architecture', 'platform_application_id', app_id, path, 'unity.identifier.' + str(platform))
    if 'm_BuildTargetIcons' in player or 'm_BuildTargetPlatformIcons' in player:
        add('visuals', 'icon_reference_declared', True, path, 'unity.icon-references', 'declared')
    base = PurePosixPath(path).parent.parent
    version = (base / 'ProjectSettings/ProjectVersion.txt').as_posix()
    text = get(version) if version in files else None
    if isinstance(text, str):
        match = re.search(r'(?m)^m_EditorVersion:\s*([A-Za-z0-9.]+)\s*$', text)
        if match:
            add('dependencies', 'editor_version', match[1], version, 'unity.editor-version', 'declared')
    packages = (base / 'Packages/manifest.json').as_posix()
    manifest = _object(get(packages)) if packages in files else {}
    dependencies = manifest.get('dependencies')
    if isinstance(dependencies, dict):
        for package, version in list(dependencies.items())[:100]:
            if (isinstance(package, str) and re.fullmatch(r'[A-Za-z0-9_.-]{1,100}', package)
                    and isinstance(version, str) and re.fullmatch(r'[0-9][A-Za-z0-9._+-]{0,79}', version)):
                add('dependencies', 'package', package + '@' + version, packages, 'unity.packages', 'declared')
                if package == 'com.unity.test-framework':
                    add('quality', 'tool', package, packages, 'unity.test-framework', 'declared')


def _gamemaker(path, files, get, add):
    document = _object(get(path))
    if document.get('resourceType') != 'GMProject' and '$GMProject' not in document:
        return
    add('architecture', 'framework', 'GameMaker', path, 'gamemaker.project', 'declared')
    _emit(add, 'architecture', 'technical_project_name', document.get('%Name') or document.get('name'),
          path, 'gamemaker.project.name')
    _emit(add, 'dependencies', 'editor_version', (document.get('MetaData') or {}).get('IDEVersion')
          if isinstance(document.get('MetaData'), dict) else None, path, 'gamemaker.editor-version')
    options = (PurePosixPath(path).parent / 'options/windows/options_windows.yy').as_posix()
    config = _object(get(options)) if options in files else {}
    if config.get('resourceType') != 'GMWindowsOptions' and '$GMWindowsOptions' not in config and config.get('modelName') != 'GMWindowsOptions':
        return
    for key, field in (('option_windows_display_name', 'declared_name'),
                       ('option_windows_company_info', 'declared_publisher'),
                       ('option_windows_version', 'declared_version')):
        value = config.get(key)
        if isinstance(value, dict) and key.endswith('version'):
            segments = [value.get(part) for part in ('major', 'minor', 'revision', 'build')]
            value = '.'.join(str(part) for part in segments) if all(type(part) is int and part >= 0 for part in segments) else ''
        _emit(add, 'architecture', field, value, options, 'gamemaker.windows.' + key)
    _emit(add, 'build', 'executable_name', config.get('option_windows_executable_name'), options, 'gamemaker.windows.executable')
    target = _path(PurePosixPath(path).parent, config.get('option_windows_icon'), files)
    if target:
        add('visuals', 'declared_icon', target, options, 'gamemaker.windows.icon', 'declared')


def inspect_games(files, get, add):
    candidates = [path for path in sorted(files) if PurePosixPath(path).name == 'project.godot'
                  or path.endswith(('.uproject', '.yyp', '/ProjectSettings/ProjectSettings.asset'))
                  or path == 'ProjectSettings/ProjectSettings.asset']
    for path in candidates[:MAX_PROJECTS]:
        if PurePosixPath(path).name == 'project.godot':
            _godot(path, files, get, add)
        elif path.endswith('.uproject'):
            _unreal(path, files, get, add)
        elif path.endswith('.yyp'):
            _gamemaker(path, files, get, add)
        else:
            _unity(path, files, get, add)


def profile_hints(snapshot):
    """Project form hints from an unambiguous game-engine identity snapshot."""
    if snapshot.get('ambiguous_name'):
        return {}
    groups = snapshot.get('capabilities', {}).get('groups', {})
    engine_claims = [claim for claim in groups.get('architecture', [])
                     if claim['field'] == 'framework'
                     and claim['rule'].startswith(('godot.', 'unity.', 'unreal.', 'gamemaker.'))]
    engines = {claim['value'] for claim in engine_claims}
    if len(engines) != 1:
        return {}
    result = {'technology': next(iter(engines))}
    identity = snapshot.get('identity', {})
    provenance = snapshot.get('provenance', {})
    for field in ('name', 'version', 'publisher', 'app_id'):
        if provenance.get(field, {}).get('rule', '').startswith(('godot.', 'unity.', 'unreal.', 'gamemaker.')):
            result[field] = identity[field]
    for group, field, target in (('visuals', 'declared_icon', 'icon'), ('architecture', 'entry', 'entry')):
        claims = {claim['value'] for claim in groups.get(group, [])
                  if claim['field'] == field and claim['rule'].startswith(('godot.', 'unity.', 'gamemaker.'))}
        if len(claims) == 1:
            result[target] = next(iter(claims))
    return result
