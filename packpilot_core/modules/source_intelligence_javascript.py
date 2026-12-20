"""JavaScript/TypeScript ecosystem evidence, without installing or running packages.

Each observation includes its source and rule. This module is deliberately not a
build runner, command selector, or authority for publication.
"""
from __future__ import annotations

from pathlib import PurePosixPath
import json
import re
from source_intelligence_electron import BUILDER_FILES, FORGE_FILES, config_object, record_builder, record_forge
from source_intelligence_js_config import EXTRA_FILES, FRAMEWORK_CONFIGS, LOCK_MANAGERS, inspect_configuration

MAX_PACKAGES = 80
MAX_DEPENDENCIES = 120
MAX_MANIFEST = 128 * 1024

FRAMEWORKS = {
    'electron': 'Electron', 'next': 'Next.js', 'react': 'React', 'react-dom': 'React',
    'vue': 'Vue', '@angular/core': 'Angular', 'vite': 'Vite',
    'nuxt': 'Nuxt', '@sveltejs/kit': 'SvelteKit', 'svelte': 'Svelte',
    'astro': 'Astro', 'remix': 'Remix', '@remix-run/react': 'Remix',
    'express': 'Express', 'fastify': 'Fastify', 'nestjs': 'NestJS',
    '@nestjs/core': 'NestJS', 'electron-vite': 'Electron Vite',
    'tauri': 'Tauri JS', '@tauri-apps/api': 'Tauri JS',
    '@capacitor/core': 'Capacitor', 'react-native': 'React Native',
    'expo': 'Expo', '@wailsio/runtime': 'Wails JS',
}
TEST_TOOLS = {'jest': 'Jest', 'vitest': 'Vitest', '@playwright/test': 'Playwright',
              'cypress': 'Cypress', 'mocha': 'Mocha', 'ava': 'AVA',
              'eslint': 'ESLint', 'typescript': 'TypeScript', 'prettier': 'Prettier'}
BUILD_TOOLS = {'electron-builder': 'Electron Builder', 'electron-forge': 'Electron Forge',
               '@electron-forge/cli': 'Electron Forge', 'vite': 'Vite',
               'webpack': 'Webpack', 'rollup': 'Rollup', 'esbuild': 'esbuild',
               'parcel': 'Parcel', 'tsup': 'tsup', 'pkg': 'pkg', 'nexe': 'nexe'}
WORKSPACE_MARKERS = {'pnpm-workspace.yaml', 'lerna.json', 'nx.json', 'turbo.json',
                     'rush.json', 'bun.lock', 'bun.lockb', 'yarn.lock',
                     'package-lock.json', 'pnpm-lock.yaml'}
CONFIG_FILES = {
    'tsconfig.json': ('architecture', 'language_configuration', 'TypeScript'),
    'jsconfig.json': ('architecture', 'language_configuration', 'JavaScript'),
    'angular.json': ('architecture', 'framework', 'Angular'),
    'next.config.js': ('architecture', 'framework', 'Next.js'),
    'next.config.mjs': ('architecture', 'framework', 'Next.js'),
    'next.config.ts': ('architecture', 'framework', 'Next.js'),
    'nuxt.config.ts': ('architecture', 'framework', 'Nuxt'),
    'vite.config.ts': ('build', 'system', 'Vite'),
    'vite.config.js': ('build', 'system', 'Vite'),
    'electron-builder.yml': ('build', 'system', 'Electron Builder'),
    'electron-builder.yaml': ('build', 'system', 'Electron Builder'),
    'electron-builder.json': ('build', 'system', 'Electron Builder'),
    'forge.config.js': ('build', 'system', 'Electron Forge'),
    'forge.config.ts': ('build', 'system', 'Electron Forge'),
    'webpack.config.js': ('build', 'system', 'Webpack'),
    'webpack.config.ts': ('build', 'system', 'Webpack'),
    'vue.config.js': ('architecture', 'framework', 'Vue'),
    'vitest.config.ts': ('quality', 'system', 'Vitest'),
    'jest.config.js': ('quality', 'system', 'Jest'),
    'playwright.config.ts': ('quality', 'system', 'Playwright'),
    'cypress.config.ts': ('quality', 'system', 'Cypress'),
    'eslint.config.js': ('quality', 'system', 'ESLint'),
}


