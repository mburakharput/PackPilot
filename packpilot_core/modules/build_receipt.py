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

def kind_for_registered_extension(app):
    """Extension eligibility comes from the user's registry, not a fixed slug."""
    from release_flow import kind_for
    try:
        return kind_for(app) == 'extension'
    except ValueError:
        return False


def verify_extension_zip(path, app, version):
 if kind_for_registered_extension(app) is False: raise ReceiptError('Eklenti değil')
 with zipfile.ZipFile(path) as archive:
  files=archive.namelist()
  if len(files)!=len({n.casefold() for n in files}) or any(n.startswith('/') or '\\' in n or ':' in n or '..' in n.split('/') for n in files):
   raise ReceiptError('Güvensiz ZIP dosya yolu')
  if 'manifest.json' not in files: raise ReceiptError('manifest.json eksik')
  manifest=json.loads(archive.read('manifest.json'))
  if manifest.get('manifest_version')!=3 or manifest.get('version')!=version:
   raise ReceiptError('Manifest V3 veya sürüm uyuşmazlığı')

def verify_windows_pe(path):
 """Verify Windows EXE structure; not proof of runtime loadability or trust."""
 with Path(path).open('rb') as stream:
  if stream.read(2)!=b'MZ': raise ReceiptError('Windows MZ başlığı eksik')
  stream.seek(0x3c)
  offset=int.from_bytes(stream.read(4),'little')
  if offset<64 or offset>16*1024*1024: raise ReceiptError('Geçersiz PE konumu')
  stream.seek(offset)
  if stream.read(4)!=b'PE\x00\x00': raise ReceiptError('Windows PE başlığı eksik')
 from windows_pe_structure import validate_pe_structure
 try:
  validate_pe_structure(path)
 except ValueError as exc:
  raise ReceiptError(str(exc)) from exc

def receipt(path, app, version, *, kind, before_sha256=None):
    from common_updater_compatibility import packpilot_setup_name
    from path_safety import resolve_existing

    # Schema 1 is a retained verification contract for historical PackPilot releases.
    if app != 'packpilot' or kind != 'windows':
        raise ReceiptError('Kayıtlı uygulamalar için doğrulanmış schema=2 paket kaydı gerekli')
    if Path(path).is_symlink():
        raise ReceiptError('Bağlantı paketi reddedildi')
    path = resolve_existing(path)
    if not path.is_file() or path.stat().st_size == 0:
        raise ReceiptError('Boş paket')
    if not re.fullmatch(r'[0-9]+[.][0-9]+[.][0-9]+(?:[.][0-9]+)?', version):
        raise ReceiptError('Sürüm geçersiz')
    if path.name != packpilot_setup_name(version):
        raise ReceiptError('Kurulum dosyası uygulaması veya sürümü uyuşmuyor')
    verify_windows_pe(path)
    digest = sha256(path)
    if before_sha256 == digest:
        raise ReceiptError('Önceki paketle aynı; yeni derleme doğrulanmadı')
    return {'app': app, 'version': version, 'kind': kind, 'file': path.name, 'sha256': digest,
            'size': path.stat().st_size, 'status': 'candidate', 'signed': False, 'published': False}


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
