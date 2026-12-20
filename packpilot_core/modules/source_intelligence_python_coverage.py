"""Evidence-scoped 12-group assessment of detected Python subtechnologies.

This is an auditable *coverage inventory*, not a promise of build support.
Missing data and missing reader support are deliberately separate. Nothing
is executed, and observations from another stack are never attributed to an
unrelated subtechnology.
"""
from __future__ import annotations

from pathlib import PurePosixPath
import re
from source_intelligence_scopes import component_root, same_component, component_owner

GROUPS = ('identity', 'visuals', 'architecture', 'structure', 'dependencies',
          'quality', 'build', 'installer', 'security', 'source', 'release', 'rules')

# Evidence from project-wide files may be relevant to a component, but is not
# *component-specific*. Keep it explicitly labelled as shared.
SHARED_GROUPS = frozenset(('identity', 'visuals', 'structure', 'quality', 'build', 'installer',
                           'security', 'source', 'release', 'rules'))

# The keys are stable registry identifiers, not project-specific names.
# 'framework' matches the source intelligence catalogue's dependency claims.
# 'dependencies' are normalized PEP 503 names.
REGISTRY = {
    'pyside6': {'label': 'PySide6', 'dependencies': ('pyside6',), 'framework': ('PySide6 / Qt',)},
    'pyqt6': {'label': 'PyQt6', 'dependencies': ('pyqt6',), 'framework': ('PyQt6 / Qt',)},
    'pyqt5': {'label': 'PyQt5', 'dependencies': ('pyqt5',), 'framework': ('PyQt5 / Qt',)},
    'tkinter': {'label': 'Tkinter', 'dependencies': ('tkinter',), 'framework': ('Tkinter',)},
    'customtkinter': {'label': 'CustomTkinter', 'dependencies': ('customtkinter',), 'framework': ('CustomTkinter',)},
    'kivy': {'label': 'Kivy', 'dependencies': ('kivy',), 'framework': ('Kivy',)},
    'flet': {'label': 'Flet', 'dependencies': ('flet',), 'framework': ('Flet',)},
    'wxpython': {'label': 'wxPython', 'dependencies': ('wxpython',), 'framework': ('wxPython',)},
    'fastapi': {'label': 'FastAPI', 'dependencies': ('fastapi',), 'framework': ('FastAPI',)},
    'django': {'label': 'Django', 'dependencies': ('django',), 'framework': ('Django',)},
    'flask': {'label': 'Flask', 'dependencies': ('flask',), 'framework': ('Flask',)},
    'streamlit': {'label': 'Streamlit', 'dependencies': ('streamlit',), 'framework': ('Streamlit',)},
    'pyinstaller': {'label': 'PyInstaller', 'dependencies': ('pyinstaller',), 'manifest_suffixes': ('.spec',), 'framework': ('PyInstaller',)},
    'nuitka': {'label': 'Nuitka', 'dependencies': ('nuitka',), 'manifest_names': ('nuitka-project.yml', 'nuitka-project.yaml'), 'framework': ('Nuitka',)},
    'cx_freeze': {'label': 'cx_Freeze', 'dependencies': ('cx-freeze',), 'manifest_names': ('cxfreeze.toml',), 'framework': ('cx_Freeze',)},
    'briefcase': {'label': 'Briefcase', 'dependencies': ('briefcase',), 'manifest_names': ('briefcase.toml',), 'framework': ('Briefcase',)},
}

# Reader capability is a separate axis from whether the *project* contains
# evidence. An unimplemented reader must not be reported as a missing field.
READER_DEPTH = {
    'identity': 'shared', 'visuals': 'candidate', 'architecture': 'declarative',
    'structure': 'declarative', 'dependencies': 'declarative', 'quality': 'declarative',
    'build': 'candidate', 'installer': 'candidate', 'security': 'candidate',
    'source': 'candidate', 'release': 'candidate', 'rules': 'declarative',
}


