"""Shared removal safeguards; callers must first verify their own ownership ledger."""
import json
import os
from pathlib import Path
import shutil
import stat

from path_safety import resolve_existing


def readonly_retry(root):
    from local_source_prepare import _path_has_link_component
    root = resolve_existing(root)
    original = root.stat()
    def retry(function, failed_path, error_info):
        error = error_info[1]
        target = Path(failed_path)
        if not isinstance(error, PermissionError) or _path_has_link_component(target):
            raise error
        current = root.stat()
        if (current.st_dev, current.st_ino) != (original.st_dev, original.st_ino):
            raise error
        if not resolve_existing(target).is_relative_to(root):
            raise error
        target.chmod(target.stat().st_mode | stat.S_IWRITE)
        function(failed_path)
    return retry


def checked_rmtree(root, *, owner_check, protect_env=False):
    from local_source_prepare import _path_has_link_component
    owner_check()
    root = resolve_existing(root)
    if _path_has_link_component(root):
        raise ValueError('Temizlik yolunda bağlantı bulundu: ' + str(root))
    for directory, directories, files in os.walk(root, followlinks=False):
        for name in directories + files:
            child = Path(directory) / name
            info = child.lstat()
            if (stat.S_ISLNK(info.st_mode)
                    or getattr(info, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400)):
                raise ValueError('İş içinde güvenli olmayan bağlantı: ' + str(child))
            if child.suffix.lower() in {'.key', '.pem', '.pfx', '.p12'} or protect_env and name.startswith('.env'):
                raise ValueError('Anahtar veya gizli dosya bulunan alan silinmedi: ' + str(child))
    shutil.rmtree(root, onerror=readonly_retry(root))
    if root.exists():
        raise OSError('Geçici çalışma alanı temizleme sonrasında hâlâ mevcut: ' + str(root))


def report_failure(exc, path):
    from owned_workspace import failure
    detail = failure(exc, path)
    print('WORKSPACE_CLEANUP=failed;workspace path: ' + str(path)
          + ';code=' + str(detail['code']) + ';reason=' + detail['reason'], flush=True)
    print('WORKSPACE_CLEANUP_DETAIL=' + json.dumps(detail, ensure_ascii=True), flush=True)
    return detail
