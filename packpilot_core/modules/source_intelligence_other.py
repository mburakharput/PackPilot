"""PHP package static declarations; never execute Composer scripts."""
import json
import re
from pathlib import PurePosixPath


def inspect_other(files, read, add):
    for path in sorted(files):
        if PurePosixPath(path).name != 'composer.json':
            continue
        raw = read(path)
        try:
            document = json.loads(raw) if isinstance(raw, str) else raw
        except (TypeError, ValueError):
            continue
        if not isinstance(document, dict):
            continue
        for key in ('name', 'version', 'description', 'type'):
            value = document.get(key)
            if isinstance(value, str) and 0 < len(value) <= 200 and value.isprintable():
                group = 'identity' if key in ('name', 'version') else 'architecture'
                add(group, 'composer_' + key, value, path, 'other.composer.' + key, 'declared')
        requires = document.get('require')
        if isinstance(requires, dict):
            for name, constraint in list(sorted(requires.items()))[:40]:
                if (isinstance(name, str) and isinstance(constraint, str)
                        and 0 < len(name) <= 100 and 0 < len(constraint) <= 100
                        and re.fullmatch(r'[A-Za-z0-9_.\-/]+', name)
                        and re.fullmatch(r'[A-Za-z0-9_.^~*<>=| ,+!()-]+', constraint)):
                    add('dependencies', 'composer_dependency', name + ': ' + constraint,
                        path, 'other.composer.require', 'declared')

    # Ruby Bundler lockfiles are declarations, unlike executable Gemfiles.
    # Parse only the GEM/specs indentation format; never run Bundler or Ruby.
    for path in sorted(files):
        if PurePosixPath(path).name != 'Gemfile.lock':
            continue
        raw = read(path)
        if not isinstance(raw, str) or len(raw) > 128 * 1024:
            continue
        in_specs = False
        count = 0
        for line in raw.splitlines():
            if line == 'GEM':
                in_specs = False
            elif line == '  specs:':
                in_specs = True
            elif line and not line[0].isspace():
                in_specs = False
            elif in_specs and line.startswith('    ') and not line.startswith('      '):
                match = re.fullmatch(r'    ([A-Za-z0-9][A-Za-z0-9_.-]{0,99}) \(([A-Za-z0-9][A-Za-z0-9.+_-]{0,63})\)', line)
                if match:
                    add('dependencies', 'bundler_locked_gem',
                        match.group(1) + ': ' + match.group(2), path,
                        'other.bundler.locked_gem', 'declared')
                    count += 1
                    if count >= 40:
                        break
    inspect_literal_projects(files, read, add)


def inspect_literal_projects(files, read, add):
    """Actual declarative fields, with runtime-code assignments kept candidates."""
    from source_intelligence_structured_contracts import _xml, _tag
    def emit(group, field, value, path, rule, confidence='declared'):
        if (isinstance(value, str) and 0 < len(value) <= 180 and value.isprintable()
                and not any(token in value for token in ('${', '$(', '#{', '<', '>', '://', '\\', '\x00'))):
            add(group, field, value, path, rule, confidence)
    for path in sorted(files)[:20000]:
        name = PurePosixPath(path).name
        if not (name in ('Gemfile', 'mix.exs', 'build.zig.zon')
                or name.endswith(('.gemspec', '.dproj', '.lpi', '.cabal', '.rockspec'))):
            continue
        raw = read(path)
        if not isinstance(raw, str) or len(raw) > 128*1024:
            continue
        if name.endswith(('.dproj', '.lpi')):
            root = _xml(raw)
            if root is None:
                continue
            for node in root.iter():
                tag = _tag(node)
                if name.endswith('.dproj') and tag in ('MainSource', 'ProductVersion', 'ProjectVersion', 'ProductName'):
                    value = (node.text or '').strip()
                    emit('identity' if tag in ('ProductVersion', 'ProductName') else 'build',
                         'delphi_' + tag.lower(), value, path, 'other.delphi.' + tag)
                if name.endswith('.lpi') and tag in ('Title', 'TargetFilename'):
                    emit('identity' if tag == 'Title' else 'build', 'lazarus_' + tag.lower(),
                         node.get('Value', ''), path, 'other.lazarus.' + tag)
        elif name.endswith('.cabal'):
            for match in re.finditer(r'(?m)^(name|version|license|cabal-version):\s*([A-Za-z0-9_.+ -]{1,160})\s*$', raw):
                emit('identity' if match[1] in ('name', 'version') else 'rules', 'haskell_' + match[1],
                     match[2].strip(), path, 'other.cabal.' + match[1])
            for match in re.finditer(r'(?m)^executable\s+([A-Za-z0-9_.-]{1,100})\s*$', raw):
                emit('build', 'haskell_executable', match[1], path, 'other.cabal.executable')
        elif name == 'build.zig.zon':
            # ZON data only: reject executable calls and collect top-level literal fields.
            cleaned = re.sub(r'//[^\n]*', '', raw)
            for match in re.finditer(r'(?m)^\s*\.(name|version|minimum_zig_version)\s*=\s*(?:"([A-Za-z0-9_.+-]{1,100})"|\.([A-Za-z_][A-Za-z0-9_]{0,99}))\s*,?\s*$', cleaned):
                prefix = re.sub(r'"(?:\\.|[^"\\])*"', '""', cleaned[:match.start()])
                if prefix.count('{') - prefix.count('}') == 1:
                    emit('identity' if match[1] in ('name', 'version') else 'build', 'zig_' + match[1],
                         match[2] or match[3], path, 'other.zon.' + match[1])
        elif name.endswith('.gemspec'):
            match = re.search(r'Gem::Specification\.new\s+do\s*\|([A-Za-z_][A-Za-z0-9_]*)\|', raw)
            if match:
                variable = re.escape(match[1])
                for field in ('name', 'version', 'summary'):
                    pattern = rf'''(?m)^\s*{variable}\.{field}\s*=\s*(["'])([^"'\r\n]{{1,180}})\1\s*$'''
                    for value in re.finditer(pattern, raw):
                        emit('identity' if field != 'summary' else 'architecture', 'ruby_' + field,
                             value[2], path, 'other.gemspec.' + field, 'candidate')
        elif name == 'Gemfile':
            for match in list(re.finditer(r'''(?m)^gem\s+(["'])([A-Za-z0-9_.-]{1,100})\1(?:\s*,\s*(["'])([~>=< 0-9A-Za-z.+-]{1,80})\3)?\s*$''', raw))[:60]:
                emit('dependencies', 'ruby_gem', match[2] + (' ' + match[4] if match[4] else ''),
                     path, 'other.gemfile.gem', 'candidate')
        elif name == 'mix.exs' and re.search(r'\bdef\s+project\s+do\b', raw):
            for field in ('app', 'version', 'elixir'):
                pattern = (rf'(?m)^\s*{field}:\s*:([A-Za-z_][A-Za-z0-9_]{{0,99}})\s*,?\s*$'
                           if field == 'app' else rf'(?m)^\s*{field}:\s*"([A-Za-z0-9_.~><= -]{{1,100}})"\s*,?\s*$')
                for match in re.finditer(pattern, raw):
                    emit('identity' if field != 'elixir' else 'build', 'elixir_' + field,
                         match[1], path, 'other.mix.' + field, 'candidate')
        elif name.endswith('.rockspec'):
            for match in re.finditer(r'''(?m)^(package|version)\s*=\s*(["'])([A-Za-z0-9_.+-]{1,120})\2\s*$''', raw):
                emit('identity', 'lua_' + match[1], match[3], path, 'other.rockspec.' + match[1], 'candidate')
