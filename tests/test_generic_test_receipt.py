import json
import pytest
from build_receipt import sha256, verify_receipt
from generic_test_receipt import normalize
from windows_test_workspace import create_session


def sample(tmp_path):
    artifact=tmp_path/'Sample-1.0.0-Setup-x64.exe'
    raw=bytearray(192)
    raw[:2]=b'MZ'
    raw[0x3c:0x40]=(128).to_bytes(4,'little')
    raw[128:132]=b'PE\x00\x00'
    artifact.write_bytes(raw)
    data={'schema':2,'artifact':artifact.name,'sha256':sha256(artifact),'version':'1.0.0',
          'delivery':{'app_id':'org.example.sample','name':'Sample','version':'1.0.0','format':'setup','architecture':'x64'}}
    return artifact,data


def test_generic_receipt_opens_unexecuted_windows_session(tmp_path):
    artifact,data=sample(tmp_path)
    receipt=tmp_path/'receipt.json'
    receipt.write_text(json.dumps(data))
    session=create_session(artifact,receipt,tmp_path/'session.json')
    assert session['app']=='org.example.sample'
    assert all(item['status']=='not_run' for item in session['checklist'])
    assert session['publish_allowed'] is False
    assert verify_receipt(artifact,normalize(artifact,data))['kind']=='windows'


def test_tampered_generic_package_is_rejected(tmp_path):
    artifact,data=sample(tmp_path)
    artifact.write_bytes(artifact.read_bytes()+b'tampered')
    with pytest.raises(ValueError,match='SHA-256'):
        normalize(artifact,data)


def test_generic_setup_identity_must_match_filename(tmp_path):
    artifact,data=sample(tmp_path)
    data['delivery']['architecture']='arm64'
    with pytest.raises(ValueError,match='mimarisi'):
        normalize(artifact,data)


def test_custom_setup_name_is_verified_from_applied_delivery_settings(tmp_path):
    artifact, data = sample(tmp_path)
    named = artifact.rename(tmp_path / 'Sample-1.0.0-64bit.exe')
    data['artifact'] = named.name
    data['delivery'].update(installer_preferences_applied=True,
                            package_customization={'setup_name': '{name}-{version}-{bit}.exe'})
    assert normalize(named, data)['file'] == named.name
    data['delivery']['installer_preferences_applied'] = False
    with pytest.raises(ValueError, match='uygulanmış ayar'):
        normalize(named, data)
