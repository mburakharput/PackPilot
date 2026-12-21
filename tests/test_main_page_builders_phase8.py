"""Protect the large UI extraction without requiring a graphical runtime."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _module(name):
    return ast.parse((ROOT / name).read_text(encoding='utf-8'))


def _class(module, name):
    return next(node for node in module.body if isinstance(node, ast.ClassDef) and node.name == name)


def test_live_main_inherits_page_builder_mixin():
    tree = _module('main.py')
    main = _class(tree, 'MainWindow')
    assert any(isinstance(base, ast.Name) and base.id == 'MainPageBuildersMixin' for base in main.bases)
    assert any(isinstance(node, ast.ImportFrom) and node.module == 'main_page_builders'
               and any(alias.name == 'MainPageBuildersMixin' for alias in node.names)
               for node in tree.body)


def test_all_three_large_builder_methods_retain_exact_names_and_calls():
    main = (ROOT / 'main.py').read_text(encoding='utf-8')
    builder = _class(_module('src/ui/main_page_builders.py'), 'MainPageBuildersMixin')
    methods = {node.name: node for node in builder.body if isinstance(node, ast.FunctionDef)}
    for name in ('_build_automatic_home', '_reflow_workflow_steps', '_build_settings_page'):
        assert name in methods
        assert methods[name].args.args[0].arg == 'self'
        assert f'self.{name}(' in main


def test_source_widgets_relocated_without_main_import_cycle():
    tree = _module('src/ui/source_drop_widgets.py')
    classes = {node.name for node in tree.body if isinstance(node, ast.ClassDef)}
    assert {'ProjectSourceField', 'AutomaticSourceDropField', 'AutomaticSourceDropPage'} <= classes
    for filename in ('src/ui/main_page_builders.py', 'src/ui/source_drop_widgets.py'):
        assert not any(isinstance(n, ast.ImportFrom) and n.module == 'main'
                       for n in ast.walk(_module(filename)))


def test_page_builder_methods_do_not_implement_remote_writes():
    text = (ROOT / 'src/ui/main_page_builders.py').read_text(encoding='utf-8')
    for command in ('gh pr merge', 'gh pr create', 'git push', 'git reset --hard'):
        assert command not in text


def test_modules_compile():
    for filename in ('main.py', 'src/ui/main_page_builders.py', 'src/ui/source_drop_widgets.py'):
        compile((ROOT / filename).read_text(encoding='utf-8'), filename, 'exec')
