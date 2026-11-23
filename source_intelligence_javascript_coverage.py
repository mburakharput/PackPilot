"""Technology-scoped evidence and reader support across the twelve information groups."""
from pathlib import PurePosixPath
from source_intelligence_scopes import component_root, same_component, component_owner

GROUPS = ('identity', 'visuals', 'architecture', 'structure', 'dependencies',
          'quality', 'build', 'installer', 'security', 'source', 'release', 'rules')

FRAMEWORKS = ('Next.js', 'React', 'Vue', 'Angular', 'Vite', 'Webpack')
MANAGERS = ('npm', 'pnpm', 'Yarn')
TECHNOLOGIES = ('Node.js', 'Electron', 'Electron Builder', 'Electron Forge', *FRAMEWORKS,
                *MANAGERS, 'TypeScript', 'Chrome/Edge eklentileri')
PREFIXES = {'Electron': ('electron.',), 'Electron Builder': ('electron-builder.', 'electron-build.'),
            'Node.js': ('node.',),
            'Electron Forge': ('electron-forge.',),
            'TypeScript': ('typescript.',),
            'Chrome/Edge eklentileri': ('extension-manifest.', 'manifest.icons.', 'manifest_version'),
            **dict(zip(FRAMEWORKS, (('next.',), ('react.',), ('vue.',), ('angular.',), ('vite.',), ('webpack.',))))}
COVERAGE = {
    'Node.js': {'identity', 'architecture', 'structure', 'dependencies', 'quality', 'build', 'source', 'release', 'security'},
    'Electron': {'architecture', 'dependencies', 'release'},
    'Electron Builder': {'identity', 'visuals', 'architecture', 'dependencies', 'build', 'installer', 'security', 'release'},
    'Electron Forge': {'identity', 'visuals', 'architecture', 'dependencies', 'build', 'installer', 'security', 'release'},
    'Chrome/Edge eklentileri': {'identity', 'visuals', 'architecture', 'security', 'release'},
    'TypeScript': {'architecture', 'structure', 'dependencies', 'build'},
    'Next.js': {'architecture', 'structure', 'dependencies', 'build'},
    'React': {'architecture', 'dependencies', 'build', 'quality'},
    'Vue': {'architecture', 'structure', 'dependencies', 'build', 'quality'},
    'Angular': {'identity', 'architecture', 'structure', 'dependencies', 'quality', 'build'},
    'Vite': {'architecture', 'structure', 'dependencies', 'build'},
    'Webpack': {'architecture', 'dependencies', 'build'},
}
DEPS = {'Electron': ('electron',), 'Electron Builder': ('electron-builder',),
        'Electron Forge': ('electron-forge', '@electron-forge/cli'),
        'Next.js': ('next',), 'React': ('react', 'react-dom', 'react-scripts'), 'Vue': ('vue',),
        'Angular': ('@angular/core',), 'Vite': ('vite',), 'Webpack': ('webpack',),
        'TypeScript': ('typescript',)}


def _matches(tech, group, item):
    field, value, rule = item['field'], item['value'], item['rule']
    if tech == 'Node.js' and rule.startswith(('package.', 'package-manifest', 'js-package-manager.')):
        return True
    if group == 'dependencies' and rule.startswith(('package.dependencies', 'package.devDependencies',
                                                   'package.peerDependencies', 'package.optionalDependencies')):
        return any(value.startswith(name + '@') for name in DEPS.get(tech, ()))
    if tech in MANAGERS:
        return (rule == 'js-package-manager.declaration' and value.split('@', 1)[0] == tech.lower()
                or rule == 'js-package-manager.lock' and value == tech.lower()
                or rule == 'js-lock.' + tech.lower()
                or rule.startswith('js-lock.' + tech.lower() + '.'))
    if rule.startswith(PREFIXES.get(tech, ())):
        return True
    return field in ('framework', 'system', 'language_configuration') and value == tech and rule.startswith(('package.', 'js-config-filename'))


def assess_javascript(groups, *, paths=None):
    paths = set(paths) if paths is not None else {
        item['source'] for items in groups.values() for item in items}
    result = {}
    owner = component_owner(paths)
    for technology in TECHNOLOGIES:
        scoped = {group: [] for group in GROUPS}
        for group, items in groups.items():
            for item in items:
                if _matches(technology, group, item):
                    scoped[group].append(dict(item))
                    if item['field'] in ('desktop_productName', 'desktop_appId', 'extension_name', 'extension_version'):
                        scoped['identity'].append(dict(item))
        supported = COVERAGE.get(technology, {'dependencies', 'structure'} if technology in MANAGERS
                                 else {'architecture', 'dependencies'})
        related = {PurePosixPath(item['source']).parent for entries in scoped.values() for item in entries}
        for group in ('identity', 'quality', 'build', 'structure'):
            for item in groups.get('architecture' if group == 'identity' else group, []):
                if PurePosixPath(item['source']).parent not in related or not item['rule'].startswith('package.'):
                    continue
                if group != 'identity' or item['field'] in ('package_name', 'package_version', 'package_author'):
                    if item not in scoped[group]:
                        scoped[group].append({**item, 'shared': True})
        signal_sources = {item['source'] for items in scoped.values() for item in items}
        for group, items in groups.items():
            for item in items:
                if ((item['rule'].startswith(('project.', 'node.', 'package.'))
                     or group == 'visuals' and item['rule'] == 'asset-filename')
                        and same_component(item, signal_sources, paths, owner=owner)
                        and item not in scoped[group]):
                    scoped[group].append({**item, 'shared': True})
        provenance = {(item['source'], item['rule']) for entries in scoped.values() for item in entries}
        scoped['rules'] = [{'field': 'reader_rule', 'value': rule, 'source': source, 'rule': rule,
                            'confidence': 'declared'} for source, rule in sorted(provenance)]
        result[technology] = {'detected': bool(related), 'groups': {
            group: {'reader_support': 'partial' if group in supported or group == 'rules' else 'shared-only',
                    'evidence': scoped[group],
                    'runtime_verified': False}
            for group in GROUPS
        }}
        from source_intelligence_coverage_formats import details
        for group, cell in result[technology]['groups'].items():
            cell.update(details('javascript', technology, group, cell['reader_support']))
            cell['reader_implemented'] = True
            cell['applicability'] = 'unassessed'
            cell['assessment'] = ('not_found' if not cell['evidence'] else
                                  'project_evidence_only' if all(isinstance(item, dict) and item.get('shared')
                                  for item in cell['evidence']) else 'component_evidence')
            for item in cell['evidence']:
                item.setdefault('source_component', owner(item['source']).as_posix())
                item.setdefault('scope', 'project_shared' if item.get('shared') else 'component')
            values = {}
            for item in cell['evidence']:
                if (item['confidence'] == 'declared' and item['field'] in (
                        'desktop_productName', 'desktop_appId', 'package_version',
                        'artifactName', 'output_directory', 'typescript_outDir')):
                    values.setdefault((item['source_component'], item['field']), set()).add(item['value'])
            cell['conflicts'] = [{'component': root, 'field': field, 'values': sorted(options)}
                                 for (root, field), options in values.items() if len(options) > 1]
            if cell['conflicts']:
                cell['assessment'] = 'conflicting'
    return result
