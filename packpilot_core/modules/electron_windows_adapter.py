"""Wrap a real Electron unpacked runtime in the shared Inno Setup template."""
from pathlib import Path


def unpacked_payloads(source, executable_name=None):
    source = Path(source)
    candidates = [*(source / 'dist').glob('*-unpacked'), *(source / 'out').glob('*-win32-*')]
    from local_source_prepare import _file_manifest
    result = []
    for folder in candidates:
        if not folder.is_dir():
            continue
        _file_manifest(folder)  # Reject links throughout the runtime tree.
        resources = folder / 'resources'
        if not ((resources / 'app.asar').is_file() or (resources / 'app' / 'package.json').is_file()):
            raise ValueError('Electron app.asar veya resources/app/package.json eksik.')
        executables = list(folder.glob('*.exe'))
        if executable_name and (folder / executable_name) in executables:
            executables = [folder / executable_name]
        if len(executables) != 1:
            raise ValueError('Electron çalışma alanında tek ana EXE bulunmalı.')
        result.append((folder, executables[0]))
    return result


def standard_setup(args, work, source, *, cancelled=None, application_validator=None):
    from generic_windows_setup import installer_compiler, choose_icon, create_installer
    payloads = unpacked_payloads(source, args.name + '.exe')
    if not payloads:
        if args.package_format == 'setup':
            raise ValueError('Ortak Inno Setup için Electron unpacked çalışma zamanı çıktısı gerekli.')
        return None
    if len(payloads) != 1:
        raise ValueError('Birden fazla Electron hedefi var; tek mimarili bir tarif seçin.')
    compiler = installer_compiler(args.package_format)
    if not compiler:
        return None
    folder, executable = payloads[0]
    from release_config_binding import copy_payload
    copy_payload(args, source, folder / 'resources')
    from candidate_validation import verify_candidate
    from packaging_contract import verify_pe_metadata
    from build_receipt import sha256
    import json
    from native_metadata import ensure_generated_identity
    args.application_metadata = ensure_generated_identity(executable, args.delivery_identity,
                                                         choose_icon(source,args.icon), work_root=work)
    integrity = verify_candidate(folder, 'electron-app', output_kind='electron-app-image-candidate')
    args.runtime_payload_evidence = {'technology': 'electron', 'checks': ['complete-unpacked-runtime',
                                     'application-resources-present'], 'installation_tested': False,
                                     'launch_tested': False, 'inventory_sha256': integrity['inventory_sha256']}
    print('CANDIDATE_INTEGRITY_VERIFIED=' + json.dumps(integrity, ensure_ascii=True), flush=True)
    before = integrity['inventory_sha256']
    if application_validator:
        application_validator(executable)
    if verify_candidate(folder, 'electron-app')['inventory_sha256'] != before:
        raise ValueError('Electron davranış testi sırasında uygulama dosyaları değişti.')
    args.build_tools.append({'tool': 'Inno Setup', 'path': compiler})
    return create_installer(work, executable, folder, args.name, args.version, args.publisher,
                            choose_icon(source, args.icon), compiler,
                            metadata=args.delivery_identity, cancelled=cancelled)


def portable_payload(args, work, source, *, application_validator=None):
    """Validate and return an unpacked Electron application folder without creating an installer."""
    import json
    from candidate_validation import verify_candidate
    from generic_windows_setup import choose_icon
    from native_metadata import ensure_generated_identity

    payloads = unpacked_payloads(source, args.name + '.exe')
    if not payloads:
        raise ValueError('Taşınabilir Electron çıktısı için unpacked uygulama klasörü bulunamadı.')
    if len(payloads) != 1:
        raise ValueError('Birden fazla Electron hedefi var; tek mimarili bir tarif seçin.')
    folder, executable = payloads[0]
    from release_config_binding import copy_payload
    copy_payload(args, source, folder / 'resources')
    if getattr(args, 'delivery_identity', None):
        args.application_metadata = ensure_generated_identity(
            executable, args.delivery_identity, choose_icon(source, args.icon), work_root=work)
        from packaging_contract import pe_architecture
        args.delivery_identity['architecture'] = pe_architecture(executable)
    integrity = verify_candidate(folder, 'electron-app', output_kind='electron-app-image-candidate')
    args.runtime_payload_evidence = {
        'technology': 'electron',
        'checks': ['complete-unpacked-runtime', 'application-resources-present'],
        'installation_tested': False,
        'launch_tested': False,
        'inventory_sha256': integrity['inventory_sha256'],
    }
    print('CANDIDATE_INTEGRITY_VERIFIED=' + json.dumps(integrity, ensure_ascii=True), flush=True)
    before = integrity['inventory_sha256']
    if application_validator:
        application_validator(executable)
    if verify_candidate(folder, 'electron-app')['inventory_sha256'] != before:
        raise ValueError('Electron davranış testi sırasında uygulama dosyaları değişti.')
    return folder, executable