# Versioned, conservative inventory of *component-specific* read capability.
# An omitted group means no dedicated field reader is implemented for that
# subtechnology, even though project-wide evidence may still be visible.
# These are PARTIAL capabilities, never proof that all formats are supported.
SPECIFIC_READER_GROUPS = {
    'pyside6': ('identity', 'quality', 'architecture', 'dependencies', 'visuals', 'structure', 'build'),
    'pyqt6': ('identity', 'quality', 'architecture', 'dependencies', 'visuals', 'structure', 'build'),
    'pyqt5': ('identity', 'quality', 'architecture', 'dependencies', 'visuals', 'structure', 'build'),
    'tkinter': ('architecture', 'dependencies', 'visuals'),
    'customtkinter': ('architecture', 'dependencies', 'visuals'),
    'kivy': ('architecture', 'dependencies', 'visuals', 'build', 'installer'),
    'flet': ('architecture', 'dependencies', 'visuals', 'build', 'structure'),
    'wxpython': ('architecture', 'dependencies', 'visuals'),
    'fastapi': ('quality', 'architecture', 'dependencies', 'structure', 'security'),
    'django': ('quality', 'architecture', 'dependencies', 'structure', 'security'),
    'flask': ('quality', 'architecture', 'dependencies', 'structure', 'security'),
    'streamlit': ('quality', 'architecture', 'dependencies', 'structure', 'visuals', 'security'),
    'pyinstaller': ('architecture', 'dependencies', 'build', 'visuals'),
    'nuitka': ('architecture', 'dependencies', 'build'),
    'cx_freeze': ('architecture', 'dependencies', 'build'),
    'briefcase': ('architecture', 'dependencies', 'build', 'structure', 'visuals'),
}


def _conflicts(records):
    """Return conflicting direct facts without treating shared facts as local.

    Two differing source *values* for one field are suspicious, but candidate
    observations are not automatically authoritative. Never copy raw source
    content or secrets; only already-sanitized observation values are used.
    """
    values = {}
    for item in records:
        field, value = item.get('field'), item.get('value')
        if (isinstance(field, str) and isinstance(value, str)
                and item.get('confidence', 'declared') == 'declared'
                and (field in ('name', 'version', 'publisher', 'app_id', 'briefcase_formal_name',
                               'flet_product', 'flet_company', 'flet_bundle_id', 'pyinstaller_exe_name')
                     or field.endswith(('_version', '_debug', '_ssl_redirect')))):
            values.setdefault((item.get('source_component', '.'), field), set()).add(value)
    return [dict(component=root, field=field, values=sorted(items)[:8])
            for (root, field), items in sorted(values.items()) if len(items) > 1][:12]


def _dependency_name(value):
    match = re.match(r'^\s*([A-Za-z][A-Za-z0-9_.-]*)', str(value))
    return re.sub(r'[-_.]+', '-', match.group(1)).lower() if match else ''


