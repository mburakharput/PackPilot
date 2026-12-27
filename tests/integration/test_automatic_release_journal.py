"""No Qt required: automatic publication journal must remain fail-closed."""
import json
from automatic_release_journal import completed_prefix, compose, verified_universal_stage
from operation_result_summary import stage_summary


def test_only_completed_build_steps_carry_forward():
    stages = [{'title': 'Kaynak', 'status': 'Tamamlandı'},
              {'title': 'Derleme', 'status': 'Tamamlandı'},
              {'title': 'İmza', 'status': 'Bekliyor'},
              {'title': 'Yayın', 'status': 'Başarısız'}]
    assert completed_prefix(stages) == ('Kaynak', 'Derleme')


def test_consent_waits_before_advancing_and_is_not_completed():
    prefix = ('Kaynak doğrulandı', 'Derleme tamamlandı')
    shown = compose([], prefix, waiting=('Yayın hazırlığı ve onay', 'Bekliyor'))
    assert [x['status'] for x in shown] == ['Tamamlandı', 'Tamamlandı', 'Bekliyor']
    assert [x['number'] for x in shown] == [1, 2, 3]
    cancelled = compose([], prefix, waiting=('Son yayın onayı', 'Durduruldu'))
    assert cancelled[-1]['status'] == 'Durduruldu'


def test_draft_backend_stage_advances_only_on_next_stage_or_success():
    plan = ('Setup kanıtları', 'Güven anahtarı', 'İmzala', 'Taslağı yükle', 'Uzak doğrulama')
    working = stage_summary(['[1] Setup kanıtları', '[2] Güven anahtarı'], None, plan)
    assert [x['status'] for x in working] == [
        'Tamamlandı', 'Çalışıyor', 'Bekliyor', 'Bekliyor', 'Bekliyor']
    failed = stage_summary(['[1] Setup kanıtları', '[2] Güven anahtarı'], 1, plan)
    assert failed[1]['status'] == 'Başarısız'
    assert all(x['status'] != 'Tamamlandı' for x in failed[2:])


def test_draft_and_publish_receipts_are_independent():
    base = {'app': 'app', 'version': '1.0.0', 'verified': True, 'draft': True}
    marker = 'UNIVERSAL_RELEASE_VERIFIED=' + json.dumps(base)
    assert verified_universal_stage([marker], app='app', version='1.0.0', draft=True)
    assert not verified_universal_stage([marker], app='app', version='1.0.0', draft=False)
    assert not verified_universal_stage([marker], app='wrong', version='1.0.0', draft=True)
    assert not verified_universal_stage([marker], app='app', version='2.0.0', draft=True)
    assert not verified_universal_stage(['UNIVERSAL_RELEASE_VERIFIED={broken'], app='app', version='1.0.0', draft=True)
    published = 'UNIVERSAL_RELEASE_VERIFIED=' + json.dumps({**base, 'draft': False})
    assert verified_universal_stage([published], app='app', version='1.0.0', draft=False)
