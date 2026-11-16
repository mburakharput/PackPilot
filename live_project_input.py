"""Wait inside the owned job; only a configuration path crosses the UI channel."""
import json
import time
from pathlib import Path


def wait_for_config(response, fields, check_cancel, *, sleep=time.sleep):
    from local_source_prepare import _path_has_link_component
    from project_build_inputs import validate_selected_config
    response = Path(response)
    while True:
        check_cancel()
        if _path_has_link_component(response):
            raise ValueError('Yapılandırma yanıt yolu bağlantı içeremez.')
        if response.is_file():
            with response.open('rb') as stream:
                raw = stream.read(16385)
            response.unlink()
            if len(raw) > 16384:
                raise ValueError('Yapılandırma yanıtı çok büyük.')
            selected = Path(json.loads(raw)['path'])
            if _path_has_link_component(selected):
                raise ValueError('Yapılandırma dosyası yolu bağlantı içeremez.')
            validate_selected_config(selected, fields)
            return selected
        sleep(.2)
