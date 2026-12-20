"""Bounded declarative framework, toolchain and package-manager metadata."""
from pathlib import PurePosixPath
import re

from source_intelligence_electron import config_object

CONFIG_TECH = {'next': 'Next.js', 'vue': 'Vue', 'vite': 'Vite', 'webpack': 'Webpack'}
CONFIG_SUFFIXES = ('js', 'cjs', 'mjs', 'ts', 'cts', 'mts')
FRAMEWORK_CONFIGS = {f'{name}.config.{suffix}': technology
                     for name, technology in CONFIG_TECH.items() for suffix in CONFIG_SUFFIXES}
LOCK_MANAGERS = {'package-lock.json': 'npm', 'npm-shrinkwrap.json': 'npm',
                 'pnpm-lock.yaml': 'pnpm', 'yarn.lock': 'Yarn'}
EXTRA_FILES = set(FRAMEWORK_CONFIGS) | set(LOCK_MANAGERS) | {
    'angular.json', 'pnpm-workspace.yaml', 'tsconfig.json', 'jsconfig.json'}


def _object(value):
    return value if isinstance(value, dict) else {}


# Source configuration is untrusted. Only literal, reasonably sized public
# metadata is evidence; paths must never escape the selected component.
_PATH_KEYS = {'distDir', 'outputDir', 'assetsDir', 'root', 'publicDir', 'outDir',
              'rootDir', 'sourceRoot', 'outputPath', 'browser', 'main', 'tsConfig',
              'entry', 'path', 'filename', 'chunkFilename'}
_SAFE_PATH = re.compile(r'[A-Za-z0-9_./*?@+${}-]{1,180}')
_SAFE_LITERAL = re.compile(r'[A-Za-z0-9_./@:+^~*? -]{1,120}')


def _scalar(add, group, field, value, path, rule):
    if isinstance(value, bool):
        cleaned = str(value).lower()
    elif isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 10**9:
        cleaned = value
    elif isinstance(value, str):
        path_field = field.removeprefix('typescript_')
        if path_field in _PATH_KEYS:
            if (not _SAFE_PATH.fullmatch(value) or value.startswith(('/', '\\'))
                    or '..' in PurePosixPath(value).parts or '${' in value):
                return
        elif not _SAFE_LITERAL.fullmatch(value) or '://' in value:
            return
        cleaned = value
    else:
        return
    add(group, field, cleaned, path, rule, 'declared')


def _framework(config, path, label, add):
    prefix = {'Next.js': 'next', 'Vue': 'vue', 'Vite': 'vite', 'Webpack': 'webpack'}[label]
    add('build', 'system', label, path, prefix + '.config', 'declared')
    if label == 'Next.js':
        for key in ('output', 'distDir', 'basePath', 'trailingSlash', 'reactStrictMode'):
            _scalar(add, 'build', key, config.get(key), path, prefix + '.' + key)
        return
    if label == 'Vue':
        for key in ('outputDir', 'assetsDir', 'publicPath', 'productionSourceMap'):
            _scalar(add, 'build', key, config.get(key), path, prefix + '.' + key)
        return
    if label == 'Vite':
        for key in ('base', 'root', 'publicDir'):
            _scalar(add, 'structure', key, config.get(key), path, prefix + '.' + key)
        for key in ('outDir', 'assetsDir', 'target', 'sourcemap', 'minify', 'manifest'):
            _scalar(add, 'build', key, _object(config.get('build')).get(key), path, prefix + '.build.' + key)
        return
    for key in ('mode', 'target', 'entry'):
        _scalar(add, 'build', key, config.get(key), path, prefix + '.' + key)
    for key in ('path', 'filename', 'chunkFilename', 'publicPath'):
        _scalar(add, 'build', key, _object(config.get('output')).get(key), path, prefix + '.output.' + key)


