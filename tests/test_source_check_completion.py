from pathlib import Path
from operation_result_summary import result_text


def test_source_check_does_not_require_installer(tmp_path):
    message = result_text(0, tmp_path, None, 'source_check')
    assert 'Kaynak alma ve sürüm kontrolü tamamlandı' in message
    assert 'kurulum paketi oluşturmaz' in message
    assert 'doğrulanamadı' not in message


def test_source_check_failure_is_not_success(tmp_path):
    assert 'başarısız' in result_text(1, tmp_path, None, 'source_check')


def test_main_detects_check_only_workflow():
    main = "\n".join(
        (Path(__file__).resolve().parents[1] / filename).read_text(encoding="utf-8-sig")
        for filename in ('main.py', 'src/runner/worker_operation_classification.py')
    )
    assert "program == 'workflow.py' and '--check-only' in command" in main


def test_windows_test_page_gives_more_space_to_table():
    source = (Path(__file__).resolve().parents[1] / 'src/ui/windows_test_center_dialog.py').read_text(encoding='utf-8')
    assert 'file_grid.addLayout(line, 0, field_index)' in source
    assert 'extra_grid.addLayout(line, (field_index - 2) // 2, (field_index - 2) % 2)' in source
    assert 'self.extra_files.hide()' in source
    assert 'layout.addWidget(self.table, 3)' in source
