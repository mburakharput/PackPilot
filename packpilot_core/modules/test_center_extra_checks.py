"""Independent read-only test-center checks; no build, run, merge or publication."""
import json
from pathlib import Path


def github_pr_status(app, number):
    from github_pr_gate import read_pr
    repo, data, ready, reasons = read_pr(app, number)
    checks = data.get('statusCheckRollup') or []
    lines = [f'Depo: {repo}', f'PR: #{number} · {data.get("title", "")}',
             f'Durum: {data.get("state")} · Taslak: {bool(data.get("isDraft"))}',
             f'Commit SHA: {data.get("headRefOid")}', f'CI kontrolü sayısı: {len(checks)}']
    for check in checks[:50]:
        name = check.get('name') or check.get('context') or 'Kontrol'
        state = check.get('conclusion') or check.get('status') or check.get('state') or 'bilinmiyor'
        lines.append(f'  {name}: {state}')
    lines.extend(['Ön kontrol: ' + ('Uygun görünüyor' if ready else 'Ek kontroller gerekli'),
                  *['- ' + reason for reason in reasons],
                  'Salt okunur inceleme. PR birleştirilmedi veya yayımlanmadı.'])
    return '\n'.join(lines)


def process_snapshot(pid, *, psutil_module=None):
    if not isinstance(pid, int) or not 1 <= pid <= 2**31-1:
        raise ValueError('Geçerli bir çalışan işlem kimliği (PID) girin.')
    if psutil_module is None:
        try:
            import psutil as psutil_module
        except ImportError as exc:
            raise RuntimeError('Performans ölçümü için psutil eksik; araçlar bölümünden kurun.') from exc
    process = psutil_module.Process(pid)
    cpu = process.cpu_percent(interval=0.2)
    memory = process.memory_info().rss
    return (f'PID: {pid}\nCPU (0,2 sn örneklem): %{cpu:.1f}\n'
            f'RAM (RSS): {memory / (1024 * 1024):.1f} MiB\n'
            'Anlık ölçümdür; başlangıç süresi, disk veya uzun dönem kararlılık testi değildir.')


def package_preflight(artifact, receipt_file):
    from build_receipt import verify_receipt
    artifact = Path(artifact)
    receipt_file = Path(receipt_file)
    if artifact.is_symlink() or receipt_file.is_symlink() or not artifact.is_file() or not receipt_file.is_file():
        raise ValueError('Normal paket dosyası ve JSON paket kaydı seçilmelidir.')
    if artifact.stat().st_size == 0 or receipt_file.stat().st_size > 256 * 1024:
        raise ValueError('Paket boş veya paket kaydı izin verilen boyuttan büyük.')
    data = json.loads(receipt_file.read_text(encoding='utf-8-sig'))
    result = verify_receipt(artifact, data)
    return (f'Paket: {artifact.name}\nUygulama: {result.get("app", "bilinmiyor")}\n'
            f'Sürüm: {result.get("version", "bilinmiyor")}\n'
            'Bütünlük: paket kaydı ile eşleşiyor\n'
            'Bu kontrol kurulum, imza, Windows testleri veya yayın uygunluğunu doğrulamaz.\n'
            'Yayın yetkisi verilmedi.')
