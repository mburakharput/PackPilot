"""Bounded, non-executing Go / Wails / Fyne evidence reader.

Only literal manifest declarations are observations. This module does not run Go,
execute shell directives, resolve modules, fetch dependencies or authorize builds.
"""
from __future__ import annotations

from pathlib import PurePosixPath
import re

MAX_PROJECTS = 120
MAX_TEXT = 128 * 1024
MAX_ENTRIES = 100
LITERAL = re.compile(r'^[^\r\n\x00$`{}<>]{1,256}$')
MODULE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._~+\-/]{0,254}$')
VERSION = re.compile(r'^v[0-9][A-Za-z0-9.+_\-]*$')
GO_FILES = {'go.mod', 'go.work', 'wails.json', 'wails.config.json',
            'FyneApp.toml', 'fyneapp.toml', 'FyneApp.yaml', 'FyneApp.yml',
            'fyneapp.yaml', 'fyneapp.yml', 'fyne.toml',
            '.goreleaser.yaml', '.goreleaser.yml', '.goreleaser.json',
            'goreleaser.yaml', 'goreleaser.yml', 'goreleaser.json'}


def _literal(value):
    if not isinstance(value, str):
        return None
    value = value.strip()
    return value if LITERAL.fullmatch(value) else None


def _clean_lines(doc):
    if not isinstance(doc, str) or len(doc) > MAX_TEXT:
        return []
    # This is not a Go parser: only whole-line statements and literal module
    # coordinates are supported. Strip line comments but not quoted content.
    lines = []
    for line in doc.splitlines()[:4500]:
        line = line.strip()
        if not line or line.startswith('//'):
            continue
        if '//' in line and not line.startswith(('http:', 'https:')):
            line = re.split(r'\s+//', line, maxsplit=1)[0].strip()
        lines.append(line)
    return lines


def _go_mod(path, doc, add):
    lines = _clean_lines(doc)
    if not lines:
        return
    add('architecture', 'technology', 'Go', path, 'go.module', 'declared')
    add('structure', 'project_manifest', path, path, 'go.module', 'declared')
    mode = None
    count = 0
    for line in lines:
        if line == ')':
            mode = None
            continue
        marker = re.fullmatch(r'(require|replace|exclude|retract)\s*\(', line)
        if marker:
            mode = marker.group(1)
            continue
        parts = line.split()
        if not parts:
            continue
        key = parts[0]
        if key == 'module' and len(parts) == 2 and MODULE.fullmatch(parts[1]):
            add('architecture', 'module_path', parts[1], path, 'go.mod.module', 'declared')
        elif key in ('go', 'toolchain') and len(parts) == 2 and re.fullmatch(r'(?:go)?\d+\.\d+(?:\.\d+)?', parts[1]):
            add('dependencies', key + '_version', parts[1], path, 'go.mod.' + key, 'declared')
        else:
            directive = key if key in ('require', 'replace', 'exclude') else mode
            args = parts[1:] if key in ('require', 'replace', 'exclude') else parts
            if directive == 'require' and len(args) >= 2 and count < MAX_ENTRIES:
                name, version = args[:2]
                if MODULE.fullmatch(name) and VERSION.fullmatch(version):
                    add('dependencies', 'go_module', name + '@' + version, path, 'go.mod.require', 'declared')
                    _framework(name, path, add)
                    count += 1
            elif directive == 'replace' and len(args) >= 3 and '=>' in args and count < MAX_ENTRIES:
                # Replacements can be local folders or remote versions. Treat
                # both as candidate mapping only, never an executable path.
                target = args[args.index('=>') + 1:]
                if len(target) in (1, 2) and MODULE.fullmatch(args[0]) and all(_literal(x) for x in target):
                    add('dependencies', 'replacement', ' '.join(args)[:256], path, 'go.mod.replace', 'candidate')
                    count += 1


def _framework(name, path, add):
    known = (
        ('github.com/wailsapp/wails', 'Wails'),
        ('fyne.io/fyne', 'Fyne'),
        ('github.com/gin-gonic/gin', 'Gin'),
        ('github.com/gofiber/fiber', 'Fiber'),
        ('github.com/labstack/echo', 'Echo'),
        ('github.com/gorilla/mux', 'Gorilla Mux'),
        ('github.com/therecipe/qt', 'Qt for Go'),
        ('github.com/asticode/go-astilectron', 'Astilectron'),
        ('github.com/stretchr/testify', 'Testify'),
        ('github.com/onsi/ginkgo', 'Ginkgo'),
        ('go.uber.org/goleak', 'GoLeak'),
    )
    for prefix, title in known:
        if name == prefix or name.startswith(prefix + '/'):
            group = 'quality' if title in {'Testify', 'Ginkgo', 'GoLeak'} else 'architecture'
            add(group, 'test_system' if group == 'quality' else 'framework',
                title, path, 'go.module.framework', 'declared')


def _go_work(path, doc, add):
    lines = _clean_lines(doc)
    if not lines:
        return
    add('structure', 'workspace', path, path, 'go.work', 'declared')
    mode = False
    for line in lines:
        if line == ')':
            mode = False
        elif line == 'use (':
            mode = True
        elif line.startswith('go ') and re.fullmatch(r'go\s+\d+\.\d+(?:\.\d+)?', line):
            add('dependencies', 'go_version', line[3:], path, 'go.work.go', 'declared')
        else:
            target = line[4:].strip() if line.startswith('use ') else (line if mode else '')
            if target.startswith('./') and '..' not in PurePosixPath(target).parts and _literal(target):
                add('structure', 'workspace_member', target, path, 'go.work.use', 'declared')


