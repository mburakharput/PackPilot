import json
import zipfile
import pytest
from common_release_layout import layout
from common_updater_compatibility import required_assets,check_updater
from common_release_metadata import create_candidate
from common_release_metadata_preflight import review
from build_receipt import receipt,verify_receipt,ReceiptError

@pytest.mark.parametrize('app', ['rundows','playlist-studio','kanalizasyon'])
def test_updater_requirements(app):
 v='0.5.10'; l=layout(app,v)
 assert check_updater(app,v,l.tag,required_assets(app,v)).compatible

def test_legacy_transition():
 assert layout('kanalizasyon','0.5.10').tag=='Kanal-i-zasyon-v0.5.10'
 assert not check_updater('kanalizasyon','0.5.10','Kanalizasyon-v0.5.10',required_assets('kanalizasyon','0.5.10')).compatible

def test_fail_closed():
 assert not check_updater('ogretmen-asistani','1.0.0','OgretmenAsistani-v1.0.0',[]).compatible

def test_missing_manifest():
 items=[required_assets('rundows','0.9.32')[0], 'RunDows-0.9.32-Setup-x64.exe.sig']
 assert not check_updater('rundows','0.9.32','RunDows-v0.9.32',items).compatible

def test_metadata_candidate(tmp_path):
 p=tmp_path/'latest.candidate.json'
 data=create_candidate('rundows','0.9.32','a'*64,p)
 assert json.loads(p.read_text())==data
 assert review('rundows','0.9.32',data,observed_tag=data['tag'],observed_assets=required_assets('rundows','0.9.32')).approved
 with pytest.raises(FileExistsError):create_candidate('rundows','0.9.32','a'*64,p)

def test_metadata_requires_contract(tmp_path):
 p=tmp_path/'latest.candidate.json'
 data=create_candidate('rundows','0.9.32','a'*64,p)
 assert not review('rundows','0.9.32',data).approved

def test_extension_receipt(tmp_path):
 path=tmp_path/'test.zip'
 with zipfile.ZipFile(path,'w') as z:
  z.writestr('manifest.json',json.dumps({'manifest_version':3,'version':'1.0.0'}))
  z.writestr('app.js','console.log(1)')
 data=receipt(path,'izrota','1.0.0',kind='extension')
 assert not data['signed'] and not data['published']
 assert verify_receipt(path,data)['sha256']==data['sha256']
 with pytest.raises(ReceiptError): receipt(path,'izrota','1.0.0',kind='extension',before_sha256=data['sha256'])

def test_receipt_tamper(tmp_path):
 path=tmp_path/'test.zip'
 with zipfile.ZipFile(path,'w') as z:z.writestr('manifest.json',json.dumps({'manifest_version':3,'version':'1.0.0'}))
 data=receipt(path,'izrota','1.0.0',kind='extension')
 with path.open('ab') as f:f.write(b'altered')
 with pytest.raises(ReceiptError):verify_receipt(path,data)

def test_windows_pe_header(tmp_path):
 path=tmp_path/'RunDows-1.0.0-Setup-x64.exe'
 blob=bytearray(256);blob[0:2]=b'MZ';blob[60:64]=(128).to_bytes(4,'little');blob[128:132]=b'PE\x00\x00';path.write_bytes(blob)
 assert receipt(path,'rundows','1.0.0',kind='windows')['status']=='candidate'
 blob[128:132]=b'NOPE';path.write_bytes(blob)
 with pytest.raises(ReceiptError):receipt(path,'rundows','1.0.0',kind='windows')
