"""A draft PR has its own journal; preview security checks are still repeated internally."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

def test_preview_and_draft_have_distinct_journals():
    source = (ROOT / 'packpilot_core/ui/settings_github_mixin.py').read_text(encoding='utf-8')
    assert "stages = (['Ön inceleme kanıtlarını yeniden doğrula'" in source
    assert "'GitHub kaynağını karşılaştır', 'Dosya değişikliklerini doğrula'" in source
    assert "'Taslak PR bağlantısını doğrula'" in source

def test_draft_keeps_security_rechecks_and_only_three_displayed_stages():
    source = (ROOT / 'src/github/local_github_pr.py').read_text(encoding='utf-8')
    assert 'verify_private_source_repository(app, expected_repository=repo)' in source
    assert 'check_upload_safety(snapshot_files' in source
    assert 'expected_preview != digest' in source
    assert 'expected_deletions != len(comparison' in source
    assert 'stage_total = 3 if upload else 4' in source
    assert "[2/3] İzole PR dalı hazırlanıyor ve değişiklikler gönderiliyor" in source
    assert "[3/3] GitHub taslak PR bağlantısı doğrulanıyor" in source
    assert '[5/6]' not in source and '[6/6]' not in source
