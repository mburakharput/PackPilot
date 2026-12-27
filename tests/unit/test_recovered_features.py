import json
import zipfile
import pytest
pytestmark = pytest.mark.usefixtures("registered_test_apps")
from common_release_layout import layout
from common_updater_compatibility import required_assets,check_updater
from common_release_metadata import create_candidate
from common_release_metadata_preflight import review
from build_receipt import receipt,verify_receipt,ReceiptError,sha256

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

def _valid_pe(path):
 from tests.fixtures.pe_structure_fixture import structured_pe
 blob = bytearray(structured_pe())
 path.write_bytes(blob)
 return path


def test_extension_receipt(tmp_path, monkeypatch):
 from build_receipt import verify_extension_zip
 import build_receipt
 path=tmp_path/'test.zip'
 with zipfile.ZipFile(path,'w') as z:
  z.writestr('manifest.json', json.dumps({'manifest_version':3,'version':'1.0.0'}))
  z.writestr('app.js', 'console.log(1)')
 monkeypatch.setattr(build_receipt, 'kind_for_registered_extension', lambda app: app == 'izrota')
 verify_extension_zip(path, 'izrota', '1.0.0')
 # Registered projects may not mint a legacy schema=1 receipt.
 with pytest.raises(ReceiptError, match='schema=2'):
  receipt(path,'izrota','1.0.0',kind='extension')


def test_receipt_tamper(tmp_path):
 from tests.fixtures.schema2_fixture import store_windows_candidate
 path=_valid_pe(tmp_path/'Sample-1.0.0-Setup-x64.exe')
 data=store_windows_candidate(path,'org.example.sample','1.0.0')
 assert verify_receipt(path,data)['sha256']==data['sha256']
 with path.open('ab') as f:
  f.write(b'altered')
 with pytest.raises(ReceiptError, match='SHA-256'):
  verify_receipt(path,data)


def test_windows_pe_header(tmp_path):
 from build_receipt import verify_windows_pe
 from tests.fixtures.schema2_fixture import store_windows_candidate
 path=_valid_pe(tmp_path/'RunDows-1.0.0-Setup-x64.exe')
 verify_windows_pe(path)
 data=store_windows_candidate(path, 'rundows', '1.0.0')
 assert verify_receipt(path,data)['status']=='candidate'
 # Refuse legacy certificate production even if PE is otherwise valid.
 with pytest.raises(ReceiptError, match='schema=2'):
  receipt(path,'rundows','1.0.0',kind='windows')
 data_bytes=bytearray(path.read_bytes())
 data_bytes[128:132]=b'NOPE'
 path.write_bytes(data_bytes)
 with pytest.raises(ReceiptError, match='PE'):
  verify_receipt(path,{**data,'sha256':sha256(path)})
