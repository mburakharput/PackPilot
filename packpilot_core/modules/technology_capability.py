"""Eight independent capability checks, deliberately not a success percentage.

Only static plan observations can be reported here. Runtime acceptance must
come from independent backend verification, not from a preview or a boolean
supplied by a source manifest.
"""
from collections.abc import Mapping

LEVELS = ('Teknoloji tanıma', 'Proje analizi', 'Test tarifi', 'Derleme tarifi',
          'Paketleme adaptörü', 'Windows derlemesi', 'Temiz Windows kurulumu',
          'Güvenli yayın ve güncelleme')
# Existing candidate kinds are not interchangeable with verified Setup outputs.
# A candidate plan alone does not prove the actual installer adapter works.


def _row(level, state, reason):
    return {'level': level, 'label': LEVELS[level-1], 'state': state, 'reason': reason}


def static_capabilities(technology, candidate, test_recipe=None):
    technology = technology if isinstance(technology, Mapping) else {}
    candidate = candidate if isinstance(candidate, Mapping) else {}
    test_recipe = test_recipe if isinstance(test_recipe, Mapping) else {}
    known = technology.get('primary') not in (None, '', 'unknown', 'multiple')
    analyzed = known and bool(technology.get('evidence')) and not technology.get('issues')
    tests = bool(test_recipe.get('commands') and test_recipe.get('mode'))
    planned = (analyzed and candidate.get('technology') == technology.get('primary')
               and candidate.get('candidate_only') is True and bool(candidate.get('steps'))
               and bool(candidate.get('output_kind')) and not candidate.get('issues')
               and not candidate.get('selection_required'))
    rows = [
        _row(1, 'observed' if known else 'unresolved', 'Tekil ana teknoloji' if known else 'Tekil teknoloji belirlenemedi'),
        _row(2, 'observed' if analyzed else 'unresolved', 'Statik kaynak kanıtı' if analyzed else 'Kaynak kanıtı/çelişki kontrolü gerekli'),
        _row(3, 'planned' if tests else 'unresolved', 'Test komutları tarif edildi; çalıştırılmadı' if tests else 'Test tarifi doğrulanmadı'),
        _row(4, 'planned' if planned else 'unresolved', 'Aday derleme komutları tarif edildi; çalıştırılmadı' if planned else 'Derleme tarifi veya hedef seçimi gerekli'),
        _row(5, 'unverified', 'Aday çıktı türü mevcut; paketleme motoru bağımsız doğrulanmalı' if planned else 'Paketleme adaptörü doğrulanmadı'),
    ]
    rows.extend(_row(level, 'unverified', 'Gerçek ortamdan bağımsız kabul kanıtı gerekli') for level in (6, 7, 8))
    return {'schema': 1, 'levels': rows, 'execution_authorized': False, 'publish_authorized': False}
