"""Regression coverage for large local source selection (MediaSist freeze)."""
from pathlib import Path
from source_candidates import discover_candidates


def test_excluded_dependency_trees_are_not_descended(tmp_path, monkeypatch):
    import source_candidates
    root = tmp_path / 'MediaSist'
    root.mkdir()
    (root / 'main.py').write_text('print("ok")', encoding='utf-8')
    for name in ('node_modules', '.git', 'venv', 'dist'):
        child = root / name
        child.mkdir()
        (child / 'app.py').write_text('pass', encoding='utf-8')
    walked = []
    actual = source_candidates.os.walk

    def guarded_walk(path, *args, **kwargs):
        for item in actual(path, *args, **kwargs):
            walked.append(str(item[0]))
            yield item

    monkeypatch.setattr(source_candidates.os, 'walk', guarded_walk)
    result = discover_candidates(root)
    assert result['python_entries'] == ['main.py']
    assert not any(part in ('node_modules', '.git', 'venv', 'dist')
                   for visited in walked for part in Path(visited).parts)


def test_source_metadata_inspection_is_off_gui_thread():
    main = (Path(__file__).parents[1] / 'src/packaging/expert_profile_actions.py').read_text(encoding='utf-8')
    section = main.split('def _refresh_expert_profile(', 1)[1]
    worker = (Path(__file__).parents[1] / 'src/packaging/source_inspection_worker.py').read_text(encoding='utf-8')
    assert 'start_source_inspection(' in section
    assert 'request_id=request_id, context=context' in section
    assert 'threading.Thread(target=inspect_in_background, daemon=True' in worker
    assert 'signals_ref = weakref.ref(signals)' in worker
    assert 'owner.completed.emit(' in worker
    assert "deliver = not shutdown.is_set() and state['latest'] == rid" in worker
    assert 'except RuntimeError as exc:' in worker
    assert 'request_id != self._profile_inspection_id' in main.split('def _on_profile_inspected(', 1)[1].split('def _refresh_expert_profile(', 1)[0]
    assert 'inspect_profile(context[2], mode=context[1], include_icon=True)' in worker
    identity = (Path(__file__).parents[1] / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
    identity = identity.split('def refresh_source_identity(host):', 1)[1].split('def remember_job(', 1)[0]
    assert 'safe_project_icon(' not in identity
    assert "_source_icon_cache" in identity