def _wails(path, doc, add):
    if not isinstance(doc, dict):
        return
    add('architecture', 'framework', 'Wails', path, 'wails.config', 'declared')
    for key, field, group in (
        ('name', 'declared_name', 'architecture'),
        ('Name', 'declared_name', 'architecture'),
        ('productName', 'declared_name', 'architecture'),
        ('outputfilename', 'output_name', 'build'),
        ('outputFilename', 'output_name', 'build'),
        ('frontend:dir', 'frontend_dir', 'structure'),
        ('frontendDir', 'frontend_dir', 'structure'),
        ('author', 'author', 'architecture'),
        ('version', 'version', 'architecture'),
    ):
        value = _literal(doc.get(key))
        if value:
            add(group, field, value, path, 'wails.' + key, 'declared')
    info = doc.get('info')
    if isinstance(info, dict):
        for key, field in (('companyName', 'publisher'), ('productName', 'declared_name'),
                           ('productVersion', 'version'), ('copyright', 'copyright')):
            value = _literal(info.get(key))
            if value:
                add('architecture', field, value, path, 'wails.info.' + key, 'declared')
    for key in ('icon', 'iconPath'):
        icon = _literal(doc.get(key))
        if icon and not icon.startswith(('/', '\\')) and ':' not in icon and '..' not in PurePosixPath(icon).parts:
            add('visuals', 'declared_icon', icon, path, 'wails.' + key, 'declared')


def _fyne(path, doc, add):
    # Both TOML maps and bounded literal YAML are supported, without an
    # external YAML parser or tag/alias evaluation.
    if isinstance(doc, dict):
        data = doc.get('Details') if isinstance(doc.get('Details'), dict) else doc
    elif isinstance(doc, str) and len(doc) <= MAX_TEXT:
        data = {}
        for line in doc.splitlines()[:1200]:
            match = re.fullmatch(r'\s*(Name|ID|Version|Build|Icon|name|id|version|icon)\s*:\s*["\']?([^"\'#\n]+)["\']?\s*', line)
            if match:
                data[match.group(1)] = match.group(2).strip()
    else:
        return
    add('architecture', 'framework', 'Fyne', path, 'fyne.app', 'declared')
    for keys, group, field in [
        (('Name', 'name'), 'architecture', 'declared_name'),
        (('ID', 'id'), 'architecture', 'app_id'),
        (('Version', 'version'), 'architecture', 'version'),
        (('Icon', 'icon'), 'visuals', 'declared_icon')]:
        for key in keys:
            value = _literal(data.get(key))
            if value and (field != 'declared_icon' or
                          ('..' not in PurePosixPath(value).parts and not value.startswith('/') and ':' not in value)):
                add(group, field, value, path, 'fyne.' + key, 'declared')
                break
    add('installer', 'system', 'Fyne package', path, 'fyne.app', 'candidate')


def _goreleaser(path, doc, add):
    add('build', 'system', 'GoReleaser', path, 'goreleaser.config', 'declared')
    if isinstance(doc, dict):
        project = _literal(doc.get('project_name'))
        if project:
            add('architecture', 'declared_name', project, path, 'goreleaser.project_name', 'declared')
        for key in ('builds', 'archives', 'nfpms', 'release', 'checksum'):
            if key in doc:
                add('release', 'goreleaser_section', key, path, 'goreleaser.' + key, 'declared')
    elif isinstance(doc, str) and len(doc) <= MAX_TEXT:
        # Recognize only literal top-level keys; never parse arbitrary YAML.
        for match in list(re.finditer(r'(?m)^([a-z_]+):', doc))[:40]:
            if match.group(1) in {'builds', 'archives', 'nfpms', 'release', 'checksum'}:
                add('release', 'goreleaser_section', match.group(1), path, 'goreleaser.section', 'candidate')


def inspect_go(files, get, add):
    """Collect Go-family observations from recognized manifests only."""
    candidates = sorted(p for p in files if PurePosixPath(p).name in GO_FILES)
    for path in candidates[:MAX_PROJECTS]:
        name = PurePosixPath(path).name
        doc = get(path)
        if name == 'go.mod':
            _go_mod(path, doc, add)
        elif name == 'go.work':
            _go_work(path, doc, add)
        elif name in ('wails.json', 'wails.config.json'):
            _wails(path, doc, add)
        elif name.lower().startswith(('fyneapp.', 'fyne.')):
            _fyne(path, doc, add)
        elif 'goreleaser' in name:
            _goreleaser(path, doc, add)
    modules = [PurePosixPath(path).parent for path in files if PurePosixPath(path).name == 'go.mod']
    for path in sorted(name for name in files if name.endswith('.go'))[:100]:
        if not any(PurePosixPath(path).is_relative_to(module) for module in modules):
            continue
        text = get(path)
        if not isinstance(text, str) or len(text) > MAX_TEXT:
            continue
        # Comments and Go string/rune literals cannot provide executable declarations.
        tokens = re.sub(r'//[^\n]*|/\*[\s\S]*?\*/|`[^`]*`|"(?:\\.|[^"\\])*"|\x27(?:\\.|[^\x27\\])*\x27', ' ', text)
        if (re.search(r'(?m)^\s*package\s+main\b', tokens)
                and re.search(r'(?m)^\s*func\s+main\s*\(\s*\)\s*\{', tokens)):
            add('build', 'entry_file', path, path, 'go.source.main', 'candidate')
        if path.endswith('_test.go') and re.search(r'(?m)^\s*func\s+(Test|Benchmark|Fuzz)[A-Z_]', tokens):
            add('quality', 'test_source', path, path, 'go.source.test', 'candidate')
