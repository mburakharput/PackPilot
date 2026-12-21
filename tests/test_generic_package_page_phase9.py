"""Regression guards for the large generic packaging page extraction."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _tree(name):
    return ast.parse((ROOT / name).read_text(encoding='utf-8'))


def _cls(tree, name):
    return next(x for x in tree.body if isinstance(x, ast.ClassDef) and x.name == name)


def test_page_mixin_is_live_and_source_has_no_cycle():
    main_tree = _tree('main.py')
    main = _cls(main_tree, 'MainWindow')
    assert any(isinstance(b, ast.Name) and b.id == 'GenericPackagePageMixin' for b in main.bases)
    assert any(isinstance(n, ast.ImportFrom) and n.module == 'generic_package_page'
               and any(a.name == 'GenericPackagePageMixin' for a in n.names)
               for n in main_tree.body)
    extracted = _tree('src/packaging/generic_package_page.py')
    assert not any(isinstance(n, ast.ImportFrom) and n.module == 'main'
                   for n in ast.walk(extracted))


def test_builder_present_only_in_page_owner():
    main = _cls(_tree('main.py'), 'MainWindow')
    page = _cls(_tree('src/packaging/generic_package_page.py'), 'GenericPackagePageMixin')
    assert not any(isinstance(n, ast.FunctionDef) and n.name == '_open_generic_package' for n in main.body)
    methods = [n for n in page.body if isinstance(n, ast.FunctionDef) and n.name == '_open_generic_package']
    assert len(methods) == 1
    assert 'automatic' in [p.arg for p in methods[0].args.kwonlyargs]
    assert 'release_source' in [p.arg for p in methods[0].args.kwonlyargs]


def test_source_selection_keeps_review_and_requires_explicit_start():
    source = (ROOT / 'src/packaging/generic_package_page.py').read_text(encoding='utf-8')
    for expected in ('ProjectSourceField()', 'refresh_readiness', 'self._start_generic_package(',
                     'self._expert_profile_context()', 'self._mark_primary_navigation('):
        assert expected in source
    assert 'git push' not in source
    assert 'gh pr merge' not in source
    assert 'gh release create' not in source


def test_build_source_includes_new_module():
    packaging = (ROOT / 'src/packaging/packpilot_package.py').read_text(encoding='utf-8')
    assert "source.glob('*.py')" in packaging
    for filename in ('main.py', 'src/packaging/generic_package_page.py', 'src/ui/main_page_builders.py'):
        compile((ROOT / filename).read_text(encoding='utf-8'), filename, 'exec')
