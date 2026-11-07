import json
import pytest
from teacher_public_env import read_public_values, inject_teacher_public_env


def test_public_config_only_and_no_source_mutation(tmp_path):
    file = tmp_path / '.env.local'
    file.write_text('NEXT_PUBLIC_SUPABASE_URL=https://unit.supabase.co\nNEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=sb_publishable_abc\nSUPABASE_SERVICE_ROLE_KEY=super-secret\n')
    settings = tmp_path / 'config.json'
    settings.write_text(json.dumps({'teacher_env_local_path': str(file)}))
    before = file.read_bytes()
    env = inject_teacher_public_env({'UNRELATED': 'hi'}, config_path=settings)
    assert env['NEXT_PUBLIC_SUPABASE_URL'] == 'https://unit.supabase.co'
    assert env['NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY'] == 'sb_publishable_abc'
    assert 'SUPABASE_SERVICE_ROLE_KEY' not in env
    assert file.read_bytes() == before


def test_explicit_environment_wins(tmp_path):
    file = tmp_path / '.env.local'
    file.write_text('NEXT_PUBLIC_SUPABASE_URL=https://unit.supabase.co\n')
    settings = tmp_path / 'config.json'
    settings.write_text(json.dumps({'teacher_env_local_path': str(file)}))
    env = inject_teacher_public_env({'NEXT_PUBLIC_SUPABASE_URL': 'https://ci.supabase.co'}, config_path=settings)
    assert env['NEXT_PUBLIC_SUPABASE_URL'] == 'https://ci.supabase.co'


def test_symlink_and_duplicates_rejected(tmp_path):
    file = tmp_path / '.env.local'
    file.write_text('NEXT_PUBLIC_SUPABASE_URL=a\nNEXT_PUBLIC_SUPABASE_URL=b')
    with pytest.raises(ValueError, match='yinelenen'):
        read_public_values(file)
    other = tmp_path / 'other'
    other.write_text('NEXT_PUBLIC_SUPABASE_URL=x')
    file.unlink()
    try:
        file.symlink_to(other)
    except OSError:
        pytest.skip('symlink unavailable')
    with pytest.raises(ValueError):
        read_public_values(file)


def test_bad_file_name_rejected(tmp_path):
    file = tmp_path / 'secret.env'
    file.write_text('NEXT_PUBLIC_SUPABASE_URL=bad')
    with pytest.raises(ValueError):
        read_public_values(file)
