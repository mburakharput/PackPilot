"""Resolve a small declarative subset of PyInstaller paths without evaluation."""
import ast
import posixpath
from pathlib import PurePosixPath


def spec_path(expression, tree, spec, files):
    parent = PurePosixPath(spec).parent.as_posix()
    assigned = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            assigned[node.id] = assigned.get(node.id, 0) + 1

    def resolve(node, depth=0):
        if depth > 20:
            return None
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value.replace('\\', '/')
        if isinstance(node, ast.Name):
            if node.id == 'SPECPATH':
                return parent
            if node.id == '__file__':
                return spec
            declarations = [item for item in tree.body if isinstance(item, ast.Assign)
                            and len(item.targets) == 1 and isinstance(item.targets[0], ast.Name)
                            and item.targets[0].id == node.id and item.lineno < node.lineno]
            if assigned.get(node.id) == 1 and len(declarations) == 1:
                return resolve(declarations[0].value, depth + 1)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            left, right = resolve(node.left, depth + 1), resolve(node.right, depth + 1)
            if left is not None and right is not None and not PurePosixPath(right).is_absolute():
                return left.rstrip('/') + '/' + right
        if isinstance(node, ast.Attribute) and node.attr == 'parent':
            value = resolve(node.value, depth + 1)
            if value is not None:
                return PurePosixPath(value).parent.as_posix()
        if isinstance(node, ast.Call) and not node.keywords:
            if isinstance(node.func, ast.Name) and node.func.id in ('str', 'Path') and len(node.args) == 1:
                return resolve(node.args[0], depth + 1)
            if isinstance(node.func, ast.Attribute) and node.func.attr == 'resolve' and not node.args:
                return resolve(node.func.value, depth + 1)
        return None

    value = resolve(expression)
    if not isinstance(value, str) or len(value) > 320 or any(char in value for char in ':\x00'):
        return ''
    # Plain relative strings are relative to either the spec or build root;
    # accept only a unique existing answer, never a guessed working directory.
    candidates = {posixpath.normpath(value)}
    if isinstance(expression, ast.Constant):
        candidates.add(posixpath.normpath(parent + '/' + value))
    matches = {name for name in candidates if name in files and not PurePosixPath(name).is_absolute()
               and '..' not in PurePosixPath(name).parts}
    return next(iter(matches)) if len(matches) == 1 else ''


def spec_entry(files, text, spec, product=''):
    try:
        tree = ast.parse(text)
        if sum(1 for _ in ast.walk(tree)) > 30000:
            return ''
        analyses = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name) and node.func.id == 'Analysis' and node.args]
        if len(analyses) > 1:
            normalize = lambda value: ''.join(char for char in value.casefold() if char.isalnum())
            executables = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
                           and isinstance(node.func, ast.Name) and node.func.id == 'EXE']
            matching = [node for node in executables if any(key.arg == 'name' and isinstance(key.value, ast.Constant)
                        and isinstance(key.value.value, str) and product
                        and normalize(key.value.value) == normalize(product) for key in node.keywords)]
            if not matching:
                matching = [node for node in executables if any(key.arg == 'exclude_binaries'
                            and isinstance(key.value, ast.Constant) and key.value.value is True for key in node.keywords)]
            if len(matching) != 1:
                return ''
            references = {node.value.id for node in matching[0].args if isinstance(node, ast.Attribute)
                          and node.attr == 'scripts' and isinstance(node.value, ast.Name)}
            analyses = [node.value for node in tree.body if isinstance(node, ast.Assign)
                        and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
                        and node.targets[0].id in references and node.value in analyses]
        if len(analyses) != 1 or not isinstance(analyses[0].args[0], (ast.List, ast.Tuple)):
            return ''
        scripts = analyses[0].args[0].elts
        return spec_path(scripts[0], tree, spec, files) if len(scripts) == 1 else ''
    except (SyntaxError, ValueError, RecursionError):
        return ''
