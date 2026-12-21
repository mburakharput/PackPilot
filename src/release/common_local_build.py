"""Local reviewed build commands. No signing, Actions or publication."""
from project_registry import registry_path
from core_workflow_evidence import process_succeeded
import subprocess
import sys
from pathlib import Path


def _registered_generic_plan(source, app, version, output, *, registry=None):
    """Use the same guarded builder for every user-registered application.

    This resolves a *candidate*, not a release authorization. The existing
    release/receipt gates remain responsible for accepting any produced output.
    """
    from project_registry import load
    from generic_build_plan import plan_candidate
    source = Path(source).expanduser().resolve()
    output = Path(output).expanduser().resolve()
    registry = Path(registry) if registry is not None else registry_path()
    project = next((item for item in load(registry)
                    if item['id'] == app and item['enabled']), None)
    if project is None:
        return None
    candidate = plan_candidate(source, output)
    # Python projects do not require a checked-in PyInstaller .spec. The
    # supported generic_exe path generates its PyInstaller command from one
    # independently checked entry and the user's package configuration.
    generated_python_entry = None
    missing_spec_only = (candidate.get('technology') == 'python'
                         and not candidate.get('selection_required')
                         and candidate.get('issues') == [
                             'PyInstaller .spec tarifi bulunamadı; genel paketleme tahmin edilmedi'])
    if missing_spec_only:
        from generic_exe import choose_entry, checked_file
        saved_entry = (project.get('recipe') or {}).get('entry')
        entry = choose_entry(source, saved_entry)
        # Inferred entry files must pass the same path/link validation as an
        # explicit entry; never execute an unverified symlink or a path outside
        # the selected source.
        entry = checked_file(source, entry.relative_to(source).as_posix())
        generated_python_entry = entry.relative_to(source).as_posix()
    elif candidate.get('issues') or candidate.get('selection_required') or not candidate.get('steps'):
        raise ValueError('Genel derleme tarifi doğrulanamadı: ' + '; '.join(candidate.get('issues') or ['tarif eksik']))
    if not generated_python_entry and not candidate.get('output_kind'):
        raise ValueError('Genel derleme çıktı türü belirlenemedi')
    # This is an explicitly authorized local candidate build, NOT publication.
    command = [sys.executable, str(Path(__file__).resolve().parents[2] / 'src' / 'packaging' / 'generic_exe.py'),
               '--source', str(source), '--output', str(output),
               '--name', project['name'], '--version', str(version),
               '--require-test-evidence', '--managed-jobs', str(output / '.packpilot-managed-jobs'),
               '--authorized']
    if generated_python_entry:
        command += ['--entry', generated_python_entry]
    return command


def plan(source, app, version, output):
    """Plan only registered, technology-derived builds; never select by app name.

    Unregistered legacy catalog entries are deliberately not executable via
    this shared entry point.  They must first be registered and inspected
    under the same generic safeguards as every other project.
    """
    generic = _registered_generic_plan(source, app, version, output)
    if generic is None:
        raise ValueError('Uygulama kaydı bulunamadı; genel derleme için Uygulamalarım üzerinden kaydedin')
    return generic


def execute(source, app, version, output, *, authorized=False, runner=None):
    if not authorized:
        raise ValueError('Yerel derleme yetkisi gerekli')
    command = plan(source, app, version, output)
    # One generic runner for every registered application: first obtain a
    # source-and-recipe-bound test receipt, then build against that exact
    # receipt. A passing process exit alone never authorizes publication.
    test_command = [*command, '--test-only']
    executor = runner or subprocess.run
    test_result = executor(test_command, cwd=str(source), check=False)
    if not process_succeeded(test_result.returncode):
        raise RuntimeError('Kaynak testleri başarısız; genel derleme başlatılmadı')
    result = executor(command, cwd=str(source), check=False)
    if not process_succeeded(result.returncode):
        raise RuntimeError('Yerel derleme başarısız')
    return result
