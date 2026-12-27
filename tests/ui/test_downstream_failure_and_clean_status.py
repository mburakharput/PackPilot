"""r434: do not mistake a newer unavailable dependency for an auditok failure."""
import os
from pathlib import Path
from types import SimpleNamespace
import pytest

from project_test_environment import _other_unavailable, prepare


def test_downstream_requirement_detection():
    assert _other_unavailable(['ERROR: No matching distribution found for srt>=3.0.0'], 'auditok') == 'srt>=3.0.0'
    assert _other_unavailable(['ERROR: No matching distribution found for auditok==0.1.5'], 'auditok') is None


def test_experimental_recovery_reports_new_missing_dependency_once(tmp_path):
    from tests.packaging.test_local_wheel_recovery import make_wheel
    src=tmp_path/'src'; root=tmp_path/('f'*24)
    spec={'source':str(src),'root':root,'python':_venv_python(root),'marker':root/'packpilot-ready.json',
          'key':'f'*24,'base_python':'/bin/python3','python_version':(3,12,0), 'inputs':{},
          'dependencies':['ffsubsync==0.5.1+mediasist.1']}
    logs=[]; patched_attempts=[]
    def run(argv,*,cwd,env,on_line):
        if 'venv' in argv:
            exe=_venv_python(Path(argv[-1])); exe.parent.mkdir(parents=True,exist_ok=True); exe.touch()
        elif 'download' in argv:
            make_wheel(Path(argv[argv.index('--dest')+1]))
        elif 'install' in argv:
            joined=' '.join(map(str,argv))
            if 'mediasist.1' in joined:
                on_line('ERROR: No matching distribution found for ffsubsync==0.5.1+mediasist.1 (from versions: 0.5.1)')
                return SimpleNamespace(returncode=1)
            if 'patched-' in joined:
                patched_attempts.append(joined)
                on_line('ERROR: No matching distribution found for srt>=3.0.0 (from versions: none)')
                return SimpleNamespace(returncode=1)
            on_line('ERROR: No matching distribution found for auditok==0.1.5 (from versions: 0.2.0, 0.3.0, 0.4.2)')
            return SimpleNamespace(returncode=1)
        return SimpleNamespace(returncode=0)
    with pytest.raises(RuntimeError, match=r'srt>=3\.0\.0'):
        prepare(spec,run=run,emit=logs.append,policy='experimental')
    assert len(patched_attempts)==1
    assert any('blocked-downstream' in line for line in logs)
    assert not root.exists()


def test_active_journal_redundant_text_is_removed():
    main=(Path(__file__).resolve().parents[2]/'main.py').read_text(encoding='utf-8')
    assert "f'{section} devam ediyor…'" not in main
    assert 'self.progress_status.setVisible(result is not None)' in main


def _venv_python(root):
    """Match the production venv layout on Windows and POSIX."""
    return root / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
