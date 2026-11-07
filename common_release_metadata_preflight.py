"""Read-only metadata acceptance checks; never updates GitHub or active JSON files."""
from dataclasses import dataclass
from common_release_layout import layout, RELEASE_REPOSITORY
from common_updater_compatibility import check_updater

@dataclass(frozen=True)
class MetadataPreflight:
 approved: bool
 problems: tuple[str,...]

def review(app, version, candidate, *, observed_tag=None, observed_assets=None):
 info=layout(app,version)
 errors=[]
 if not isinstance(candidate,dict) or any(candidate.get(k)!=v for k,v in (
   ('app',app),('version',version),('tag',info.tag),('repository',RELEASE_REPOSITORY),
   ('metadata_directory',info.metadata_directory),('status','candidate'))):
  errors.append('Aday metadata uygulama, depo veya sürümle eşleşmiyor')
 if observed_tag is None or observed_assets is None:
  errors.append('Gerçek güncelleyici Release sözleşmesi doğrulanmadı')
 else:
  result=check_updater(app,version,observed_tag,observed_assets)
  errors.extend(result.reasons)
 return MetadataPreflight(not errors,tuple(errors))


def inspect_existing(app, version, *, api=None):
 """Read existing updater records without committing or overwriting either file."""
 import base64
 import json
 if api is None:
  from release_remote_integrity import gh
  api=gh
 info=layout(app,version)
 results={}
 for name in ('latest.json','versions.json'):
  path=info.metadata_directory+'/'+name
  response=json.loads(api('api',f'repos/{info.release_repository}/contents/{path}'))
  if response.get('type')!='file' or response.get('encoding')!='base64' or not response.get('sha'):
   raise ValueError('Mevcut güncelleme kaydı salt okunur doğrulanamadı')
  raw=base64.b64decode(response['content'])
  if len(raw)>4*1024*1024:
   raise ValueError('Güncelleme kaydı çok büyük')
  data=json.loads(raw.decode('utf-8-sig'))
  if not isinstance(data,(dict,list)):
   raise ValueError('Güncelleme kaydı biçimi geçersiz')
  results[name]={'path':path,'blob_sha':response['sha'],'data':data}
 return {'app':app,'repository':info.release_repository,'records':results,'read_only':True,
         'activation_authorized':False}
