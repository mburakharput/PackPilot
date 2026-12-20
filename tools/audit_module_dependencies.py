"""Report direct imports and size of first-party modules and owned packages without importing them.

Absence of a static import is NOT proof of dead code (CLI, plugins, dynamic
imports and subprocesses may use it). This tool never deletes or moves files.
"""
import argparse
import ast
import json
from pathlib import Path
import sys
import tokenize

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
if (ROOT / 'packpilot_core' / 'modules').is_dir():
    sys.path.insert(0, str(ROOT / 'packpilot_core' / 'modules'))
from path_safety import reject_reparse_path


def inspect_modules(root):
    root = reject_reparse_path(Path(root).absolute())
    from signed_code_overlay import package_python_files
    from importlib.util import resolve_name
    paths = sorted([*root.glob('*.py'), *package_python_files(root)])
    def module_name(p):
        relative = p.relative_to(root)
        if relative.name == '__init__.py' and len(relative.parts) > 1:
            return '.'.join(relative.parts[:-1])
        return '.'.join(relative.with_suffix('').parts)
    names = {module_name(p) for p in paths}
    modules, errors = {}, []
    for p in paths:
        try:
            reject_reparse_path(p)
            if not p.is_file() or p.stat().st_size > 4 * 1024 * 1024:
                raise ValueError('normal Python dosyası değil veya sınırı aşıyor')
            with tokenize.open(p) as stream:
                text = stream.read()
            tree = ast.parse(text, filename=p.name)
            imports = set()
            name = module_name(p)
            package = name if p.name == '__init__.py' else name.rpartition('.')[0]
            def add_import(target):
                # Resolve the most specific local module and its package parents.
                parts = target.split('.')
                imports.update('.'.join(parts[:i]) for i in range(1, len(parts) + 1))
            dynamic = 0
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        add_import(alias.name)
                elif isinstance(node, ast.ImportFrom):
                    target = node.module or ''
                    if node.level:
                        try:
                            target = resolve_name('.' * node.level + target, package)
                        except (ImportError, ValueError):
                            continue
                    if target:
                        add_import(target)
                        for alias in node.names:
                            if alias.name != '*':
                                add_import(target + '.' + alias.name)
                elif isinstance(node, ast.Call) and (isinstance(node.func, ast.Name) and node.func.id == '__import__'
                      or isinstance(node.func, ast.Attribute) and node.func.attr == 'import_module'):
                    dynamic += 1
            modules[name] = {'lines': len(text.splitlines()),
                               'local_imports': sorted((imports & names) - {name}),
                               'dynamic_import_calls': dynamic}
        except (OSError, ValueError, SyntaxError, UnicodeError) as exc:
            errors.append({'module': p.relative_to(root).as_posix(), 'error': type(exc).__name__})
    incoming = {name: [] for name in modules}
    for name, row in modules.items():
        for target in row['local_imports']:
            if target in incoming:
                incoming[target].append(name)
    for name, row in modules.items():
        row['imported_by'] = sorted(incoming[name])
    return {'schema': 1, 'modules': modules, 'errors': errors,
            'largest': sorted(modules, key=lambda n: (-modules[n]['lines'], n))[:20],
            'no_incoming_static_import': sorted(n for n in modules if not incoming[n]),
            'deletion_authorized': False,
            'limitations': 'Kök ve tanımlı Python paketlerinin statik importları; dinamik kullanımlar ve CLI çağrıları tam çözümlenmez.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=ROOT)
    args = parser.parse_args()
    report = inspect_modules(args.source)
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return int(bool(report['errors']))


if __name__ == '__main__':
    raise SystemExit(main())
