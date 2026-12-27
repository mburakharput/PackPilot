"""Real source manifest discovery without registration or invented tests."""
from pathlib import Path
import pytest
from technology_detection import detect_project
from test_recipes import describe, NoTestRecipe
from expert_recipe_preview import preview


def test_unknown_rust_project_recognized_and_test_plan(tmp_path):
    (tmp_path / 'Cargo.toml').write_text('[package]\nname="brand_new"\nversion="0.1.0"\n', encoding='utf-8')
    (tmp_path / 'Cargo.lock').write_text('version = 3\n', encoding='utf-8')
    folder = tmp_path / 'src'; folder.mkdir()
    (folder / 'lib.rs').write_text('#[test] fn works() {}\n', encoding='utf-8')
    tech = detect_project(tmp_path)
    assert tech['primary'] == 'rust'
    recipe = describe(tmp_path, 'generic-project', '0.1.0')
    assert recipe['mode'] == 'cargo-tests'
    assert recipe['commands'] == [['cargo', 'test', '--locked']]
    assert 'Cargo.toml' in recipe['fingerprints']
    assert preview(tmp_path)['tests'] == 'cargo-tests'


def test_unknown_go_project_recognized_and_test_plan(tmp_path):
    (tmp_path / 'go.mod').write_text('module example.org/example\ngo 1.24\n', encoding='utf-8')
    (tmp_path / 'module_test.go').write_text('package example\n', encoding='utf-8')
    assert detect_project(tmp_path)['primary'] == 'go'
    recipe = describe(tmp_path, 'generic-project', '0.1.0')
    assert recipe['mode'] == 'go-tests'
    assert recipe['commands'] == [['go', 'test', './...']]
    assert 'module_test.go' in recipe['fingerprints']


def test_go_without_real_tests_rejected_instead_of_invented(tmp_path):
    (tmp_path / 'go.mod').write_text('module example.org/example\n', encoding='utf-8')
    (tmp_path / 'main.go').write_text('package main\n', encoding='utf-8')
    with pytest.raises(NoTestRecipe, match='test.go'):
        describe(tmp_path, 'generic-project', '')


def test_modifying_source_invalidates_discovered_recipe_fingerprint(tmp_path):
    (tmp_path / 'Cargo.toml').write_text('[package]\nname="app"\nversion="0.1.0"\n', encoding='utf-8')
    folder=tmp_path/'src'; folder.mkdir()
    entry=folder/'lib.rs'; entry.write_text('fn test() {}', encoding='utf-8')
    before=describe(tmp_path, 'generic-project', '')
    entry.write_text('fn changed() {}', encoding='utf-8')
    after=describe(tmp_path, 'generic-project', '')
    assert before != after
