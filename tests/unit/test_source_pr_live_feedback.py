from pathlib import Path
from local_github_pr import check_upload_safety, prepare_source_snapshot


def test_source_security_scan_reports_progress(tmp_path):
    items = []
    for idx in range(3):
        path = tmp_path / f"source{idx}.txt"
        path.write_text("safe test file", encoding="utf-8")
        items.append(path)
    events = []
    check_upload_safety(items, progress=lambda done, total: events.append((done, total)))
    assert events and events[-1] == (3, 3)


def test_source_snapshot_reports_copy_progress(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "README.md").write_text("hello", encoding="utf-8")
    parent = tmp_path / "temp"
    parent.mkdir()
    messages = []
    result = prepare_source_snapshot(source, parent, "folder", progress=messages.append)
    assert (result / "README.md").read_text(encoding="utf-8") == "hello"
    assert messages
