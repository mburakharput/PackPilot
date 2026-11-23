"""Static Electron package declarations. No module evaluation or build authority."""
import json
import re

BUILDER_FILES = ('electron-builder.json', 'electron-builder.yml', 'electron-builder.yaml')
FORGE_FILES = ('forge.config.json', 'forge.config.js', 'forge.config.cjs', 'forge.config.mjs', 'forge.config.ts')
WINDOWS_TARGETS = {'nsis', 'nsis-web', 'portable', 'appx', 'msi', 'squirrel', 'zip', '7z', 'dir'}
FORGE_WINDOWS = {'squirrel': 'squirrel', 'wix': 'msi', 'msix': 'msix', 'appx': 'appx'}
_TOKEN = re.compile(
    r'''\s+|//[^\r\n]*|/\*[\s\S]*?\*/|"(?:[^"\\\r\n]|\\.)*"|'(?:[^'\\\r\n]|\\.)*'|'''
    r'''[A-Za-z_$][\w$]*|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[Ee][+-]?\d+)?|[{}\[\]:,]''')


def _literal_object(text):
    tokens = []
    position = 0
    while position < len(text):
        match = _TOKEN.match(text, position)
        if not match:
            raise ValueError('Dynamic configuration expression')
        token = match[0]
        position = match.end()
        if not (token.isspace() or token.startswith(('//', '/*'))):
            tokens.append(token)
    literal = []
    for index, token in enumerate(tokens):
        following = tokens[index + 1] if index + 1 < len(tokens) else ''
        if token.startswith("'"):
            body = token[1:-1].replace("\\'", "'")
            if '\\' in body:
                raise ValueError('Unsupported JavaScript string escape')
            token = json.dumps(body)
        elif following == ':' and re.fullmatch(r'[A-Za-z_$][\w$]*', token):
            token = json.dumps(token)
        elif token == ',' and following in ('}', ']') and literal and literal[-1] not in ('{', '[', ','):
            continue
        literal.append(token)
    return json.loads(' '.join(literal))


def config_object(filename, text):
    if isinstance(text, dict):
        return text
    if not isinstance(text, str) or len(text) > 128 * 1024:
        return {}
    try:
        if filename.endswith(('.yaml', '.yml')):
            import yaml

            class BoundedLoader(yaml.SafeLoader):
                depth = 0

                def compose_node(self, parent, index):
                    if self.depth >= 32 or self.check_event(yaml.AliasEvent):
                        raise ValueError('Unsupported YAML nesting or alias')
                    self.depth += 1
                    try:
                        return super().compose_node(parent, index)
                    finally:
                        self.depth -= 1

            try:
                value = yaml.load(text, Loader=BoundedLoader)
            except yaml.YAMLError:
                return {}
        else:
            if filename.endswith(('.js', '.cjs', '.mjs', '.ts', '.cts', '.mts')):
                wrapper = (r'(?:defineConfig\s*\(\s*(\{.*\})\s*\)|(\{.*\}))')
                helper_import = (r"""(?:import\s*\{\s*defineConfig\s*\}\s*from\s*(['"])(?:vite|@vue/cli-service)\1\s*;?\s*)?""")
                match = re.fullmatch(r'\s*' + helper_import + r'(?:module\.exports\s*=|export\s+default)\s*' + wrapper
                                     + r'\s*;?\s*', text, re.S)
                if not match:
                    return {}
                value = _literal_object(match[2] or match[3])
            elif filename in ('tsconfig.json', 'jsconfig.json', 'angular.json'):
                value = _literal_object(text)
            else:
                value = json.loads(text)
    except (ValueError, RecursionError, ImportError, OverflowError):
        return {}
    return value if isinstance(value, dict) else {}


def record_builder(config, source, add, icon):
    prefix = 'electron-builder.'
    for key in ('productName', 'appId'):
        if isinstance(config.get(key), str):
            add('architecture', 'desktop_' + key, config[key], source, prefix + key, 'declared')
    directories = config.get('directories')
    if isinstance(directories, dict) and isinstance(directories.get('output'), str):
        add('build', 'output_directory', directories['output'], source, prefix + 'directories.output', 'declared')
    for platform in ('win', 'mac', 'linux'):
        section = config.get(platform)
        if not isinstance(section, dict):
            continue
        add('build', 'target', {'win': 'Windows', 'mac': 'macOS', 'linux': 'Linux'}[platform], source, prefix + platform, 'declared')
        targets = section.get('target')
        for target in (targets[:16] if isinstance(targets, list) else [targets]):
            name = target.get('target') if isinstance(target, dict) else target
            if platform == 'win' and isinstance(name, str) and name in WINDOWS_TARGETS:
                add('installer', 'windows_artifact_target', name, source, prefix + 'win.target', 'declared')
        if platform == 'win':
            for key in ('sign', 'signAndEditExecutable', 'forceCodeSigning', 'signtoolOptions', 'signingHashAlgorithms', 'certificateSubjectName'):
                if key in section:
                    value = section[key]
                    if value is not None:
                        add('security', 'signing_option', key + ((' = ' + str(value).lower()) if isinstance(value, bool) else ''), source, prefix + 'win.' + key, 'declared')
    if config.get('forceCodeSigning') is True:
        add('security', 'signing_option', 'forceCodeSigning = true', source, prefix + 'forceCodeSigning', 'declared')
    for key in ('artifactName', 'executableName'):
        if isinstance(config.get(key), str):
            add('build', key, config[key], source, prefix + key, 'declared')
    for location, settings in (('', config), ('win.', config.get('win'))):
        if not isinstance(settings, dict):
            continue
        if location and isinstance(settings.get('artifactName'), str):
            add('build', 'artifactName', settings['artifactName'], source, prefix + location + 'artifactName', 'declared')
        publish = settings.get('publish')
        for entry in (publish[:12] if isinstance(publish, list) else [publish]):
            provider = entry.get('provider') if isinstance(entry, dict) else entry
            if isinstance(provider, str) and re.fullmatch(r'[a-z][a-z0-9-]{0,31}', provider):
                add('release', 'publish_provider', provider, source, prefix + location + 'publish', 'declared')
    icon(config, source)


def record_forge(config, source, add, icon):
    prefix = 'electron-forge.'
    packager = config.get('packagerConfig')
    if isinstance(packager, dict):
        for key, field in (('name', 'desktop_productName'), ('appBundleId', 'forge_bundle_id')):
            if isinstance(packager.get(key), str):
                add('architecture', field, packager[key], source, prefix + 'packagerConfig.' + key, 'declared')
        for key in ('windowsSign', 'osxSign', 'osxNotarize'):
            if key in packager and packager[key] is not None:
                add('security', 'signing_option', key, source, prefix + 'packagerConfig.' + key, 'declared')
        icon(packager, source)
    for key, group in (('makers', 'build'), ('publishers', 'release'), ('plugins', 'build')):
        entries = config.get(key)
        if not isinstance(entries, list):
            continue
        for entry in entries[:24]:
            name = entry.get('name') if isinstance(entry, dict) else entry
            if not isinstance(name, str) or not re.fullmatch(r'@?[\w./-]{1,100}', name):
                continue
            add(group, 'forge_' + key, name, source, prefix + key, 'declared')
            if key == 'makers' and name.startswith('@electron-forge/maker-'):
                target = FORGE_WINDOWS.get(name.removeprefix('@electron-forge/maker-'))
                platforms = entry.get('platforms') if isinstance(entry, dict) else None
                if target and (platforms is None or isinstance(platforms, list) and 'win32' in platforms):
                    add('installer', 'windows_artifact_target', target, source, prefix + 'makers', 'declared')