def assess_python_subtechnologies(paths, groups, *, identity_evidence=()):
    """Assess only explicitly detected Python subtechnologies.

    ``groups`` is the existing 10-category catalogue evidence dictionary.
    Returns JSON-serializable, bounded objects with evidence citations and
    independently reported reader depth. This never authorizes execution.
    """
    paths = set(paths)
    owner = component_owner(paths)
    architecture = groups.get('architecture', ())
    dependencies = groups.get('dependencies', ())
    results = []
    qt_frameworks = {'pyside6', 'pyqt6', 'pyqt5'}
    for slug, spec in REGISTRY.items():
        signals = []
        for observation in dependencies:
            if observation.get('field', '') in ('python', 'packages', 'dev-packages') or observation.get('field', '').startswith('python_extra_'):
                if _dependency_name(observation.get('value', '')) in spec.get('dependencies', ()):
                    signals.append(observation)
        for observation in architecture:
            if observation.get('field') == 'framework' and observation.get('value') in spec.get('framework', ()):
                signals.append(observation)
        for path in sorted(paths):
            name = PurePosixPath(path).name.lower()
            if name in spec.get('manifest_names', ()) or (slug == 'pyinstaller' and name.endswith('.spec')):
                signals.append({'field': 'technology_manifest', 'value': path, 'source': path,
                                'rule': 'python-subtechnology-file', 'confidence': 'candidate'})
        # Explicit static packager configuration is a valid technology signal.
        # These rules only report declarations; they never run build commands.
        packager_rules = {'nuitka': ('nuitka.project-comment',),
                          'flet': ('flet.config.',),
                          'cx_freeze': ('cxfreeze.',),
                          'briefcase': ('briefcase.app', 'briefcase.target')}
        for observation in list(groups.get('build', ())) + list(groups.get('architecture', ())) :
            if any(str(observation.get('rule', '')).startswith(prefix)
                   for prefix in packager_rules.get(slug, ())):
                signals.append(observation)
        if not signals:
            continue
        seen_signals = set()
        unique_signals = []
        for signal in signals:
            marker = (signal.get('source'), signal.get('field'), signal.get('value'))
            if marker not in seen_signals:
                seen_signals.add(marker)
                unique_signals.append(dict(signal))
        # Do not silently attribute every source observation to every detected
        # framework. Shared records retain an explicit project_shared scope.
        detection_level = ('declared' if any(s.get('confidence') == 'declared' for s in unique_signals)
                           else 'candidate')
        signal_sources = {signal.get('source') for signal in unique_signals}
        component_qt = {key for key in qt_frameworks for observation in architecture
                        if observation.get('field') == 'framework'
                        and observation.get('value') in REGISTRY[key].get('framework', ())
                        and same_component(observation, signal_sources, paths, owner=owner)}
        unique_qt = next(iter(component_qt)) if len(component_qt) == 1 else None
        records = {}
        for group in GROUPS:
            raw = identity_evidence if group == 'identity' else (
                unique_signals if group == 'rules' else groups.get(group, ()))
            specific = []
            shared = []
            for item in raw:
                item = dict(item)
                if not same_component(item, signal_sources, paths, owner=owner):
                    continue
                item['source_component'] = owner(item.get('source', '')).as_posix()
                if str(item.get('rule', '')).startswith(slug + '.contract.'):
                    specific.append(item)
                elif group in ('architecture', 'dependencies') and (
                    item.get('source') in signal_sources and item.get('field') in (
                        'framework', 'python', 'python_extra_dev', 'packages', 'dev-packages', 'technology_manifest')):
                    if group == 'architecture' and item.get('field') == 'framework' and item.get('value') not in spec.get('framework', ()):
                        continue
                    if group == 'dependencies' and _dependency_name(item.get('value')) not in spec.get('dependencies', ()):
                        continue
                    specific.append(item)
                elif group == 'build' and slug in ('pyinstaller', 'nuitka', 'cx_freeze', 'briefcase') and (
                    item.get('source') in signal_sources or
                    (slug == 'pyinstaller' and str(item.get('value', '')).endswith('.spec'))):
                    specific.append(item)
                elif (slug == 'pyinstaller' and group == 'visuals' and
                      item.get('field') == 'pyinstaller_icon'):
                    specific.append(item)
                elif (slug == 'pyinstaller' and group == 'dependencies' and
                      str(item.get('rule', '')).startswith('pyinstaller.spec.Analysis.')):
                    specific.append(item)
                elif group in ('build', 'architecture', 'structure', 'visuals', 'dependencies') and (
                      (slug == 'nuitka' and str(item.get('rule', '')).startswith('nuitka.')) or
                      (slug == 'cx_freeze' and str(item.get('rule', '')).startswith('cxfreeze.')) or
                      (slug == 'briefcase' and str(item.get('rule', '')).startswith('briefcase.')) or
                      (slug == 'flet' and str(item.get('rule', '')).startswith('flet.config.'))):
                    specific.append(item)
                elif (slug == unique_qt and group in ('build', 'dependencies') and
                      str(item.get('rule', '')).startswith(('qt.qmake.', 'qt.qml.'))):
                    specific.append(item)
                elif (slug == unique_qt and group == 'visuals' and
                      item.get('field') == 'qt_qmake_icon'):
                    specific.append(item)
                elif (slug == unique_qt and group in ('architecture', 'visuals', 'structure') and
                      item.get('rule', '').startswith('qt.')):
                    specific.append(item)
                elif group in ('architecture', 'visuals', 'dependencies') and (
                      (slug in ('tkinter', 'customtkinter') and
                       str(item.get('rule', '')).startswith((slug + '.',))) or
                      (slug in ('kivy', 'flet', 'wxpython') and
                       str(item.get('rule', '')).startswith(('wx.' if slug == 'wxpython' else slug + '.',)))):
                    specific.append(item)
                elif slug in ('fastapi', 'django', 'flask', 'streamlit') and (
                    group in ('architecture', 'dependencies', 'visuals', 'structure', 'security') and
                    str(item.get('rule', '')).startswith(slug + '.')):
                    specific.append(item)
                elif slug == 'kivy' and group in ('architecture', 'visuals', 'dependencies', 'build', 'installer') and str(item.get('rule', '')).startswith('kivy.buildozer.'):
                    specific.append(item)
                elif group == 'rules':
                    specific.append(item)
                elif group in SHARED_GROUPS:
                    shared.append(item)
            # Do not pass through unrelated projects' values as a particular
            # subtechnology's evidence. List shared values separately.
            status = ('observed' if specific else
                      'project_shared' if shared else 'not_found')
            # Keep legacy status for existing UI consumers. Additional axes
            # separate an absent project fact from an unimplemented reader.
            # A shared observation never proves component-level support.
            has_specific_reader = group in SPECIFIC_READER_GROUPS[slug]
            conflicts = _conflicts(specific)
            has_shared_reader = group in SHARED_GROUPS
            records[group] = {
                'status': status,
                'reader_depth': READER_DEPTH[group],
                'reader_support': ('partial' if has_specific_reader else
                                   'shared_only' if group in SHARED_GROUPS else
                                   'not_implemented'),
                'assessment': ('conflicting' if conflicts else
                               'component_evidence' if specific else
                               'project_evidence_only' if shared else
                               'not_found' if has_specific_reader or has_shared_reader else
                               'reader_not_implemented'),
                'applicability': 'undetermined',
                'conflicts': conflicts,
                'specific_evidence': specific[:24],
                'project_shared_evidence': shared[:24],
                'reader_implemented': has_specific_reader or has_shared_reader,
            }
            from source_intelligence_coverage_formats import details
            records[group].update(details('python', slug, group, records[group]['reader_support']))
        counts = {key: sum(record['status'] == key for record in records.values())
                  for key in ('observed', 'project_shared', 'not_found')}
        results.append({'id': slug, 'label': spec['label'],
                        'detection_level': detection_level,
                        'detection_evidence': unique_signals[:24],
                        'groups': records, 'groups_assessed': len(GROUPS),
                        'coverage_counts': counts,
                        'assessment_counts': {state: sum(r['assessment'] == state for r in records.values())
                                              for state in ('component_evidence', 'project_evidence_only',
                                                            'not_found', 'reader_not_implemented', 'conflicting')},
                        'unimplemented_groups': [group for group, record in records.items()
                                                 if record['reader_support'] == 'not_implemented'],
                        'all_groups_verified': False})
    return {'schema': 1, 'group_names': list(GROUPS),
            'subtechnologies': results, 'execution_authorized': False,
            'note': 'Evidence, reader coverage and applicability are independent; no build or runtime verified.'}
