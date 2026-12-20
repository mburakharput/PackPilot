"""Create only the designated delivery directory, outside the selected source."""
from pathlib import Path
from local_source_prepare import _path_has_link_component


def ensure_output_folder(destination, source):
    target = Path(destination).expanduser().absolute()
    if _path_has_link_component(target):
        raise ValueError('Çıktı klasörü yolu bağlantı içeremez.')
    original = Path(source).expanduser()
    if original.exists():
        # An archive's containing folder is not the project's source tree.
        if original.is_dir() and target.resolve().is_relative_to(original.resolve()):
            raise ValueError('Çıktı klasörü kaynak projenin dışında olmalı.')
    target.mkdir(parents=False, exist_ok=True)
    if not target.is_dir():
        raise ValueError('Çıktı hedefi klasör değil.')
    return target
