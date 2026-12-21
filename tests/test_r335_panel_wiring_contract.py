from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_passive_check_probes_only_after_verified_full_release():
    source = (ROOT / 'src/ui/app_update_panel.py').read_text(encoding='utf-8')
    assert "result = check(self.root / 'update-policy.json', current)" in source
    assert 'if result is not None:' in source
    assert 'result[\'delta\'] = inspect_delta_release(' in source
    assert "result.get('release_assets', [])" in source
    assert "result['delta_error'] = str(exc)" in source


def test_delta_is_never_installed_or_launched_from_panel():
    source = (ROOT / 'src/ui/app_update_panel.py').read_text(encoding='utf-8')
    assert 'apply_after_shutdown(' not in source
    assert 'stage_delta_candidate(' not in source
    assert "getattr(sys, 'frozen', False)" in source
    assert 'launch_managed_setup(' in source


def test_full_release_preserves_exact_asset_names_for_delta_check():
    source = (ROOT / 'src/publishing/secure_update.py').read_text(encoding='utf-8')
    assert "'release_assets': names" in source
