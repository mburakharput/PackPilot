"""Unit tests for multi-family operation journal stages and progress indicators."""
from __future__ import annotations

from pathlib import Path
import pytest

from packpilot_core.modules.build_log_progress import BuildLogMilestones
from packpilot_core.modules.operation_stages import stage_from_line
from packpilot_core.modules.overall_progress import OverallProgress, plan_workload


@pytest.mark.parametrize(
    ('line', 'expected'),
    [
        ('Running cargo test --locked', 'Test çıktıları alınıyor'),
        ('dotnet test App.Tests.csproj', 'Test çıktıları alınıyor'),
        ('go test ./...', 'Test çıktıları alınıyor'),
        ('flutter test', 'Test çıktıları alınıyor'),
        ('zig build test', 'Test çıktıları alınıyor'),
        ('cargo build --release', 'Uygulama derleniyor'),
        ('dotnet publish App.csproj -c Release', 'Uygulama derleniyor'),
        ('go build -trimpath -o app.exe .', 'Uygulama derleniyor'),
        ('cmake --build build --config Release', 'Uygulama derleniyor'),
        ('mvn package -B', 'Uygulama derleniyor'),
        ('flutter build windows --release', 'Uygulama derleniyor'),
        ('nim c -d:release hello.nim', 'Uygulama derleniyor'),
        ('lazbuild app.lpi', 'Uygulama derleniyor'),
        ('electron-builder --win', 'Kurulum paketi derleniyor'),
        ('ISCC.exe setup.iss', 'Kurulum paketi derleniyor'),
        ('SHA-256 doğrulandı', 'Paket doğrulanıyor'),
    ],
)
def test_stage_from_line_recognizes_all_families(line: str, expected: str):
    assert stage_from_line(line) == expected


def test_build_log_milestones_cover_multi_family_outputs():
    tracker = BuildLogMilestones()
    assert tracker.accept('-- Configuring done (1.1s)')[0] == .20
    assert tracker.accept('-- Generating done (0.0s)')[0] == .30
    assert tracker.accept('[2/2] Linking CXX executable smoke_cpp.exe')[0] == .72
    assert tracker.accept('Compressing Setup program executable')[0] == .80
    assert tracker.accept('Successful compile (1,469 sec)')[0] == .94
    assert tracker.accept('SOURCE_RECIPE_SETUP_VERIFIED=ok')[0] == .97
    # Monotonic: earlier milestones cannot move progress backwards
    assert tracker.accept("Finished `release` profile [optimized]") is None
    fresh = BuildLogMilestones()
    assert fresh.accept("Finished 'release' profile [optimized]")[0] == .72
    assert BuildLogMilestones().accept('[INFO] BUILD SUCCESS')[0] == .72
    assert BuildLogMilestones().accept('BUILD SUCCESSFUL in 4s')[0] == .72
    assert BuildLogMilestones().accept('Built build\\windows\\x64\\runner\\Release')[0] == .72
    assert BuildLogMilestones().accept('hello.nim [SuccessX]')[0] == .72
    assert BuildLogMilestones().accept('Linking C:\\out\\hello.exe')[0] == .72


def test_plan_workload_detects_new_families_and_tests(tmp_path: Path):
    src = tmp_path / 'multi'
    src.mkdir()
    (src / 'Cargo.toml').write_text('[package]\nname="x"\n', encoding='utf-8')
    (src / 'go.mod').write_text('module x\n', encoding='utf-8')
    (src / 'main_test.go').write_text('package main\nfunc TestA(t *testing.T) {}\nfunc TestB(t *testing.T) {}\n', encoding='utf-8')
    (src / 'build.zig').write_text('', encoding='utf-8')
    (src / 'demo.nimble').write_text('', encoding='utf-8')
    (src / 'App.fsproj').write_text('<Project/>', encoding='utf-8')
    (src / 'composer.json').write_text('{}', encoding='utf-8')
    (src / 'project.godot').write_text('', encoding='utf-8')

    audit = plan_workload(['python', '--source', str(src)])
    techs = set(audit['technologies'])
    assert {'rust', 'go', 'zig', 'nim', 'dotnet', 'php', 'godot'} <= techs
    assert audit['tests'] == 2

    prog = OverallProgress(plan=audit)
    assert prog.weights[3] == 65.0  # Rust baseline (130.0) * min scale (0.5)
