"""r265: source failures must never disappear into a blank operation journal."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path
from urllib.error import HTTPError, URLError
import source_inspection_worker as worker

ROOT = Path(__file__).resolve().parents[2]


def test_github_access_failures_distinguish_codes_without_raw_url_or_tokens():
    for code, expected in ((401, 'GH_AUTH'), (403, 'GH_FORBIDDEN'), (404, 'GH_NOT_FOUND')):
        secret = 'example_secret_should_not_be_logged'  # Synthetic URL text, not a GitHub token signature
        original = HTTPError('https://example.invalid/' + secret, code, secret, {}, None)
        try:
            raise ValueError('GitHub bilgileri okunamadı') from original
        except ValueError as exc:
            result = worker.inspect_source_safely(('a', 'github', 'org/app'),
                lambda *a, **kw: (_ for _ in ()).throw(exc), ('name', 'version'))
        assert result['_inspection_code'] == expected
        assert result['_inspection_stage']
        assert secret not in str(result)
        assert result['_inspection_error']


def test_network_timeout_tree_and_manifest_are_distinct():
    examples = [(TimeoutError('private'), 'GH_TIMEOUT'),
                (URLError('private'), 'GH_NETWORK'),
                (ValueError('Depo kök ağacı eksik'), 'GH_TREE'),
                (ValueError('Proje bilgi dosyası okunamadı'), 'GH_MANIFEST')]
    for exc, expected in examples:
        result = worker.inspect_source_safely(('a','github','org/app'),
            lambda *a, **kw: (_ for _ in ()).throw(exc), ('name',))
        assert result['_inspection_code'] == expected
        assert 'private' not in str(result)


def test_expert_ui_records_source_result_and_shows_actual_reason():
    actions = (ROOT / 'src/packaging/expert_profile_actions.py').read_text(encoding='utf8')
    stage = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf8')
    main = read_window_sources(contract_anchor(__file__))
    assert 'def _record_source_inspection_event' in actions
    assert "self._record_source_inspection_event('HATA · '" in actions
    assert "_expert_source_error_detail" in stage
    assert "_source_inspection_events" in main
    assert "_source_inspection_journal_active" in main
    assert "self.log.setPlainText('\\n'.join(self._source_inspection_events))" in main


def test_successful_source_inspection_not_marked_failed():
    result = worker.inspect_source_safely(('a','github','org/app'),
        lambda *a, **kw: {'name': 'app', '_commit': 'a'*40}, ('name',))
    assert '_inspection_error' not in result