def _dict(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and len(value) <= MAX_MANIFEST:
        try:
            decoded = json.loads(value)
        except (ValueError, TypeError):
            return {}
        return decoded if isinstance(decoded, dict) else {}
    return {}


def _safe_relative(base, icon, files):
    if not isinstance(icon, str) or not icon or '\\' in icon or ':' in icon or '\x00' in icon:
        return None
    relative = PurePosixPath(icon)
    if relative.is_absolute() or '..' in relative.parts:
        return None
    path = str(PurePosixPath(base, icon)) if base else icon
    return path if path in files else None


def _declared_icon(build, path, base, files, add):
    if not isinstance(build, dict):
        return
    win = build.get('win')
    candidates = []
    if isinstance(win, dict):
        candidates.append(('win.icon', win.get('icon')))
    candidates.append(('icon', build.get('icon')))
    for rule, value in candidates:
        target = _safe_relative(base, value, files)
        if target and target.lower().endswith(('.ico', '.png', '.icns', '.svg')):
            add('visuals', 'desktop_icon', target, path, 'electron-' + rule, 'declared')


def inspect_javascript(files, get, add):
    """Append bounded, sourced evidence from any root/nested JS workspace."""
    packages = sorted(p for p in files if PurePosixPath(p).name == 'package.json')[:MAX_PACKAGES]
    for path in packages:
        pkg = _dict(get(path))
        if not pkg:
            continue
        from source_intelligence_node_package import inspect_node_package
        inspect_node_package(pkg, path, add)
        base = str(PurePosixPath(path).parent)
        if base == '.':
            base = ''
        add('architecture', 'technology', 'Node.js', path, 'package-manifest')
        author = pkg.get('author')
        if isinstance(author, dict):
            author = author.get('name')
        if isinstance(author, str):
            add('architecture', 'package_author', author, path, 'package.author', 'declared')
        for key in ('name', 'version', 'description', 'license', 'type', 'packageManager'):
            value = pkg.get(key)
            if isinstance(value, str):
                add('architecture', 'package_' + key, value, path, 'package.' + key, 'declared')
        if isinstance(pkg.get('engines'), dict):
            for engine, version in list(pkg['engines'].items())[:12]:
                if (isinstance(engine, str) and re.fullmatch(r'[A-Za-z0-9_.-]{1,40}', engine)
                        and isinstance(version, str) and re.fullmatch(r'[A-Za-z0-9.*+^~<>=| ,!-]{1,100}', version)):
                    add('dependencies', 'runtime_engine', engine + '@' + version, path,
                        'package.engines', 'declared')
        if isinstance(pkg.get('workspaces'), (list, dict)):
            add('structure', 'workspace', path, path, 'package.workspaces', 'declared')
        if isinstance(pkg.get('bin'), (str, dict)):
            add('architecture', 'entry', 'cli', path, 'package.bin', 'declared')
        from source_intelligence_node_package import _path
        if _path(pkg.get('main')):
            add('architecture', 'entry', pkg['main'], path, 'package.main', 'declared')
        if isinstance(pkg.get('exports'), (str, dict)):
            add('architecture', 'entry', 'package exports', path, 'package.exports', 'declared')
        for section in ('dependencies', 'devDependencies', 'peerDependencies', 'optionalDependencies'):
            dependencies = pkg.get(section)
            if not isinstance(dependencies, dict):
                continue
            for dep, ver in list(sorted(dependencies.items()))[:MAX_DEPENDENCIES]:
                if not isinstance(dep, str) or not isinstance(ver, str):
                    continue
                version = ver if re.fullmatch(r'[A-Za-z0-9.*+^~<>=| -]{1,100}', ver) else '[external declaration]'
                add('dependencies', section, dep + '@' + version, path, 'package.' + section, 'declared')
                if dep in FRAMEWORKS:
                    add('architecture', 'framework', FRAMEWORKS[dep], path,
                        'package.' + section, 'declared')
                if dep in TEST_TOOLS:
                    add('quality', 'tool', TEST_TOOLS[dep], path,
                        'package.' + section, 'declared')
                if dep in BUILD_TOOLS:
                    add('build', 'system', BUILD_TOOLS[dep], path,
                        'package.' + section, 'declared')
        scripts = pkg.get('scripts')
        if isinstance(scripts, dict):
            for key in ('test', 'lint', 'typecheck', 'type-check', 'check', 'build', 'package', 'dist'):
                if isinstance(scripts.get(key), str):
                    group = 'quality' if key in ('test', 'lint', 'typecheck', 'type-check', 'check') else 'build'
                    # Record the script's *name* only, not an executable command.
                    add(group, 'script', key, path, 'package.scripts', 'declared')
                    if key in ('test', 'lint', 'typecheck') and not base:
                        # Compatibility with existing reports. Not execution permission.
                        add(group, key, 'npm run ' + key, path, 'package-script', 'declared')
        build = pkg.get('build')
        _declared_icon(build, path, base, files, add)
        if isinstance(build, dict):
            for key in ('productName', 'appId'):
                if isinstance(build.get(key), str):
                    add('architecture', 'desktop_' + key, build[key], path,
                        'electron-build.' + key, 'declared')
            if isinstance(build.get('win'), dict):
                add('build', 'target', 'Windows', path, 'electron-build.win', 'declared')
            record_builder(build, path, add, lambda config, source: _declared_icon(config, source, base, files, add))
        if isinstance(pkg.get('productName'), str):
            add('architecture', 'desktop_productName', pkg['productName'], path,
                'package.productName', 'declared')
        # A web frontend is not itself a native Windows desktop application.
        dependency_names = {name for section in ('dependencies', 'devDependencies', 'optionalDependencies', 'peerDependencies')
                            if isinstance(pkg.get(section), dict) for name in pkg[section]}
        if 'next' in dependency_names:
            for folder, router in (('app', 'App Router'), ('src/app', 'App Router'),
                                   ('pages', 'Pages Router'), ('src/pages', 'Pages Router')):
                for filename in (('layout.js', 'layout.jsx', 'layout.tsx', 'page.js', 'page.jsx', 'page.tsx')
                                 if router == 'App Router' else
                                 ('_app.js', '_app.jsx', '_app.tsx', 'index.js', 'index.jsx', 'index.tsx')):
                    target = _safe_relative(base, folder + '/' + filename, files)
                    if target:
                        add('structure', 'next_router', router, target, 'next.router-files', 'candidate')
                        break
        if 'vue' in dependency_names:
            for candidate in ('src/App.vue', 'App.vue'):
                entry = _safe_relative(base, candidate, files)
                if entry:
                    add('structure', 'vue_root_component', entry, path, 'vue.root-component', 'candidate')
        if dependency_names.intersection(('react', 'react-dom', 'react-scripts')):
            for candidate in ('src/main.jsx', 'src/main.tsx', 'src/index.jsx', 'src/index.tsx'):
                entry = _safe_relative(base, candidate, files)
                if entry:
                    add('architecture', 'react_entry_candidate', entry, path, 'react.entry-filename', 'candidate')
            if 'react-scripts' in dependency_names and isinstance(scripts, dict):
                for key, group in (('build', 'build'), ('test', 'quality')):
                    command = scripts.get(key)
                    if isinstance(command, str) and re.fullmatch(r'react-scripts\s+' + key, command.strip()):
                        add(group, 'react_script', key, path, 'react.react-scripts', 'declared')
        if dependency_names.intersection(('electron', '@electron-forge/cli', 'electron-builder', 'electron-forge')):
            add('architecture', 'target', 'desktop', path, 'electron-dependency', 'declared')
        if dependency_names.intersection(('electron-updater', 'update-electron-app')):
            for name in sorted(dependency_names.intersection(('electron-updater', 'update-electron-app'))):
                add('release', 'updater_dependency', name, path, 'electron.update-dependency', 'declared')
        if 'electron' in dependency_names:
            entry = _safe_relative(base, pkg.get('main'), files)
            if entry:
                add('architecture', 'electron_main', entry, path, 'electron.package.main', 'declared')
        inline_forge = pkg.get('config')
        if isinstance(inline_forge, dict):
            inline_forge = inline_forge.get('forge')
            if isinstance(inline_forge, dict):
                add('build', 'system', 'Electron Forge', path, 'electron-forge.config', 'declared')
                record_forge(inline_forge, path, add,
                             lambda config, source: _declared_icon(config, source, base, files, add))
        manager = pkg.get('packageManager')
        if isinstance(manager, str) and re.fullmatch(r'(?:npm|pnpm|yarn)@[^\s]{1,100}', manager):
            add('dependencies', 'package_manager', manager, path, 'js-package-manager.declaration', 'declared')

    # A browser extension is a separate component, even beside package.json.
    for path in sorted(p for p in files if PurePosixPath(p).name == 'manifest.json')[:MAX_PACKAGES]:
        ext = _dict(get(path))
        if ext.get('manifest_version') not in (2, 3):
            continue
        base = PurePosixPath(path).parent.as_posix()
        add('architecture', 'target', 'browser-extension', path, 'manifest_version', 'declared')
        for key in ('name', 'version', 'description'):
            if isinstance(ext.get(key), str):
                add('architecture', 'extension_' + key, ext[key], path, 'extension-manifest.' + key, 'declared')
        for key in ('permissions', 'host_permissions', 'optional_permissions', 'optional_host_permissions'):
            values = ext.get(key)
            if isinstance(values, list):
                for value in values[:24]:
                    if isinstance(value, str):
                        add('security', 'extension_permission', value, path, 'extension-manifest.' + key, 'declared')
        background = ext.get('background')
        if isinstance(background, dict):
            worker = _safe_relative(base, background.get('service_worker'), files)
            if worker:
                add('architecture', 'extension_entry', worker, path, 'extension-manifest.background.service_worker', 'declared')
            if isinstance(background.get('scripts'), list):
                for candidate in background['scripts'][:24]:
                    entry = _safe_relative(base, candidate, files)
                    if entry:
                        add('architecture', 'extension_entry', entry, path, 'extension-manifest.background.scripts', 'declared')
        for section in ('action', 'browser_action', 'page_action', 'options_ui'):
            options = ext.get(section)
            if isinstance(options, dict):
                page = _safe_relative(base, options.get('page' if section == 'options_ui' else 'default_popup'), files)
                if page:
                    add('architecture', 'extension_entry', page, path, 'extension-manifest.' + section, 'declared')
        icons = ext.get('icons')
        if isinstance(icons, dict):
            for size, icon in list(icons.items())[:16]:
                target = _safe_relative(base, icon, files)
                if target:
                    add('visuals', 'extension_icon', target, path, 'manifest.icons.' + str(size), 'declared')
        if isinstance(ext.get('update_url'), str) and ext['update_url'].startswith('https://'):
            add('release', 'extension_update_url_declared', True, path, 'extension-manifest.update_url', 'declared')

    configurable = [path for path in sorted(files)
                    if PurePosixPath(path).name in EXTRA_FILES.union(BUILDER_FILES, FORGE_FILES)]
    configurable = set(configurable[:MAX_PACKAGES])
    for path in sorted(files):
        basename = PurePosixPath(path).name
        if basename in EXTRA_FILES and path in configurable:
            inspect_configuration(path, get(path), add)
        if basename in BUILDER_FILES + FORGE_FILES and path in configurable:
            base = PurePosixPath(path).parent.as_posix()
            config = config_object(basename, get(path))
            if config:
                builder = basename in BUILDER_FILES
                label, rule = ('Electron Builder', 'electron-builder.config') if builder else ('Electron Forge', 'electron-forge.config')
                add('build', 'system', label, path, rule, 'declared')
                reader = record_builder if builder else record_forge
                reader(config, path, add, lambda config, source: _declared_icon(config, source, base, files, add))
            elif basename in FORGE_FILES:
                add('build', 'system', 'Electron Forge', path, 'js-config-filename', 'candidate')
        if basename in WORKSPACE_MARKERS:
            add('structure', 'workspace_or_lock', basename, path, 'js-workspace-signal', 'candidate')
        manager = LOCK_MANAGERS.get(basename)
        if manager:
            add('structure', 'package_manager_lock', manager.lower(), path, 'js-package-manager.lock', 'candidate')
        info = CONFIG_FILES.get(basename) or (('build', 'system', FRAMEWORK_CONFIGS[basename])
                                              if basename in FRAMEWORK_CONFIGS else None)
        if info:
            group, field, value = info
            add(group, field, value, path, 'js-config-filename', 'candidate')
