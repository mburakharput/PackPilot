"""Local manifest edits must not be hidden by a root-stat cache hit."""
import json
from source_intelligence_worker import SourceIntelligenceWorker


def test_nested_manifest_edit_is_seen_without_manual_refresh(tmp_path):
    root = tmp_path / 'repository'
    app = root / 'app'
    app.mkdir(parents=True)
    manifest = app / 'package.json'
    manifest.write_text(json.dumps({'name': 'app', 'version': '1.0.0'}), encoding='utf-8')
    with SourceIntelligenceWorker() as worker:
        first = worker.submit(app).result(timeout=20)
        manifest.write_text(json.dumps({'name': 'app', 'version': '2.0.0'}), encoding='utf-8')
        second = worker.submit(app).result(timeout=20)
    assert first['identity']['version'] == '1.0.0'
    assert second['identity']['version'] == '2.0.0'


def test_local_source_submissions_do_not_depend_on_top_level_stat(tmp_path, monkeypatch):
    import source_intelligence_worker as module
    root = tmp_path / 'repo'
    root.mkdir()
    (root / 'package.json').write_text('{"name":"first"}', encoding='utf-8')
    reads = []
    original = module.inspect_local_identity
    def counted(path):
        reads.append(str(path))
        return original(path)
    monkeypatch.setattr(module, 'inspect_local_identity', counted)
    with SourceIntelligenceWorker() as worker:
        worker.submit(root).result(timeout=20)
        worker.submit(root).result(timeout=20)
    assert len(reads) == 2  # freshness beats stale cache for mutable directories
