"""Read-only, application-neutral recipe hints for Expert Mode source selection.

A hint is not authorization or successful test/build evidence. Execution works
from a fresh, verified source snapshot in generic_exe, never from this preview.
"""
import json
import re
from pathlib import Path, PurePosixPath
from zipfile import ZipFile, BadZipFile


def windows_version_facts(script, installer=''):
    from source_windows_recipe import inno_settings, installer_identity, literal_script_version
    from packpilot_core.services.powershell_script_inspector import (
        inspect_powershell_parameters, declared_version_parameter_from_info,
        parameter_names, supports_skip_installer,
    )

    ps_info = inspect_powershell_parameters(script)
    parameter = declared_version_parameter_from_info(ps_info)
    version = installer_identity(installer, inno_settings(installer), {})['version'] if installer else ''
    return {
        'version_editable': bool(parameter and parameter.casefold() in ('version', 'packpilottargetversion')),
        'source_version': version or literal_script_version(script),
        'version_parameter': parameter,
        'script_parameters': parameter_names(ps_info),
        'script_parser': ps_info['parser'],
        'skip_installer_parameter': supports_skip_installer(ps_info),
    }


def _test_hint(names, package=None):
    if any(re.search(r'(^|/)tests?/test_[^/]+\.py$', name) for name in names):
        return 'Python · pytest'
    if package:
        try:
            data = json.loads(package)
            script = data.get('scripts', {}).get('test', '')
            if isinstance(script, str) and script.strip() and script.strip() not in ('echo "Error: no test specified" && exit 1',):
                return 'Node.js · npm test'
        except (ValueError, TypeError, AttributeError):
            pass
    if any(name.endswith(('.csproj', '.sln')) for name in names) and any('test' in name.casefold() for name in names):
        return '.NET · dotnet test'
    return ''


def _archive_preview(path):
    # Zip is inspected without extraction or execution, with strict bounded reads.
    with ZipFile(path) as archive:
        from generic_exe import validate_zip_inventory
        entries = [entry for entry in validate_zip_inventory(archive)
                   if not entry.filename.replace('\\', '/').endswith('/')]
        names = [entry.filename.replace('\\', '/') for entry in entries]
        if len(names) != len(set(names)):
            raise ValueError('ZIP içinde yinelenen dosya adları var.')
        if any(PurePosixPath(name).is_absolute() or '..' in PurePosixPath(name).parts
               or not name or ':' in name for name in names):
            raise ValueError('ZIP içinde güvensiz dosya yolu bulundu.')
        prefix = ''
        if names and all('/' in name for name in names):
            first = names[0].split('/')[0] + '/'
            if all(name.startswith(first) for name in names):
                prefix = first
        relative = {name[len(prefix):]: entry for name, entry in zip(names, entries)}
        readable = set(relative)
        from packpilot_core.services.powershell_script_inspector import discover_build_script_paths
        scripts = discover_build_script_paths(readable)
        build = ''
        facts = {}
        if len(scripts) == 1:
            script = relative[scripts[0]]
            if script.file_size > 131072:
                raise ValueError('ZIP Windows derleme betiği boyut sınırını aşıyor.')
            script_text = archive.read(script).decode('utf-8-sig')
            facts = windows_version_facts(script_text)
            parent = str(PurePosixPath(scripts[0]).parent)
            spec_candidates = [name for name in readable
                               if name.lower().endswith('.iss') and
                               str(PurePosixPath(name).parent) == parent]
            if len(spec_candidates) == 1:
                spec = relative[spec_candidates[0]]
                if spec.file_size > 131072:
                    raise ValueError('ZIP Inno Setup tarifi boyut sınırını aşıyor.')
                text = archive.read(spec).decode('utf-8-sig')
                from source_windows_recipe import inno_settings
                if inno_settings(text):
                    build = 'Windows Setup · ' + scripts[0] + ' + ' + spec_candidates[0]
                    facts = windows_version_facts(script_text, text)
        if not build and len(scripts) == 1 and not spec_candidates:
            from project_windows_payload import parse_contract
            for filename, neutral in (('windows-build.json', True), ('packpilot-package.json', False)):
                contract = relative.get(filename)
                if contract:
                    if contract.file_size > 131072:
                        raise ValueError('ZIP Windows derleme yapılandırması boyut sınırını aşıyor.')
                    if parse_contract(archive.read(contract).decode('utf-8-sig'), neutral=neutral):
                        break
            if 'RELEASE-INFO.json' not in readable or 'windows-build.json' in readable:
                build = 'PackPilot Setup · ' + scripts[0]
        package = relative.get('package.json')
        package_text = None
        if package and package.file_size <= 131072:
            package_text = archive.read(package).decode('utf-8-sig')
        rust = any(PurePosixPath(name).name == 'Cargo.toml' for name in readable)
        if rust:
            facts['version_editable'] = True
        if rust and not build:
            build = 'Tauri / Cargo' if any(PurePosixPath(name).name in ('tauri.conf.json', 'tauri.conf.json5', 'Tauri.toml') for name in readable) else 'Cargo'
        return {'build': build, 'tests': _test_hint(readable, package_text) or ('cargo-tests' if rust else ''), **facts}


def preview(source):
    """Return stable display hints for a folder or ZIP, without invoking scripts."""
    source = Path(source)
    if source.is_dir():
        from source_windows_recipe import SCRIPT_PATHS, discover
        from local_source_prepare import _path_has_link_component
        from project_roots import resolve_project_root
        source = resolve_project_root(source)
        build = discover(source)
        build_label = ('Windows Setup · ' + build['script'] + ' + ' + build['installer']) if build else ''
        if not build:
            from project_windows_payload import discover as discover_payload
            payload = (discover_payload(source) if not (source / 'RELEASE-INFO.json').is_file()
                       or (source / 'windows-build.json').is_file() else None)
            if payload:
                build_label = 'PackPilot Setup · ' + payload['script'].relative_to(source).as_posix()
        from test_recipes import describe, NoTestRecipe
        try:
            tests = describe(source, 'generic-project', '')
            test_label = str(tests.get('mode', '')).strip()
        except (NoTestRecipe, ValueError, OSError, KeyError, TypeError):
            test_label = ''
        facts = {}
        from packpilot_core.services.powershell_script_inspector import discover_build_scripts
        scripts = discover_build_scripts(source)
        if len(scripts) == 1:
            script = scripts[0]
            if _path_has_link_component(script) or script.stat().st_size > 131072:
                raise ValueError('Windows derleme betiği güvenli biçimde okunamadı.')
            installer = (source / build['installer']).read_text(encoding='utf-8-sig') if build else ''
            facts = windows_version_facts(script.read_text(encoding='utf-8-sig'), installer)
            facts['build_script'] = script.relative_to(source).as_posix()
        if not build_label:
            from technology_detection import detect_project
            if detect_project(source)['primary'] == 'rust':
                from generic_build_plan import plan_candidate
                candidate = plan_candidate(source, source.parent / '.packpilot-preview')
                if candidate.get('engine'):
                    build_label = candidate['engine'] + ' · ' + candidate['selected_recipe']
                    facts['version_editable'] = True
                elif candidate.get('selection_required'):
                    build_label = 'Cargo · hedef seçimi gerekli'
        return {'build': build_label, 'tests': test_label, **facts}
    if source.is_file() and source.suffix.lower() == '.zip':
        try:
            return _archive_preview(source)
        except (BadZipFile, UnicodeError) as exc:
            raise ValueError('ZIP derleme tarifi okunamadı.') from exc
    return {'build': '', 'tests': ''}
