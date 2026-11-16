"""Recheckable, non-publishing build receipts for extension ZIP or Windows PE candidates."""
import hashlib
import json
import re
import zipfile
from pathlib import Path

class ReceiptError(ValueError): pass

def sha256(path):
 digest=hashlib.sha256()
 with Path(path).open('rb') as stream:
  for chunk in iter(lambda:stream.read(1024*1024),b''):
   digest.update(chunk)
 return digest.hexdigest()

def verify_extension_zip(path, app, version):
 if app not in ('izrota','e-okul-yardimcisi'): raise ReceiptError('Eklenti değil')
 with zipfile.ZipFile(path) as archive:
  files=archive.namelist()
  if len(files)!=len({n.casefold() for n in files}) or any(n.startswith('/') or '\\' in n or ':' in n or '..' in n.split('/') for n in files):
   raise ReceiptError('Güvensiz ZIP dosya yolu')
  if 'manifest.json' not in files: raise ReceiptError('manifest.json eksik')
  manifest=json.loads(archive.read('manifest.json'))
  if manifest.get('manifest_version')!=3 or manifest.get('version')!=version:
   raise ReceiptError('Manifest V3 veya sürüm uyuşmazlığı')

def verify_windows_pe(path):
 with Path(path).open('rb') as stream:
  if stream.read(2)!=b'MZ': raise ReceiptError('Windows MZ başlığı eksik')
  stream.seek(0x3c)
  offset=int.from_bytes(stream.read(4),'little')
  if offset<64 or offset>16*1024*1024: raise ReceiptError('Geçersiz PE konumu')
  stream.seek(offset)
  if stream.read(4)!=b'PE\x00\x00': raise ReceiptError('Windows PE başlığı eksik')

def receipt(path, app, version, *, kind, before_sha256=None):
 from release_flow import kind_for
 self_desktop = app == 'packpilot' and kind == 'windows'
 if kind_for(app)!=kind and not self_desktop: raise ReceiptError('Uygulama ve paket türü uyuşmuyor')
 if Path(path).is_symlink(): raise ReceiptError('Bağlantı paketi reddedildi')
 from path_safety import resolve_existing
 path=resolve_existing(path)
 if not path.is_file() or path.stat().st_size==0: raise ReceiptError('Boş paket')
 if not re.fullmatch(r'\d+\.\d+\.\d+(?:\.\d+)?',version): raise ReceiptError('Sürüm geçersiz')
 if kind=='extension':
  if path.suffix.lower()!='.zip':raise ReceiptError('ZIP bekleniyor')
  verify_extension_zip(path,app,version)
 elif kind=='source-zip':
  from packpilot_package import verify_archive
  try:
   verify_archive(path, version)
  except zipfile.BadZipFile as exc:
   raise ReceiptError('ZIP bütünlüğü doğrulanamadı') from exc
 elif kind=='windows':
  if path.suffix.lower()!='.exe':raise ReceiptError('EXE bekleniyor')
  verify_windows_pe(path)
  from artifact_guard import WINDOWS_OUTPUTS
  from common_updater_compatibility import packpilot_setup_name
  expected=WINDOWS_OUTPUTS.get(app)
  expected_name = packpilot_setup_name(version) if self_desktop else expected[1].format(version=version) if expected else None
  if path.name != expected_name: raise ReceiptError('Kurulum dosyası uygulaması veya sürümü uyuşmuyor')
 else: raise ReceiptError('Bilinmeyen paket türü')
 digest=sha256(path)
 if before_sha256==digest: raise ReceiptError('Önceki paketle aynı; yeni derleme doğrulanmadı')
 return {'app':app,'version':version,'kind':kind,'file':path.name,'sha256':digest,
         'size':path.stat().st_size,'status':'candidate','signed':False,'published':False}

def verify_receipt(path, data):
 if isinstance(data,dict) and data.get('schema') == 2:
  from generic_test_receipt import normalize
  return normalize(path,data)
 required={'app','version','kind','file','sha256','size'}
 if not isinstance(data,dict) or not required.issubset(data) or type(data.get('size')) is not int or data['size']<=0:
  raise ReceiptError('Paket kaydı biçimi geçersiz')
 if not all(isinstance(data[k],str) for k in ('app','version','kind','file','sha256')):
  raise ReceiptError('Paket kaydı alanları geçersiz')
 if not isinstance(data,dict) or data.get('sha256')!=sha256(path) or data.get('file')!=Path(path).name or data.get('size')!=Path(path).stat().st_size:
  raise ReceiptError('Paket kaydı bütünlük kontrolü başarısız')
 return receipt(path,data['app'],data['version'],kind=data['kind'])
