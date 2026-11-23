from pathlib import Path
from types import SimpleNamespace
from signing_dialog_default_folder import preferred_signing_folder

class Field:
    def __init__(self,text): self.value=str(text)
    def text(self): return self.value


def test_prefer_actual_registered_build_folder(tmp_path):
    folder=tmp_path/'actual_build'; folder.mkdir()
    host=SimpleNamespace(expert_package_output_folder=Field(folder))
    assert preferred_signing_folder(host)==str(folder)


def test_missing_folder_falls_back_to_saved_global_output(monkeypatch,tmp_path):
    import output_paths
    folder=tmp_path/'saved';folder.mkdir()
    monkeypatch.setattr(output_paths,'startup_output_root',lambda:folder)
    host=SimpleNamespace(expert_package_output_folder=Field(tmp_path/'deleted'))
    assert preferred_signing_folder(host)==str(folder)


def test_missing_registered_output_does_not_create_anything(monkeypatch,tmp_path):
    import output_paths
    missing=tmp_path/'missing'
    monkeypatch.setattr(output_paths,'startup_output_root',lambda:None)
    monkeypatch.setattr(output_paths,'desktop_path',lambda:tmp_path)
    host=SimpleNamespace(expert_package_output_folder=Field(missing))
    result=preferred_signing_folder(host)
    assert Path(result).is_dir()
    assert not missing.exists()
