import zipfile
import os
import pytest
from video_rip_archive_audit import audit, ArchiveAuditError, REQUIRED

ISS='''[Setup]\nAppId=VideoRipStudio.Desktop\nAppName=VideoRipStudio\n[Files]\nSource: "x"; DestDir: "{app}"\n[Icons]\nName: "{group}\\VideoRipStudio"; Filename: "{app}\\VideoRipStudio.exe"\n'''

def archive(path, extra=None):
    with zipfile.ZipFile(path,'w') as z:
        for name in REQUIRED:
            z.writestr(name, ISS if name.endswith('.iss') else 'safe fixture')
        for name, value in (extra or {}).items():
            z.writestr(name,value)

def test_review_output_is_non_authorizing(tmp_path):
    path=tmp_path/'source.zip'; archive(path)
    result=audit(path)
    assert result['app_id']=='VideoRipStudio.Desktop'
    assert result['archive_structure_verified']
    assert not result['automatic_build_allowed']
    assert not result['installation_identity_reviewed']
    assert result['archive_sha256'] and result['installer_sha256']

def test_missing_installer_fails_closed(tmp_path):
    path=tmp_path/'source.zip'
    with zipfile.ZipFile(path,'w') as z:
        z.writestr('run_studio.py','')
    with pytest.raises(ArchiveAuditError,match='eksik'):
        audit(path)

@pytest.mark.parametrize('name', ['../escape','/absolute','installer\\other.iss'])
def test_bad_paths_rejected(tmp_path,name):
    path=tmp_path/'source.zip'
    if '\\' in name:
        # zipfile.ZipInfo rewrites backslashes on Windows. Build a valid ZIP
        # with a same-length ASCII name, then patch central and local headers.
        archive(path, {'installer_other.iss':'bad'})
        raw = path.read_bytes().replace(b'installer_other.iss', b'installer\\other.iss')
        path.write_bytes(raw)
    else:
        archive(path,{name:'bad'})
    with pytest.raises(ArchiveAuditError,match='[Gg]üvenli'):
        audit(path)

def test_missing_app_id_rejected(tmp_path):
    path=tmp_path/'source.zip'
    with zipfile.ZipFile(path,'w') as z:
        for name in REQUIRED:
            z.writestr(name,ISS.replace('AppId=VideoRipStudio.Desktop','') if name.endswith('.iss') else 'x')
    with pytest.raises(ArchiveAuditError,match='AppId'):
        audit(path)
