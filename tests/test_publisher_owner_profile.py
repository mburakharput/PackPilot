from publisher_profiles import save_owner, save, approved, suggest, load_owner_defaults


def test_owner_default_only_applies_to_owner(tmp_path):
    path=tmp_path/'profiles.json'
    save_owner('mburakharput','mburakharput',path)
    assert approved('mburakharput/RunDows',path)=='mburakharput'
    assert approved('mburakharput/Playlist-Studio',path)=='mburakharput'
    assert approved('other/RunDows',path) is None


def test_repo_override_precedes_owner_default(tmp_path):
    path=tmp_path/'profiles.json'
    save_owner('owner','default',path)
    save('owner/special','custom',path)
    assert approved('owner/special',path)=='custom'
    assert approved('owner/ordinary',path)=='default'
    assert load_owner_defaults(path)['owner']['approved'] is True


def test_save_owner_preserves_existing_repo_profiles(tmp_path):
    path=tmp_path/'profiles.json'
    save('owner/special','custom',path)
    save_owner('owner','default',path)
    assert approved('owner/special',path)=='custom'


def test_no_automatic_publisher_for_unapproved_owner(tmp_path):
    path=tmp_path/'none.json'
    assert approved('mburakharput/RunDows',path) is None
    assert suggest('other/repo','mburakharput',path) is None
