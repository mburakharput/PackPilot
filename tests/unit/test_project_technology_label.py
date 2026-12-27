import json
from project_technology_label import label,local_label,electron_packager


def test_composite_label_keeps_framework_and_host_separate_from_packager(tmp_path):
    assert label('electron',package={'dependencies':{'next':'16'}})=='Next.js + Electron'
    (tmp_path/'package.json').write_text(json.dumps({'build':{'win':{'target':[{'target':'nsis','arch':['x64']}]}}}))
    assert electron_packager(tmp_path)=='NSIS'


def test_python_framework_is_declared_not_guessed(tmp_path):
    (tmp_path/'requirements.txt').write_text('PySide6>=6\n')
    assert local_label(tmp_path,'python')=='Python + PySide6'


def test_unknown_packager_is_not_reported_as_nsis(tmp_path):
    assert electron_packager(tmp_path)=='Proje kurulum tarifi'
