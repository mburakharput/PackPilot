"""Per-repository, explicitly approved publisher metadata. Never stores tokens."""
import json
import os
import re
from pathlib import Path

class PublisherError(ValueError):
    pass

def config_path():
    home = Path(os.environ.get('LOCALAPPDATA') or (Path.home()/'.config'))
    return home/'PaketlemeMerkezi'/'publisher-profiles.json'

def validate_repo(repo):
    if not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}', str(repo)):
        raise PublisherError('Geçersiz GitHub depo kimliği')
    return repo.lower()

def validate_publisher(publisher):
    if not isinstance(publisher, str) or not 1 <= len(publisher.strip()) <= 80:
        raise PublisherError('Yayıncı adı 1-80 karakter olmalı')
    name = publisher.strip()
    if any(ord(c)<32 or c in '\r\n=[];' for c in name):
        raise PublisherError('Yayıncı adında geçersiz karakter')
    return name

def load(path=None):
    path = Path(path) if path is not None else config_path()
    if not path.exists():
        return {}
    data=json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data,dict) or data.get('schema')!=1 or not isinstance(data.get('profiles'),dict):
        raise PublisherError('Yayıncı profil dosyası geçersiz')
    return data['profiles']

def approved(repo,path=None):
    key=validate_repo(repo)
    entry=load(path).get(key)
    if entry is None:
        entry=load_owner_defaults(path).get(key.split('/')[0])
    if entry is None:
        return None
    if not isinstance(entry,dict) or entry.get('approved') is not True:
        raise PublisherError('Onaysız yayıncı profili kullanılamaz')
    return validate_publisher(entry.get('publisher'))

def suggest(repo,github_login=None,path=None):
    existing=approved(repo,path)
    if existing:
        return existing
    owner=validate_repo(repo).split('/')[0]
    # A different collaborator may build a repo. Do not silently rebrand it.
    if github_login and github_login.lower()==owner:
        return github_login
    return None

def save(repo,publisher,path=None):
    key=validate_repo(repo)
    value=validate_publisher(publisher)
    path=Path(path) if path is not None else config_path()
    profiles=load(path)
    owners=load_owner_defaults(path)
    profiles[key]={'publisher':value,'approved':True}
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix('.tmp')
    temp.write_text(json.dumps({'schema':1,'profiles':profiles,'owners':owners},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    os.replace(temp,path)
    return value


def load_owner_defaults(path=None):
    """Approved GitHub owner defaults, scoped to that owner only."""
    path = Path(path) if path is not None else config_path()
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data,dict) or data.get('schema') != 1 or not isinstance(data.get('owners',{}),dict):
        raise PublisherError('Yayıncı profil dosyası geçersiz')
    return data.get('owners',{})

def save_owner(owner,publisher,path=None):
    """Called only after explicit UI approval of the connected account owner."""
    key=validate_repo(str(owner)+'/validation').split('/')[0]
    value=validate_publisher(publisher)
    path=Path(path) if path is not None else config_path()
    data={'schema':1,'profiles':load(path),'owners':load_owner_defaults(path)}
    data['owners'][key]={'publisher':value,'approved':True}
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix('.tmp')
    temp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    os.replace(temp,path)
    return value
