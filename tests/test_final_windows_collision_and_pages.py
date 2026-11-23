from pathlib import Path
import json
from windows_output_stage import stage
from build_receipt import sha256


def _pe(path, payload):
    raw = bytearray(128)
    raw[:2] = b'MZ'
    raw[0x3c:0x40] = (64).to_bytes(4, 'little')
    raw[64:68] = b'PE\x00\x00'
    path.write_bytes(raw + payload)


def test_rebuild_preserves_previous_file_and_receipt(tmp_path):
    def verified_candidate(path):
        return {'schema': 2, 'artifact': path.name, 'sha256': sha256(path),
                'version': '0.9.31',
                'delivery': {'app_id': 'rundows', 'name': 'RunDows',
                             'version': '0.9.31', 'format': 'setup',
                             'architecture': 'x64'}}
    src = tmp_path / 'RunDows-0.9.31-Setup-x64.exe'
    out = tmp_path / 'output'
    _pe(src, b'first')
    first, data = stage(src, out, 'rundows', '0.9.31', evidence=verified_candidate(src))
    first_hash = sha256(first)
    _pe(src, b'second')
    second, other = stage(src, out, 'rundows', '0.9.31', evidence=verified_candidate(src))
    assert first != second
    assert first.exists() and sha256(first) == first_hash
    assert second.parent.name == 'tekrar-001'
    assert sha256(second) == other['sha256']
    assert json.loads(first.with_name(first.name + '.receipt.json').read_text())['sha256'] == first_hash
    third, _ = stage(src, out, 'rundows', '0.9.31', evidence=verified_candidate(src))
    assert third.parent.name == 'tekrar-002'


def test_history_and_release_are_embedded():
    main = "\n".join(
        (Path(__file__).resolve().parents[1] / filename).read_text(encoding="utf-8-sig")
        for filename in ('main.py', 'integrated_tool_pages.py', 'operation_journal_setup.py')
    )
    assert "('_history_page')" not in main or 'self._open_history_page' in main
    assert 'self._queue_dialog.embedded_history_callback = self._open_history_page' in main
    assert 'self._queue_dialog.embedded_release_callback = self._open_release_status_page' in main
    assert 'progress_title_row.addWidget(self.progress_stage_count' in main
