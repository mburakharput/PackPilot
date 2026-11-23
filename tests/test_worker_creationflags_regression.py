"""Windows process launch flags must preserve existing flags and tolerate empty options."""
import os
from types import SimpleNamespace

import worker_launch_plan


def _run(monkeypatch, tmp_path, flags):
    monkeypatch.setattr(worker_launch_plan, "os", SimpleNamespace(name="nt", environ=os.environ))
    monkeypatch.setattr(worker_launch_plan, "subprocess", SimpleNamespace(CREATE_NO_WINDOW=0x08000000))
    monkeypatch.setattr(worker_launch_plan, "popen_group_options", lambda: dict(flags))
    monkeypatch.setattr(worker_launch_plan, "adapt_child_command", lambda command, **kwargs: list(command))
    return worker_launch_plan.prepare_worker_launch(
        ["python", "--version"], {}, root=tmp_path, frozen=False, executable="python")


def test_empty_options_accept_windows_no_window_flag(monkeypatch, tmp_path):
    command, env, options = _run(monkeypatch, tmp_path, {})
    assert options == {"creationflags": 0x08000000}
    assert command == ["python", "--version"]
    assert env["PYTHONIOENCODING"] == "utf-8"


def test_preserves_existing_windows_process_group_flag(monkeypatch, tmp_path):
    _, _, options = _run(monkeypatch, tmp_path, {"creationflags": 0x00000200})
    assert options["creationflags"] == 0x08000200
