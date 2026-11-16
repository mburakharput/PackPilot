"""Disable pytest's optional latest-run aliases inside disposable workspaces."""


def disable_current_aliases():
    import _pytest.pathlib as paths
    import _pytest.tmpdir as temporary
    # Pytest 8/9 calls this helper from make_numbered_dir. Only the convenience
    # alias is omitted; test directories and tests' explicit links are untouched.
    if not hasattr(paths, '_force_symlink'):
        raise RuntimeError('Pytest çalışma alanı bağlantı politikası bu sürümde doğrulanamadı')
    paths._force_symlink = lambda root, target, link_to: None
    # Pytest 9's counted-directory optimization imports its own helper alias.
    # Patching pathlib alone leaves TempPathFactory.mktemp creating links.
    if hasattr(temporary, '_force_symlink'):
        temporary._force_symlink = paths._force_symlink
