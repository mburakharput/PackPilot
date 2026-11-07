from pathlib import Path


def test_windows_smoke_binds_build_to_clean_commit_and_captures_evidence():
    script = (Path(__file__).resolve().parents[1] / 'Playlist-Studio-Windows-Smoke.ps1').read_text(encoding='utf-8')
    assert 'git -C $SourceDir rev-parse HEAD' in script
    assert 'git -C $SourceDir status --porcelain' in script
    assert '$env:GITHUB_SHA = ([string]$gitCommit).ToLowerInvariant()' in script
    assert '--authenticode-status ([string]$signature.Status)' in script
    assert '$env:GITHUB_SHA = $previousGitSha' in script
