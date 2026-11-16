"""r143: signed-source key enrollment does not disable input integrity."""
import hashlib
import json
from pathlib import Path
import pytest
from local_source_prepare import _file_manifest
from generic_job_evidence import ACTIVE, record_controlled_signing_key_binding, recheck_inputs


def baseline(tmp_path):
    src = tmp_path / 'source'; src.mkdir()
    cfg = src / 'release-config.json'
    cfg.write_text(json.dumps({'version': '1.0.0', 'signing_public_key': '', 'app': 'Example'}), encoding='utf8')
    (src / 'main.py').write_text('print(1)', encoding='utf8')
    files, _ = _file_manifest(src)
    ctx = {'source': src, 'files': files, 'technology': 'source-windows-setup'}
    return src, cfg, ctx


def bind(cfg, ctx, *, extra=None):
    before = cfg.read_bytes()
    data = json.loads(before)
    data['signing_public_key'] = 'a' * 64
    if extra: data.update(extra)
    cfg.write_text(json.dumps(data), encoding='utf8')
    token = ACTIVE.set(ctx)
    try: record_controlled_signing_key_binding(cfg.parent, before)
    finally: ACTIVE.reset(token)


def test_public_key_only_is_accepted_and_keeps_baseline(tmp_path):
    src, cfg, ctx = baseline(tmp_path)
    original = ctx['files']['release-config.json'].copy()
    bind(cfg, ctx)
    recheck_inputs(ctx)
    assert ctx['files']['release-config.json'] == original
    assert ctx['controlled_config']['release-config.json']['sha256'] == hashlib.sha256(cfg.read_bytes()).hexdigest()


def test_other_source_file_still_fails(tmp_path):
    src, cfg, ctx = baseline(tmp_path)
    bind(cfg, ctx)
    (src / 'main.py').write_text('print(2)', encoding='utf8')
    with pytest.raises(ValueError, match='main.py'): recheck_inputs(ctx)


def test_config_change_after_binding_still_fails(tmp_path):
    src, cfg, ctx = baseline(tmp_path)
    bind(cfg, ctx)
    d = json.loads(cfg.read_text()); d['version'] = '9.9.9'
    cfg.write_text(json.dumps(d), encoding='utf8')
    with pytest.raises(ValueError, match='release-config.json'): recheck_inputs(ctx)


def test_unapproved_field_change_is_rejected(tmp_path):
    src, cfg, ctx = baseline(tmp_path)
    with pytest.raises(ValueError, match='Yalnızca boş'):
        bind(cfg, ctx, extra={'version': '9.9.9'})


def test_changed_before_binding_is_rejected(tmp_path):
    src, cfg, ctx = baseline(tmp_path)
    cfg.write_text('{"version":"tampered","signing_public_key":""}')
    with pytest.raises(ValueError, match='önce değişmiş'):
        bind(cfg, ctx)


def test_no_active_job_does_not_rewrite_or_grant(tmp_path):
    src, cfg, ctx = baseline(tmp_path)
    before = cfg.read_bytes()
    record_controlled_signing_key_binding(src, before)
    assert cfg.read_bytes() == before
    assert 'controlled_config' not in ctx
