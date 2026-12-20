"""Read-only readiness using existing recipes and tool discovery; executes no source."""
from importlib.util import find_spec
from pathlib import Path
import sys


def inspect(source, *, recipe=None, package_format='auto', tools=None, locator=None, source_profile=None):
    from local_source_prepare import _path_has_link_component
    from technology_detection import detect_project
    from generic_build_plan import plan_candidate, check_plan_tools
    from executable_tests import read_contract
    from test_recipes import describe, NoTestRecipe
    from tool_check import check_tools
    source = Path(source)
    if _path_has_link_component(source) or not source.is_dir():
        raise ValueError('Hazırlık kontrolü için normal bir kaynak klasörü gerekli')
    detected = detect_project(source)
    technology = detected['primary']
    if technology == 'unknown' and any(source.glob('*.py')):
        technology = 'python'
    tools = check_tools() if tools is None else tools
    blocked, notes = list(detected['issues']), []
    planned = {}
    if source_profile and source_profile.get('composite'):
        from source_windows_recipe import discover as discover_windows_recipe
        from project_windows_payload import discover as discover_payload
        try:
            recipe = discover_windows_recipe(source) if package_format != 'portable' else None
            payload = discover_payload(source) if recipe is None and package_format != 'portable' else None
            if recipe is None and payload is None:
                blocked.append('Çok bileşenli proje için doğrulanabilir genel Windows tarifi yok.')
            if package_format == 'portable':
                blocked.append('Bu çok bileşenli proje için Windows Setup seçin.')
            if recipe or payload:
                technology = 'source-windows-setup'
        except (OSError, ValueError) as exc:
            blocked.append(str(exc))
        notes.append('Kaynaktan keşfedilen Windows tarifi test ve derleme sırasında yeniden doğrulanır.')
    elif technology == 'python':
        if not getattr(sys, 'frozen', False) and find_spec('PyInstaller') is None:
            blocked.append('Bu Python ortamında PyInstaller eksik; araç hazırlığından kurun.')
        if getattr(sys, 'frozen', False):
            notes.append('Seçili derleme Python ortamı işlem başında ayrıca doğrulanacak.')
    elif technology != 'browser-extension':
        planned = plan_candidate(source, source.parent / 'Pilotage-Preview-Output', selected_recipe=recipe)
        checked = check_plan_tools(planned, locator=locator)
        blocked.extend(planned['issues'])
        if not checked['ready']:
            blocked.append('Eksik araç veya tarif: ' +
                           (', '.join(item['tool'] for item in checked['missing']) or checked['blocked_by']))
    if technology == 'rust':
        from rust_windows_adapter import ARCHIVES
        if package_format == 'setup' and planned.get('output_kind') in ARCHIVES:
            blocked.append('Bu Rust tarifi ZIP teslim eder; Otomatik veya Taşınabilir paket seçin.')
        if not tools.get('rustc', {}).get('installed'):
            blocked.append('Rust derleyicisi bulunamadı; rustup/MSVC araç zincirini hazırlayın.')
        notes.append('Windows Rust çıktısının mimarisi ve runtime dosyaları ayrıca doğrulanır. Tauri için WebView2 gerekebilir.')
    if planned.get('rust_electron'):
        if package_format == 'portable' or not tools.get('iscc', {}).get('installed'):
            blocked.append('Rust + Electron için ortak Inno Setup ve Setup/otomatik format gerekli.')
    rust_desktop = technology == 'rust' and planned.get('output_kind') == 'rust-windows-payload-candidate'
    if package_format == 'setup' and (technology == 'python' or rust_desktop) and not tools['iscc']['installed']:
        blocked.append('Setup için Inno Setup eksik; araçları hazırlayın veya taşınabilir paket seçin.')
    if package_format == 'auto' and (technology == 'python' or rust_desktop) and not tools['iscc']['installed']:
        notes.append('Inno Setup yok; taşınabilir ' + ('ZIP paketi' if technology == 'rust' else 'EXE') + ' oluşturulacak.')
    contract = read_contract(source)
    try:
        test = describe(source, 'generic-project', '')
        test_mode = 'Tarif bulundu: ' + test['mode'] + ' · henüz çalıştırılmadı'
    except NoTestRecipe:
        test_mode = ('Derlenmiş davranış sözleşmesi var · derlemeden sonra çalışacak' if contract
                     else 'Test keşfi işlemde yapılacak · test başarısı henüz yok')
    except ValueError as exc:
        if contract:
            test_mode = 'Derlenmiş davranış sözleşmesi var · derlemeden sonra çalışacak'
        else:
            test_mode = 'Test tarifi hazırlık gerektiriyor'
            notes.append(str(exc))
    notes.append('İmza ve yayın için ayrıca doğrulanmış uygulama/güncelleyici eşleştirmesi gerekir.')
    return {'schema': 1, 'technology': technology, 'ready_to_attempt': not blocked,
            'blocking': list(dict.fromkeys(blocked)), 'notes': notes,
            'test_recipe': test_mode, 'tests_verified': False, 'release_eligible': False}


def text(report):
    return '\n'.join([*(report['blocking'] or ['Araç ve tarif ön kontrolü tamamlandı; derleme başarısı henüz yok.']),
                      report['test_recipe'], *report['notes']])
