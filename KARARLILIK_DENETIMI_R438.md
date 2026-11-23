# PackPilot r438 — Kararlılık denetimi (23 Kasım 2026)

## Kapsam ve yöntem
Kaynak tabanı: `PackPilot-1.3.24-r438-Guvenli-Test-Bagimlilik-Duzeltmesi-Tam-Kaynak.zip`.
Bu tur, gerçek Windows kurulum veya MediaSist uçtan uca testi **değildir**. Linux/Python 3.13 ortamında seçilmiş kaynak hijyeni, güvenlik, test keşfi, bağımlılık zinciri, test kanıtı, tarif, GitHub iş akışı ve derleme tarifi testleri çalıştırıldı. Qt/PySide6 kurulu olmadığından gerçek masaüstü pencere doğrulaması yapılmadı.

## Gerçek hata ve yapılan düzeltme
- Paket metaverisinde `development_revision=r438` olmasına karşın `source_patch_revision=r435` kalmıştı. Kaynağın mevcut `tests/test_r288_source_hygiene.py::test_current_docs_and_metadata` testi bunu tespit etti. `source_patch_revision` değeri `r438` olarak düzeltildi.
- `PACKAGE_INFO.json` içindeki `current_report` artık pakette bulunmayan `R438_IMZA_ON_KONTROLU_VE_YAYIN_KIMLIGI.md` dosyasına işaret ediyordu. Yeni denetim raporu (`KARARLILIK_DENETIMI_R438.md`) güncel rapor olarak belirlendi.
- Geliştirme sürümü ve rapor bağlantısını kontrol eden regresyon testi eklendi. Bu kontrolleri devre dışı bırakma yoluna gidilmedi.

## Doğrulamalar
- Genişletilmiş ilk güvenlik/test akışı: **56 başarılı** (`test_r288_source_hygiene`, GitHub PR kapıları, manuel CI, artifact/signature doğrulama, `-r` requirements güvenliği, test kanıtı, genel tarif ve makbuz).
- Ek tarif/kanıt/derleme entegrasyon seçkisi: **64 başarılı** (`test_r290_manual_suite_and_receipt`, `test_r293_suite_profiles`, `test_generic_build_plan`, `test_build_recipes`, `test_runner_evidence`, `test_common_evidence_link`, `test_common_evidence_status`, `test_ci_test_discovery`).
- Toplam **120 test** başarıyla çalıştırıldı (iki ayrı pytest çağrısı). Yeni metaveri regresyon testi ayrı çalıştırıldı.

## Henüz geçilmemiş kabul kapıları
1. Windows üzerinde PackPilot kendi test sözleşmesiyle **gerçek** `Proje testlerini çalıştır` süreci ve bağımlılık ortamı kurulumu.
2. Windows/PySide6 arayüzü; 800×600 ve 1024×768 çözünürlüklerde sayfa/buton hizası.
3. MediaSist ile Test Merkezi → Derleme Merkezi başarılı test kanıtı yeniden kullanım senaryosu.
4. Gerçek Setup çıktısı, kurulum ön kontrolü, iptal/geri alma, imzalama ve GitHub **taslak** yayın zinciri. Gerçek yayına geçiş ayrıca kullanıcı onayı gerektirir.
5. Tam pytest paketi ve Windows platforma özgü kontroller. Bu turdaki seçili 120 test, tam regresyon olarak yorumlanmamalı.

## Kararlılık kuralı
Bir kaynak paketi yalnızca seçili testleri geçti diye `release-ready` sayılamaz. Windows uçtan uca kabul tamamlanana kadar `PACKAGE_INFO.json` içindeki `full_regression_complete=false`, `publication_authorized=false`, `status=development_candidate_not_release_ready` durumları korunur.

## Sonraki hata ayıklama yöntemi
- Hata aşamasını, kullanılan reçete/sözleşme kimliğini ve kaynak özetini birlikte kaydet.
- Yeni sorun tespit edilince yalnızca o hataya özel değil, önceki kapıları kapsayan toplu regresyonu çalıştır.
- Geliştirme ortamında doğrulanamayan Windows/Qt adımlarını açıkça 'doğrulanmadı' olarak işaretle.

- Sekizinci regresyon: `current_report` için güvenli `docs/` yolu kabulü; ayrıntılar `docs/R438_REGRESYON_SEKIZINCI_HATA_DUZELTMESI.md`.
