"""Opt-in PE import closure from declared, source-owned redistributable folders.

Never searches PATH, downloads DLLs or copies arbitrary system libraries.
This is static import evidence, not a clean-machine runtime acceptance test.
"""
from pathlib import Path
import re
import shutil

# Stable Windows OS components, not VC++/GTK/WebView2 redistributables.
SYSTEM = frozenset('advapi32 bcrypt bcryptprimitives cabinet cfgmgr32 clbcatq comctl32 comdlg32 crypt32 cryptbase cryptnet cryptui d2d1 d3d9 d3d11 d3d12 dcomp dbghelp dnsapi dwmapi dwrite dxgi gdi32 gdi32full hid imm32 iphlpapi kernel32 kernelbase mpr msimg32 msvcrt ncrypt netapi32 normaliz ntdll ole32 oleacc oleaut32 opengl32 powrprof propsys psapi rpcrt4 secur32 setupapi shcore shell32 shlwapi user32 userenv usp10 uxtheme version winhttp wininet winmm winspool wintrust wlanapi ws2_32 wtsapi32 ucrtbase'.split())
DLL_NAME = re.compile(r'[A-Za-z0-9_.+-]{1,180}\.dll\Z', re.I)


def imports(path):
    import pefile
    pe = pefile.PE(str(path), fast_load=True)
    try:
        pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_IMPORT'],
                                               pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT']])
        return {entry.dll.decode('ascii') for key in ('DIRECTORY_ENTRY_IMPORT','DIRECTORY_ENTRY_DELAY_IMPORT')
                for entry in getattr(pe, key, [])}
    finally:
        pe.close()


def collect(root, payload, executable, directories):
    from rust_windows_adapter import safe, verify_dll
    from candidate_validation import _files_in
    from packaging_contract import pe_architecture
    from local_source_prepare import _is_excluded
    from path_safety import validate_upload_relative_path
    if not isinstance(directories, list) or len(directories) > 32:
        raise ValueError('Rust runtime_dirs listesi geçersiz.')
    sources = {}
    for name in directories:
        folder = safe(root, name)
        if not folder.is_dir():
            raise ValueError('Rust runtime dizini bulunamadı: ' + name)
        for p in _files_in(folder):
            relative = p.relative_to(root)
            validate_upload_relative_path(relative.as_posix())
            if any(_is_excluded(part) for part in relative.parts):
                raise ValueError('Rust runtime kaynağı güvenli değil: ' + relative.as_posix())
            if p.suffix.lower() != '.dll':
                continue
            key = p.name.casefold()
            if key in sources and sources[key] != p:
                raise ValueError('Birden fazla runtime DLL adayı: ' + p.name)
            sources[key] = p
            if len(sources) > 2048:
                raise ValueError('Rust runtime DLL tarama sınırı aşıldı.')
    architecture = pe_architecture(executable)
    staged = {p.name.casefold(): p for p in payload.iterdir() if p.is_file() and p.suffix.lower() == '.dll'}
    pending = [executable, *staged.values()]
    seen = set()
    collected = []
    while pending:
        path = pending.pop()
        if path in seen:
            continue
        seen.add(path)
        if len(seen) > 512:
            raise ValueError('Rust runtime bağımlılık sınırı aşıldı.')
        for name in sorted(imports(path), key=str.casefold):
            if not DLL_NAME.fullmatch(name):
                raise ValueError('Geçersiz PE import DLL adı.')
            key = name.casefold()
            if key[:-4] in SYSTEM or key.startswith(('api-ms-win-', 'ext-ms-win-')):
                continue
            if key in staged:
                pending.append(staged[key])
                continue
            candidate = sources.get(key)
            if candidate is None:
                raise ValueError('Eksik Rust runtime DLL (kaynak runtime_dirs içinde): ' + name)
            verify_dll(candidate)
            if pe_architecture(candidate) != architecture:
                raise ValueError('Rust runtime DLL mimarisi uyuşmuyor: ' + name)
            dest = payload / candidate.name
            if dest.exists():
                raise ValueError('Rust runtime DLL çakışması: ' + name)
            shutil.copy2(candidate, dest)
            staged[key] = dest
            collected.append(dest.name)
            pending.append(dest)
    return sorted(collected, key=str.casefold)
