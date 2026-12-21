from pathlib import Path
import json
from workflow_substep_journal import (
    SubstepLedger, source_bound_identity, persist_presentation,
    restore_presentation, _journal_path, observation_routes,
)


def github_identity(sha='a'*40):
    return source_bound_identity(('kapcatch', 'github', 'mburakharput/Kapcatch'), commit=sha,
                                 version='1.0.0')


def local_identity(sha='b'*64):
    return source_bound_identity(('kapcatch', 'computer', 'C:/sources/Kapcatch'),
                                 local_receipt={'source_type': 'local', 'tree_sha256': sha},
                                 version='1.0.0')


def test_restores_github_history_but_not_active_worker(tmp_path):
    identity = github_identity()
    ledger = SubstepLedger(); ledger.bind(identity)
    ledger.set('expert-test', 'run', 'Çalışıyor', 'pytest çalışıyor')
    ledger.set('expert-config', 'technology', 'Tamamlandı', 'Algılandı')
    assert persist_presentation(ledger, tmp_path)
    fresh = SubstepLedger()
    assert restore_presentation(fresh, tmp_path, identity)
    assert fresh.rows('expert-test')[0]['status'] == 'Durduruldu'
    assert fresh.rows('expert-config')[0]['status'] == 'Tamamlandı'
    assert fresh.rows('expert-config')[0]['detail'].startswith('Önceki oturum:')


def test_changes_to_commit_component_or_version_isolate(tmp_path):
    identity = github_identity()
    ledger = SubstepLedger(); ledger.bind(identity)
    ledger.set('expert-build', 'receipt', 'Tamamlandı')
    assert persist_presentation(ledger, tmp_path)
    for different in (github_identity('c'*40), (*identity[:-1], '1.0.1'), (*identity[:-2], 'desktop', identity[-1])):
        restored = SubstepLedger()
        assert not restore_presentation(restored, tmp_path, different)
        assert restored.rows('expert-build')[2]['status'] == 'Bekliyor'


def test_local_content_bound_and_github_separate(tmp_path):
    for identity in (local_identity(), github_identity()):
        ledger = SubstepLedger(); ledger.bind(identity)
        ledger.set('expert-source','inspect','Tamamlandı')
        assert persist_presentation(ledger,tmp_path)
    assert _journal_path(tmp_path, local_identity()) != _journal_path(tmp_path, github_identity())
    assert not restore_presentation(SubstepLedger(), tmp_path, local_identity('c'*64))


def test_unverified_sources_never_persist(tmp_path):
    identities = [source_bound_identity(('kapcatch','github','o/r')),
                  source_bound_identity(('kapcatch','computer','C:/foo'))]
    for identity in identities:
        ledger = SubstepLedger(); ledger.bind(identity)
        ledger.set('expert-source','inspect','Tamamlandı')
        assert not persist_presentation(ledger,tmp_path)
        assert not restore_presentation(SubstepLedger(),tmp_path,identity)
    assert list(tmp_path.iterdir()) == []


def test_tampering_invalid_or_foreign_history_rejected(tmp_path):
    identity=github_identity()
    ledger=SubstepLedger(); ledger.bind(identity)
    ledger.set('expert-sign','sign','Tamamlandı')
    persist_presentation(ledger,tmp_path)
    path=_journal_path(tmp_path,identity)
    data=json.loads(path.read_text())
    data['events'][0]['key']='approval-not-real'
    path.write_text(json.dumps(data))
    assert not restore_presentation(SubstepLedger(),tmp_path,identity)
    data['events'][0]['key']='sign'
    data['authority']='publish-now'
    path.write_text(json.dumps(data))
    assert not restore_presentation(SubstepLedger(),tmp_path,identity)


def test_symlink_snapshot_rejected(tmp_path):
    identity=github_identity()
    victim=tmp_path/'safe.json'; victim.write_text('{}')
    link=_journal_path(tmp_path,identity)
    link.symlink_to(victim)
    ledger=SubstepLedger(); ledger.bind(identity)
    assert not restore_presentation(ledger,tmp_path,identity)
    import pytest
    with pytest.raises(ValueError):
        persist_presentation(ledger,tmp_path)


def test_waiting_user_decision_survives_restart_without_approval(tmp_path):
    identity=github_identity()
    ledger=SubstepLedger(); ledger.bind(identity)
    ledger.set('expert-release','mode','İşlem bekleniyor','İlk yayın/güncelleme')
    persist_presentation(ledger,tmp_path)
    restored=SubstepLedger()
    assert restore_presentation(restored,tmp_path,identity)
    assert restored.rows('expert-release')[2]['status']=='İşlem bekleniyor'
    assert restored.rows('expert-release')[3]['status']=='Bekliyor'


def test_durable_history_is_not_authorization_receipt():
    source=Path(__file__).resolve().parents[1]
    text=(source/'src/publishing/workflow_substep_journal.py').read_text(encoding='utf-8')
    assert 'authority' in text and 'display-only' in text
    handlers = (source/'src/runner/worker_event_handlers.py').read_text(encoding='utf-8')
    assert 'persist_presentation' in handlers or 'store_host_journal' in handlers
