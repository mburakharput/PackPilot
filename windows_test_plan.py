"""Load a user-reviewed Windows command plan without executing or authorizing it."""
import json
from pathlib import Path
from windows_test_executor import validate_plan


def load_plan(path, artifact, receipt):
    source = Path(path)
    if not source.is_file() or source.is_symlink():
        raise ValueError('Yerel test tarifi dosyası gerekli')
    raw = json.loads(source.read_text(encoding='utf-8'))
    if not isinstance(raw, dict) or raw.get('schema') != 1 or raw.get('kind') != 'windows_test_command_plan':
        raise ValueError('Test tarifi biçimi geçersiz')
    if raw.get('app') != receipt.get('app') or raw.get('version') != receipt.get('version') or raw.get('artifact_sha256') != receipt.get('sha256'):
        raise ValueError('Test tarifi seçilen paketle eşleşmiyor')
    return validate_plan(artifact, receipt, raw.get('steps'))
