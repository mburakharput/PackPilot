"""Existing paths on Windows hosts that deny final-handle name queries.

The fallback never follows links: every component must exist and expose readable
attributes, and every reparse point is rejected. It does not grant file access.
"""
import os
import stat
from pathlib import Path

WINDOWS = os.name == 'nt'


def resolve_existing(path):
    path = Path(path).expanduser()
    try:
        return path.resolve(strict=True)
    except PermissionError as exc:
        if not WINDOWS or getattr(exc, 'winerror', None) != 5:
            raise
        # GetFinalPathNameByHandle can be denied even when ordinary directory
        # attributes and contents are readable. Only a wholly link-free absolute
        # path can be established without that API; all other cases fail closed.
        absolute = Path(os.path.abspath(path))
        for component in (*reversed(absolute.parents), absolute):
            info = component.lstat()  # Missing or unreadable components still fail.
            attributes = getattr(info, 'st_file_attributes', None)
            if attributes is None:
                raise exc
            if attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError('Yol bileşeninde Windows yeniden yönlendirme noktası reddedildi') from exc
        return absolute
