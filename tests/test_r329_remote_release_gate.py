"""r329: release existence is checked before starting automatic/expert work."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_remote_release_status_detection():
    from draft_resume_preflight import matching_remote_releases
    records = [
        {'version': '1.3.26', 'draft': True, 'tag': 'App-v1.3.26'},
        {'version': '1.3.26', 'draft': False, 'tag': 'App-v1.3.26-published'},
        {'version': '1.3.25', 'draft': False, 'tag': 'App-v1.3.25'},
    ]
    assert matching_remote_releases('1.3.26', records) == records[:2]
    assert matching_remote_releases('1.3.27', records) == []
    assert matching_remote_releases('', records) == []


def test_worker_returns_published_and_draft_and_never_falls_through_on_error():
    worker = (ROOT / 'src/publishing/draft_resume_preflight.py').read_text('utf8')
    ast.parse(worker)
    assert 'matching_remote_releases(self.version, records)' in worker
    assert 'self.completed.emit(self.app, self.version, releases, candidates,' in worker
    assert "self.completed.emit(self.app, self.version, [], [], str(exc)[:450])" in worker


def test_published_version_blocks_fresh_build_and_writes_detailed_log():
    main = (ROOT / 'main.py').read_text('utf8')
    ast.parse(main)
    handler = main.split('    def _finish_existing_draft_lookup(', 1)[1].split('    def _remember_automatic_build(', 1)[0]
    assert "published = [item for item in releases if not item.get('draft')]" in handler
    assert "'Bu sürüm zaten yayımlanmış'" in handler
    assert "'Yayın ön kontrolü:" in handler
    assert 'if published:' in handler
    assert "f'yayın ID={record.get(\"id\")}" in handler
    assert 'return\n        if releases:' in handler
    assert 'matches = [(record, paths[0])' in handler
    assert "if error:" in handler
    assert "'Taslak kontrolü yapılamadı'" in handler


def test_key_directory_recurses_without_following_links():
    source = (ROOT / 'src/signing/signing_key_directory.py').read_text('utf8')
    assert 'pending = [(directory, 0)]' in source
    assert 'is_junction' in source
    assert "if is_link or is_junction:" in source