def _angular(config, path, add):
    for name, project in list(_object(config.get('projects')).items())[:24]:
        if not isinstance(name, str) or not isinstance(project, dict):
            continue
        if not re.fullmatch(r'[A-Za-z0-9_.-]{1,80}', name):
            continue
        add('identity', 'angular_project', name, path, 'angular.projects', 'declared')
        for key in ('root', 'sourceRoot', 'projectType'):
            _scalar(add, 'structure', key, project.get(key), path, 'angular.projects.' + key)
        targets = _object(project.get('architect') or project.get('targets'))
        for name, group in (('build', 'build'), ('test', 'quality'), ('lint', 'quality'), ('serve', 'build')):
            target = _object(targets.get(name))
            _scalar(add, group, name + '_builder', target.get('builder'), path, 'angular.targets.' + name)
            for key in ('outputPath', 'browser', 'main', 'tsConfig'):
                value = _object(target.get('options')).get(key)
                if key == 'outputPath' and isinstance(value, dict):
                    value = value.get('base')
                _scalar(add, group, key, value, path, 'angular.targets.' + name + '.' + key)


def _lock(path, name, raw, add):
    manager = LOCK_MANAGERS[name].lower()
    rule = 'js-lock.' + manager
    if manager == 'yarn':
        if not isinstance(raw, str) or not re.search(r'(?m)^# yarn lockfile v1\s*$|^__metadata:\s*$', raw):
            return
        add('dependencies', 'lock_format', 'Yarn lockfile', path, rule, 'declared')
        if re.search(r'(?m)^# yarn lockfile v1\s*$', raw):
            add('dependencies', 'lockfile_version', '1', path, rule, 'declared')
        else:
            metadata = re.search(r'(?m)^__metadata:[ \t]*\r?\n(?:[ \t]+[^\r\n]*\r?\n)*?[ \t]+version:[ \t]*(\d+)\s*$', raw)
            if metadata:
                add('dependencies', 'lockfile_version', metadata[1], path, rule, 'declared')
        return
    doc = config_object(name, raw)
    version = doc.get('lockfileVersion')
    if (isinstance(version, int) and not isinstance(version, bool) or
            isinstance(version, str) and re.fullmatch(r'\d+(?:\.\d+)?', version)):
        add('dependencies', 'lockfile_version', version, path, rule, 'declared')
    for key in (('packages', 'dependencies') if manager == 'npm' else ('importers', 'packages', 'snapshots')):
        if isinstance(doc.get(key), dict):
            add('structure', 'lock_' + key + '_count', len(doc[key]), path, rule, 'declared')


def inspect_configuration(path, raw, add):
    name = PurePosixPath(path).name
    if name in LOCK_MANAGERS:
        _lock(path, name, raw, add)
        return
    config = config_object(name, raw)
    if not config:
        return
    if name in FRAMEWORK_CONFIGS:
        _framework(config, path, FRAMEWORK_CONFIGS[name], add)
    elif name == 'angular.json':
        _angular(config, path, add)
    elif name == 'pnpm-workspace.yaml':
        for key in ('packages', 'catalog', 'catalogs'):
            value = config.get(key)
            if isinstance(value, (dict, list)):
                add('structure', 'workspace_' + key + '_count', len(value), path, 'js-lock.pnpm.workspace', 'declared')
    elif name in ('tsconfig.json', 'jsconfig.json'):
        for key, value in _object(config.get('compilerOptions')).items():
            if key in ('target', 'module', 'moduleResolution', 'jsx', 'rootDir', 'outDir',
                       'strict', 'declaration', 'noEmit', 'allowJs', 'checkJs'):
                _scalar(add, 'build', 'typescript_' + key, value, path, 'typescript.compilerOptions.' + key)
        for key in ('references', 'include', 'exclude', 'files'):
            if isinstance(config.get(key), list):
                add('structure', 'typescript_project_' + key, len(config[key]), path, 'typescript.' + key, 'declared')
        if isinstance(config.get('extends'), (list, str)):
            add('structure', 'typescript_extends_declared', True, path, 'typescript.extends', 'declared')
