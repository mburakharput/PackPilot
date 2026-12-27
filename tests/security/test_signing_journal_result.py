"""Regressions: source ZIP is never confused with Setup; summary stays accurate."""
import json
from pathlib import Path
import pytest
from operation_result_summary import stage_summary, automatic_result_text, compact_result_display


def test_source_and_version_have_distinct_journal_titles():
    messages = ['[1] Yerel kaynak hazırlanıyor', '[2] Kaynakları ve sürümü doğrula',
                '[3] Uygulama testlerini çalıştır']
    result = stage_summary(messages, None, ['a', 'b', 'c', 'd', 'e'])
    assert len(result) == 5
    assert result[0]['title'] == 'Kaynakları hazırla ve kontrol et'
    assert result[1]['title'] == 'Kaynak kimliğini ve sürümü doğrula'
    assert result[2]['status'] == 'Çalışıyor'


def test_verified_source_zip_does_not_claim_setup():
    payload = {'artifact': 'C:/safe/Package-Pilotage-1.3.24-Yerel.zip', 'sha256': 'a' * 64}
    lines = ['FINAL_OUTPUT_VERIFIED=' + json.dumps(payload),
             'OTOMATİK AKIŞ DURDURULDU: Kaynak ZIP paketi Windows Setup değildir.']
    text = automatic_result_text(application='PackPilot', version='1.3.24',
        operation='Test -> Setup', exit_code=1, messages=lines)
    assert 'Kaynak ZIP (Setup değil)' in text
    assert 'Önce gerçek EXE/Setup' in text
    assert 'Güvenlik imzası: Atlandı' in text
    assert 'Yayın durumu: Atlandı' in text
    assert 'SHA-256 ' + 'a' * 64 in text


def test_source_zip_sign_fails_before_invalidating_job(monkeypatch, tmp_path):
    import common_job_sign
    calls = []
    monkeypatch.setattr(common_job_sign, 'validate', lambda path: (tmp_path, {'app': 'packpilot'}))
    monkeypatch.setattr(common_job_sign, 'state', lambda path: {'steps': {'build': {'receipt': {'kind': 'source-zip'}, 'artifact': 'x.zip'}}})
    monkeypatch.setattr(common_job_sign, 'invalidate', lambda *args: calls.append(args))
    with pytest.raises(ValueError, match='Windows Setup'):
        common_job_sign.execute(tmp_path, tmp_path / 'config.json', tmp_path / 'public.pem')
    assert not calls


def test_compact_display_keeps_all_sha_evidence():
    original = 'PackPilot · Sürüm 1.3.24\nPaket dosyası: SHA-256 ' + 'f'*64 + '\nSorun: Paket yok\nSonraki adım: Yeniden dene'
    readable = compact_result_display(original)
    assert 'f'*64 in readable
    assert all(line in readable for line in original.splitlines())
