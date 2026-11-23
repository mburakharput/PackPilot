"""Engine-specific coverage keeps every source claim attached to its own engine."""
GROUPS = ('identity', 'visuals', 'architecture', 'structure', 'dependencies', 'quality',
          'build', 'installer', 'security', 'source', 'release', 'rules')
ENGINES = {
    'Godot': {'prefix': 'godot.', 'formats': ('project.godot', 'export_presets.cfg'),
              'groups': {'identity', 'visuals', 'architecture', 'build', 'security'}},
    'Unreal Engine': {'prefix': 'unreal.', 'formats': ('*.uproject', 'Config/DefaultGame.ini'),
                      'groups': {'identity', 'architecture', 'dependencies'}},
    'Unity': {'prefix': 'unity.', 'formats': ('ProjectSettings/ProjectSettings.asset',
                                             'ProjectSettings/ProjectVersion.txt', 'Packages/manifest.json'),
              'groups': {'identity', 'visuals', 'architecture', 'dependencies', 'quality'}},
    'GameMaker': {'prefix': 'gamemaker.', 'formats': ('*.yyp', 'options/windows/options_windows.yy'),
                  'groups': {'identity', 'visuals', 'architecture', 'dependencies', 'build'}},
}


def assess_games(groups):
    reports = {}
    for name, spec in ENGINES.items():
        evidence = {key: [] for key in GROUPS}
        for group, items in groups.items():
            for claim in items:
                if claim['rule'].startswith(spec['prefix']):
                    evidence[group].append(claim)
                    if claim['field'] in ('declared_name', 'declared_version', 'declared_publisher', 'application_id'):
                        evidence['identity'].append(claim)
        cells = {}
        evidence['rules'] = [claim for group, claims in evidence.items() if group != 'identity'
                             for claim in claims][:120]
        for group in GROUPS:
            rows = evidence[group]
            supported = group in spec['groups'] or group == 'rules'
            cells[group] = {'reader_implemented': supported, 'reader_support': 'partial' if supported else 'not_implemented',
                            'status': 'declared' if rows and any(row['confidence'] == 'declared' for row in rows)
                                      else 'candidate' if rows else 'missing' if supported else 'unassessed',
                            'evidence_found': bool(rows), 'evidence': rows,
                            'scope': 'source-component', 'runtime_verified': False,
                            'applicability': 'unassessed',
                            'rules': sorted({row['rule'] for row in rows}),
                            'supported_formats': list(spec['formats']),
                            'unsupported_formats': ['dynamic scripts', 'compiled output validation']}
        reports[name] = {'detected': any(evidence.values()), 'groups': cells}
    return reports
