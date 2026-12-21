import json
import subprocess
from types import SimpleNamespace

import pytest


def test_ci_check_read_only(monkeypatch):
    import github_pr_gate
    from test_center_extra_checks import github_pr_status
    monkeypatch.setattr(github_pr_gate, 'read_pr', lambda app, number: (
        'owner/project', {'title': 'Fix', 'state': 'OPEN', 'isDraft': False,
                          'headRefOid': 'a'*40, 'statusCheckRollup': [
                          {'name': 'Unit', 'conclusion': 'SUCCESS'}]}, True, []))
    result = github_pr_status('project', 2)
    assert 'CI kontrolü sayısı: 1' in result
    assert 'PR birleştirilmedi' in result


def test_process_snapshot_never_starts_application():
    from test_center_extra_checks import process_snapshot
    class Process:
        def __init__(self, pid):
            assert pid == 123
        def cpu_percent(self, interval):
            assert interval == .2
            return 3.5
        def memory_info(self):
            return SimpleNamespace(rss=10485760)
    assert '10.0 MiB' in process_snapshot(123, psutil_module=SimpleNamespace(Process=Process))
    with pytest.raises(ValueError):
        process_snapshot(0)


def test_preflight_with_verified_receipt(tmp_path, monkeypatch):
    import build_receipt
    from test_center_extra_checks import package_preflight
    artifact = tmp_path/'setup.exe'
    artifact.write_bytes(b'example')
    receipt = tmp_path/'paket-kaydi.json'
    receipt.write_text(json.dumps({'schema': 2}), encoding='utf-8')
    monkeypatch.setattr(build_receipt,'verify_receipt',lambda path,data: {'app':'Demo','version':'1.2.3'})
    result = package_preflight(artifact,receipt)
    assert 'Demo' in result
    assert 'Yayın yetkisi verilmedi' in result
    with pytest.raises(ValueError):
        package_preflight(tmp_path/'missing.exe',receipt)


def test_test_center_cards_now_have_real_entry_points():
    from pathlib import Path
    text = (Path(__file__).parents[1]/'src/ui/test_center_workspace.py').read_text(encoding='utf-8')
    assert "_open_extra_check_area(host, route)" in text
    assert 'Bağımsız test uygulaması henüz hazırlanmadı' not in text
