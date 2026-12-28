"""Stable frozen entrypoint for signed PackPilot code bundles.

Full Setup installs a frozen fallback. Later signed pure-Python revisions can
replace only the external code bundle without rebuilding PackPilot.exe.
"""
import importlib
from pathlib import Path
import sys


def start():
    if not getattr(sys, 'frozen', False):
        raise RuntimeError('Sabit başlatıcı yalnızca kurulu PackPilot için kullanılır')
    runtime_root = Path(sys._MEIPASS)
    # Register modular paths without importing the mutable src package before
    # the signed overlay has been verified and installed.
    groups = ('ui', 'runner', 'release', 'github', 'signing', 'packaging')
    paths = (runtime_root, runtime_root / 'packpilot_core' / 'modules',
             *(runtime_root / 'src' / group for group in groups))
    for path in reversed(paths):
        if str(path) not in sys.path:
            sys.path.insert(0, str(path))
    from signed_code_overlay import install_code_overlay
    from secure_update import load_policy
    # Frozen Setup embeds these identity files; the externally signed bundle
    # cannot modify the bootstrap itself or the pinned trust policy.
    _vp = runtime_root / 'metadata' / 'VERSION.txt'
    base = (_vp if _vp.is_file() else runtime_root / 'VERSION.txt').read_text(encoding='utf-8').strip()
    verified_version = install_code_overlay(runtime_root, runtime_root / 'update-policy.json', min_version=base)
    if verified_version is not None:
        sys._packpilot_verified_code_version = verified_version
    # Explicit, non-publishing child operation for an installed one-folder
    # PackPilot; never try to execute a Python script via the frozen EXE.
    if len(sys.argv) > 1 and sys.argv[1] == '--packpilot-contract-delta':
        from contract_delivery_command import main as contract_delta_main
        return contract_delta_main(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == '--packpilot-delta-draft':
        from contract_delta_draft_cli import main as contract_draft_main
        return contract_draft_main(sys.argv[2:])
    app = importlib.import_module('main')
    if len(sys.argv) > 1 and sys.argv[1] == '--pilotage-cli':
        from frozen_cli import dispatch_child
        return dispatch_child(sys.argv[2:], runtime_root)
    if len(sys.argv) > 1 and sys.argv[1] == '--pilotage-smoke-test':
        return app._frozen_smoke_test()
    return app.main()


if __name__ == '__main__':
    raise SystemExit(start())
