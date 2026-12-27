import pytest
from publisher_profiles import save, approved, suggest, PublisherError
from setup_standard_overlay import apply_standard

BASE = '''[Setup]
AppId=PlaylistStudio.Desktop
AppName=PlaylistStudio
AppPublisher=OldPublisher
DefaultDirName={autopf}\\PlaylistStudio
[Files]
Source: "..\\dist\\PlaylistStudio\\*"; DestDir: "{app}"
[Icons]
Name: "{autoprograms}\\PlaylistStudio"; Filename: "{app}\\PlaylistStudio.exe"
'''

def test_per_repo_isolation(tmp_path):
    file=tmp_path/'profiles.json'
    save('mburakharput/Playlist-Studio','mburakharput',file)
    assert approved('mburakharput/Playlist-Studio',file)=='mburakharput'
    assert approved('someoneelse/Playlist-Studio',file) is None
    assert suggest('someoneelse/New-App','someoneelse',file)=='someoneelse'
    assert suggest('mburakharput/Other','someoneelse',file) is None

def test_no_unapproved_default(tmp_path):
    assert approved('other/Repo',tmp_path/'missing.json') is None
    with pytest.raises(PublisherError):
        save('owner/repo','Bad\nAppId=x',tmp_path/'f.json')

def test_overlay_keeps_identity_and_updates_publisher(tmp_path):
    src=tmp_path/'source.iss'; dst=tmp_path/'output.iss'
    src.write_text(BASE)
    apply_standard(src,dst,publisher='mburakharput')
    value=dst.read_text()
    assert 'AppId=PlaylistStudio.Desktop' in value
    assert 'AppPublisher=mburakharput' in value
    assert 'VersionInfoCompany=mburakharput' in value
    assert src.read_text()==BASE

def test_without_approval_old_publisher_stays(tmp_path):
    src=tmp_path/'source.iss';dst=tmp_path/'output.iss'
    src.write_text(BASE)
    apply_standard(src,dst)
    assert 'AppPublisher=OldPublisher' in dst.read_text()
