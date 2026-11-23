"""Generic output staging must never rediscover application-specific Setup names."""
import copy
import pytest
from build_receipt import sha256
from windows_output_stage import stage
from receipt_store import discover


def _sample(tmp_path, name='Arac', version='2.4.0'):
    root = tmp_path / 'build'
    root.mkdir()
    file = root / f'{name}-{version}-Setup-x64.exe'
    payload = bytearray(192)
    payload[:2] = b'MZ'
    payload[0x3c:0x40] = (128).to_bytes(4, 'little')
    payload[128:132] = b'PE\x00\x00'
    file.write_bytes(payload)
    evidence = {'schema':2, 'artifact':file.name, 'sha256':sha256(file),
                'version':version, 'delivery':{'app_id':'org.example.'+name.lower(),
                'name':name,'version':version,'format':'setup','architecture':'x64'},
                'signed':False,'published':False}
    return file, evidence


def test_generic_stage_keeps_receipt_and_identity(tmp_path):
    source, evidence = _sample(tmp_path)
    staged, saved = stage(source, tmp_path / 'out', 'org.example.arac', '2.4.0', evidence=evidence)
    assert staged.name == source.name
    assert saved['schema'] == 2 and saved['signed'] is False and saved['published'] is False
    found, stored, path = discover(tmp_path / 'out', 'org.example.arac', '2.4.0')
    assert found == staged and stored['sha256'] == evidence['sha256']


def test_generic_stage_does_not_overwrite_existing_package(tmp_path):
    source, evidence = _sample(tmp_path)
    first, _ = stage(source, tmp_path / 'out', 'org.example.arac', '2.4.0', evidence=evidence)
    second, _ = stage(source, tmp_path / 'out', 'org.example.arac', '2.4.0', evidence=evidence)
    assert first != second and first.read_bytes() == second.read_bytes()
    assert second.parent.name.startswith('tekrar-')


@pytest.mark.parametrize('change', ['app','version','name','digest'])
def test_generic_stage_rejects_identity_or_hash_mismatch_without_side_effects(tmp_path, change):
    source, evidence = _sample(tmp_path)
    evidence = copy.deepcopy(evidence)
    app, version = 'org.example.arac', '2.4.0'
    if change == 'app': app = 'org.example.other'
    if change == 'version': version = '2.5.0'
    if change == 'name': evidence['delivery']['name'] = 'Other'
    if change == 'digest': evidence['sha256'] = '0'*64
    with pytest.raises(ValueError):
        stage(source, tmp_path / 'out', app, version, evidence=evidence)
    assert not (tmp_path / 'out').exists()


def test_generic_stage_rejects_untrusted_legacy_receipt_as_evidence(tmp_path):
    source, evidence = _sample(tmp_path)
    evidence['schema'] = 1
    with pytest.raises(ValueError, match='schema=2'):
        stage(source, tmp_path / 'out', 'org.example.arac', '2.4.0', evidence=evidence)
