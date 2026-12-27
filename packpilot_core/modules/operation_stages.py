"""Conservative, display-only interpretation of local operation output.

Do not fabricate percentages: build tools do not expose a shared progress metric.
"""

def stage_from_line(message: str) -> str | None:
    text = message.casefold()
    if not text.strip():
        return None
    if 'job_created=' in text or 'kaynak' in text and ('indir' in text or 'çek' in text):
        return 'Kaynaklar hazırlanıyor'
    if any(tok in text for tok in (
        'pytest', 'tests passed', 'testler', 'cargo test', 'dotnet test',
        'go test', 'ctest', 'mvn test', 'gradle test', 'flutter test',
        'vitest', 'jest', 'test result: ok', 'test run succeeded',
        'zig build test', 'mix test', 'nimble test', 'composer test', 'rspec',
    )):
        return 'Test çıktıları alınıyor'
    if any(tok in text for tok in (
        'inno setup', 'iscc.exe', 'successful compile',
        'electron-builder', 'electron-forge',
    )):
        return 'Kurulum paketi derleniyor'
    if any(tok in text for tok in (
        'pyinstaller', 'building exe', 'nuitka', 'briefcase', 'cx_freeze',
        'cargo build', 'rustc', 'dotnet publish', 'go build',
        'cmake --build', 'ninja', 'meson compile', 'mvn package',
        'gradle build', 'jpackage', 'flutter build', 'zig build',
        'nim c', 'lazbuild', 'mix release', 'godot --headless',
        'linking cxx executable', 'linking c executable',
    )):
        return 'Uygulama derleniyor'
    if 'sha-256' in text or 'sha256' in text or 'doğrula' in text:
        return 'Paket doğrulanıyor'
    return None
