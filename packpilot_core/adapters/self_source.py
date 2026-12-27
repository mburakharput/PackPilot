"""Recognize PackPilot's own historic and modular source layouts."""
from pathlib import Path

SOURCE_GROUPS = ('ui', 'runner', 'release', 'github', 'signing', 'packaging')


def _complete(root, paths):
    return all((root / path).is_file() for path in paths)


def is_packpilot_runtime_source(source):
    root = Path(source)
    return _complete(root, ('main.py', 'generic_exe.py')) and (
        _complete(root, ('visual_identity.py', 'frozen_cli.py')) or
        _complete(root, ('src/ui/visual_identity.py', 'src/packaging/frozen_cli.py',
                         'src/packaging/generic_exe.py', 'src/_paths.py'))
    )


def has_packpilot_audit_runner(source):
    root = Path(source)
    return _complete(root, ('main.py', 'generic_exe.py', 'tools/run_audit_tests.py')) and (
        _complete(root, ('frozen_cli.py',)) or
        _complete(root, ('src/packaging/frozen_cli.py', 'src/packaging/generic_exe.py',
                         'src/_paths.py'))
    )


def has_packpilot_payload_builder(source):
    root = Path(source)
    return _complete(root, ('tools/build_packpilot_payload.py',)) and (
        _complete(root, ('packpilot_package.py', 'frozen_cli.py')) or
        (is_packpilot_runtime_source(root) and
         _complete(root, ('src/packaging/packpilot_package.py',
                          'src/packaging/frozen_bootstrap.py')))
    )


def python_source_paths(source):
    root = Path(source)
    return tuple(path for path in (root, root / 'packpilot_core' / 'modules',
                                   *(root / 'src' / group for group in SOURCE_GROUPS))
                 if path.is_dir())
