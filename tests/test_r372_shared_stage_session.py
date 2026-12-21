"""Shared automatic/expert journal, source identity, and approval transitions."""
from types import SimpleNamespace
from pathlib import Path

from automatic_stage_session import begin_automatic_session, record_automatic_event, mark_decision, end_automatic_session
from automatic_active_stage_journal import compact_snapshot
from workflow_substep_journal import SubstepLedger, observation_routes

class Field:
    def __init__(self, value): self.value=value
    def text(self): return self.value

class Host:
    def __init__(self, source='github', revision='a'*40):
        self.context=('kapcatch',source,'owner/Kapcatch' if source == 'github' else '/tmp/Kapcatch')
        self._expert_source_commit=revision
        self._local_source_receipt={'source_type':'local','tree_sha256':'b'*64}
        self._expert_selected_component='desktop'
        self.version=Field('1.0.0')
        self.refreshed=0
    def _expert_profile_context(self): return self.context
    def _refresh_stage_journal(self): self.refreshed+=1


def test_test_build_package_sign_are_one_continuous_live_ledger(monkeypatch):
    monkeypatch.setattr('workflow_substep_journal.store_host_journal',lambda host: True)
    host=Host()
    first=begin_automatic_session(host,'Testleri çalıştır','test',{'phase':'test'})
    assert host._expert_substep_ledger is first
    record_automatic_event(host,'PROJECT_TESTS_PASSED=1')
    assert first.events['expert-test','run'][0]=='Tamamlandı'
    second=begin_automatic_session(host,'Derle','build',{'phase':'build'})
    assert second is first
    record_automatic_event(host,'BUILD_STARTED=1')
    record_automatic_event(host,'FINAL_OUTPUT_VERIFIED=1')
    assert first.events['expert-package','integrity'][0]=='Tamamlandı'
    record_automatic_event(host,'SIGNING_STAGE=signing')
    assert host._automatic_live_route=='expert-sign'
    assert host.refreshed>=3


def test_changing_github_commit_resets_current_live_view(monkeypatch):
    monkeypatch.setattr('workflow_substep_journal.store_host_journal',lambda host: True)
    host=Host()
    first=begin_automatic_session(host,'Testleri çalıştır')
    record_automatic_event(host,'PROJECT_TESTS_PASSED=1')
    host._expert_source_commit='c'*40
    second=begin_automatic_session(host,'Derle')
    assert second is first  # Source-scoped host object is shared, not copied.
    assert ('expert-test','run') not in second.events


def test_local_content_change_invalidates_stage_view(monkeypatch):
    monkeypatch.setattr('workflow_substep_journal.store_host_journal',lambda host: True)
    host=Host(source='computer')
    first=begin_automatic_session(host,'Testleri çalıştır')
    record_automatic_event(host,'PROJECT_TESTS_PASSED=1')
    host._local_source_receipt={'source_type':'local','tree_sha256':'c'*64}
    second=begin_automatic_session(host,'Derle')
    assert second is first
    assert ('expert-test','run') not in second.events


def test_approval_and_release_type_remain_distinct(monkeypatch):
    monkeypatch.setattr('workflow_substep_journal.store_host_journal',lambda host: True)
    host=Host()
    begin_automatic_session(host,'Yayın')
    assert mark_decision(host,'mode','İşlem bekleniyor','Tür seçilmeli')
    assert mark_decision(host,'mode','Tamamlandı','İlk yayın')
    rows={row['key']: row for row in compact_snapshot(host._automatic_live_ledger,'expert-release')['rows']}
    assert rows['mode']['status']=='Tamamlandı'
    assert rows['approval']['status']=='Bekliyor'
    assert mark_decision(host,'approval','İşlem bekleniyor','Onay ekranı açıldı')
    assert next(row['status'] for row in compact_snapshot(host._automatic_live_ledger,'expert-release')['rows'] if row['key']=='approval')=='İşlem bekleniyor'
    assert mark_decision(host,'approval','Tamamlandı','Kullanıcı onayı verildi')
    rows={row['key']: row for row in compact_snapshot(host._automatic_live_ledger,'expert-release')['rows']}
    assert rows['approval']['status']=='Tamamlandı'


def test_no_unsafe_success_from_unknown_output():
    host=Host()
    ledger=begin_automatic_session(host,'Derle')
    assert record_automatic_event(host,'unrelated generic stdout') == ()
    assert ledger.events=={}


def test_dialog_routes_approval_to_approval_not_mode():
    dialog=Path(__file__).resolve().parents[1]/'src/ui/release_preparation_dialog.py'
    data=dialog.read_text(encoding='utf-8')
    assert "key='approval'" in data
    assert 'publication_choice(host, \'Tamamlandı\', \'İlk yayın\'' in data


def test_failed_worker_does_not_stay_running_or_gain_success(monkeypatch):
    monkeypatch.setattr('workflow_substep_journal.store_host_journal',lambda host: True)
    host=Host(); begin_automatic_session(host,'Derleme')
    record_automatic_event(host,'BUILD_STARTED=1')
    assert end_automatic_session(host,1)
    assert host._automatic_live_ledger.events['expert-build','run'][0]=='Başarısız'

def test_successful_exit_is_not_signature_or_receipt(monkeypatch):
    monkeypatch.setattr('workflow_substep_journal.store_host_journal',lambda host: True)
    host=Host(); begin_automatic_session(host,'İmzalama')
    record_automatic_event(host,'SIGNING_STAGE=signing')
    assert end_automatic_session(host,0)
    assert host._automatic_live_ledger.events['expert-sign','sign'][0]=='Bekliyor'
    assert ('expert-sign','verify') not in host._automatic_live_ledger.events


def test_repeat_worker_heartbeat_does_not_rerender_or_write(monkeypatch):
    written=[]
    monkeypatch.setattr('workflow_substep_journal.store_host_journal',lambda host: written.append(1))
    host=Host(); begin_automatic_session(host,'Derleme')
    assert record_automatic_event(host,'BUILD_STARTED=1') == ('expert-build',)
    assert record_automatic_event(host,'BUILD_STARTED=1') == ()
    assert written == [1]
    assert host.refreshed == 1
