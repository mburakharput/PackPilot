from source_intelligence_summary import evidence_summary


def test_unavailable_and_untrusted_snapshots():
    assert 'geçerli önizleme yok' in evidence_summary(None)
    assert 'geçerli önizleme yok' in evidence_summary({'execution_authorized': True})
    assert 'kullanılamıyor' in evidence_summary({'execution_authorized': False, 'capabilities': {}})


def test_static_summary_is_display_only():
    source = {'execution_authorized': False, 'technology': 'Python / Qt',
              'capabilities': {'groups': {'build': [{'field': 'x'}], 'source': [{'field': 'y'}]}},
              'conflicts': {'name': ['a','b']}}
    text = evidence_summary(source)
    assert '2 statik kanıt' in text and 'Python / Qt' in text
    assert '1 çelişki' in text and 'yayın onayı değildir' in text


def test_source_markup_not_rendered():
    text = evidence_summary({'execution_authorized': False, 'technology': '<b>Fake</b>',
                             'capabilities': {'groups': {'x': []}}})
    assert '<' not in text and '>' not in text


def test_bounded_summary_ignores_bad_group_rows():
    source = {'execution_authorized': False, 'capabilities': {'groups': {'x': 'not-list', 'y': [1]*500}}}
    assert '120 statik kanıt' in evidence_summary(source)
