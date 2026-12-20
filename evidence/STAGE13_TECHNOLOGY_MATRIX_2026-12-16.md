# Aşama 13 — Teknoloji ve hedef kabul sicili

## Kaynak işi

- Kabul inceleyicisi artık `verified`, `failed`, `skipped`, `unsupported`, `environment_blocked` ve `not_run` durumlarını ayrı tutar. Doğrulanmış/başarısız kontroller için günlük SHA-256 kanıtı zorunlu; atlanan/engelli kontroller için gerekçe gerekli. Legacy `passed` kaydı yalnız eski imzalı belge uyumluluğu için `verified` olarak okunur.
- İmzalı kabul belgesi teknoloji, adapter, mimari, kaynak SHA-256, ürün SHA-256, SDK ve toolchain sürümlerini, Windows oturumunu ve her kontrolün günlük SHA-256'sını bağlar. Bağımsız tester anahtarı doğrulaması olmadan seviye yükselmez.
- `tools/build_acceptance_matrix.py` sekiz desteklenen teknoloji ailesini x86/x64/ARM64 için listeler. Deklaratif destek durumunu gerçek kabulden ayırır ve kaynak kod envanterini hash'ler.

## Güncel sicil görüntüsü

- Kaynak revizyonu: `r441-stage13-registry-check-2026-12-16`
- Kaynak kod envanterindeki dosyalar: **1356**
- Kaynak kod envanteri SHA-256: `f3df3ecc2b89cf2e477ac1cbeea5528c589b46987a79cc5d0413ad25d770f990`
- Teknoloji aileleri: **8**; mimari hedef matrisi: **24** hücre
- Bağımsız imzalı kabul kanıtı bulunmayan hücre kontrolleri `not_recorded` (**294 kontrol**); adapter'ın hedeflemeyi desteklemediği kontroller `unsupported` (**42 kontrol**). Hiçbir deklaratif prob veya sentetik test `verified` yapılmadı.
- Tam makinece okunur snapshot: `evidence/STAGE13_TECHNOLOGY_MATRIX_2026-12-16.json`.

## Doğrulama

- Aşama 13 odaklı sicil regresyonu: **31 geçti, 0 başarısız** (`tests/test_stage11_14_continuation.py`).
- Resmi hedefli regresyon: **618 geçti, 0 başarısız, 7 atlandı** (625 test, 43 dosya, 78,47 sn). Kanıt: `evidence/Stage13-targeted-regression-2026-12-16.xml`. Atlananlar Windows dosya adı/harf davranışı, Windows dışı koruma ve gerçek Windows derleyici kabulidir.

## Kabul sınırı

Kaynak/sicil mekanizması uygulandı; Aşama 13 kabul işi tamamlanmadı. Gerçek teknoloji × mimari Windows derlemeleri, linker, Portable/Setup, temiz kurulum, yükseltme, kaldırma ve imza kanıtları yok. Aşama 11'deki Windows Sandbox özelliği/CLI engeli ve Aşama 12'deki gerçek çapraz hedef derlemeleri de devam ediyor. Sentetik test kanıtları bağımsız Windows kaydı sayılmadı. `full_windows_verified=false`, `release_ready=false`, `publication_authorized=false`.
