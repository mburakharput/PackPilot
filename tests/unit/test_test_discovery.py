from test_center_runner import discover_tests


def test_discovery_omits_empty_stub_but_retains_real_tests(tmp_path):
    (tmp_path / 'test_empty.py').write_text('"""placeholder"""\n', encoding='utf-8')
    (tmp_path / 'test_real.py').write_text('def test_works():\n    assert True\n', encoding='utf-8')
    paths = [row['path'] for row in discover_tests(tmp_path)]
    assert paths == ['test_real.py']


def test_discovery_keeps_syntax_failures_and_unittest(tmp_path):
    (tmp_path / 'test_bad.py').write_text('def test_broken(\n', encoding='utf-8')
    (tmp_path / 'test_unittest.py').write_text('from unittest import TestCase\nclass Example(TestCase):\n  def test_x(self): pass\n', encoding='utf-8')
    paths = {row['path'] for row in discover_tests(tmp_path)}
    assert paths == {'test_bad.py', 'test_unittest.py'}
