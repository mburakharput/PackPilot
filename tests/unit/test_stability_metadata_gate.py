"""Keep the current technical report safe and consistent with source metadata."""
import json
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[2]


def _safe_report_path(value):
    """Accept one root report or a markdown file under approved report folders."""
    if not isinstance(value, str) or "\\" in value or "\x00" in value:
        return None
    relative = PurePosixPath(value)
    parts = relative.parts
    if parts not in ((relative.name,), ("docs", relative.name), ("evidence", relative.name)):
        return None
    if relative.is_absolute() or relative.name in ("", ".", "..") or not relative.name.endswith(".md"):
        return None
    if ":" in value or value.startswith("/") or "//" in value or "/./" in value or "/../" in value:
        return None
    file = ROOT.joinpath(*parts)
    if file.is_symlink() or (len(parts) == 2 and (ROOT / parts[0]).is_symlink()):
        return None
    if not file.is_file():
        return None
    if not file.resolve().is_relative_to(ROOT.resolve()):
        return None
    return file


def test_current_revision_and_report_are_real():
    info = json.loads((ROOT / "metadata" / "PACKAGE_INFO.json").read_text(encoding="utf-8"))
    assert info["source_patch_revision"].startswith(info["development_revision"])
    report = info["current_report"]
    assert _safe_report_path(report) is not None
    for unsafe in ("../escape.md", "docs/../escape.md", "/tmp/escape.md", "docs\\escape.md", "C:/escape.md", "docs//file.md", "docs/./file.md", "other/file.md"):
        assert _safe_report_path(unsafe) is None
    assert info["full_regression_complete"] is False
    assert info["publication_authorized"] is False
