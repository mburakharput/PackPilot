"""Generate a candidate only; NEVER overwrite active updater metadata."""
import json
from pathlib import Path
from common_release_layout import layout

def create_candidate(app, version, sha256, destination):
 if not isinstance(sha256,str) or len(sha256)!=64 or any(c not in '0123456789abcdefABCDEF' for c in sha256):
  raise ValueError('Geçersiz SHA-256')
 info=layout(app,version)
 destination=Path(destination)
 if destination.name != 'latest.candidate.json':
  raise ValueError('Yalnızca latest.candidate.json üretilebilir')
 if destination.exists():
  raise FileExistsError('Var olan aday üzerine yazılmıyor')
 data={'app':app,'version':version,'tag':info.tag,'repository':info.release_repository,
       'metadata_directory':info.metadata_directory,'sha256':sha256.lower(), 'status':'candidate'}
 destination.parent.mkdir(parents=True,exist_ok=True)
 with destination.open('x',encoding='utf-8') as file:
  json.dump(data,file,ensure_ascii=False,indent=2)
 return data
