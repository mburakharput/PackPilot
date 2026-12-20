# Aşama 10 — Ed25519 anahtar rotasyonu

## Uygulama

- Mevcut kurulum kök açık anahtarı rotasyon zincirinin başlangıç noktası olarak korunur. Her yeni anahtarı zincirdeki o anki güvenilir anahtar imzalar.
- Uygulama kimliği, eski/yeni anahtar parmak izleri, artan sıra, benzersiz anahtarlar ve artan köprü sürümü doğrulanır. Replay, atlanan sıra, geri dönüş ve bozuk imza reddedilir.
- Rotasyon yalnızca kurulu sürüm imzalı köprü sürümüyle aynıysa uygulanır. Köprü sürümünden eski istemciler yeni anahtarla imzalanmış manifesti kabul etmez. Manifest şema 1 olarak kalır; mevcut güncelleme biçimi değişmez.
- Rotasyon belgesi önizlemesi salt okunurdur. Kalıcı güven politikası yazımı açık kullanıcı onayı ve kilitli atomik JSON güncellemesi gerektirir. Hata halinde önceki politika ve kök güven kaydı korunur.
- UI, yerel politika ve imzalı rotasyon belgesini seçtirir; parmak izi/sıra/sürüm özeti gösterildikten sonra ayrıca onay ister. Hiçbir anahtar üretimi, kurulum veya ağ keşfi yapılmaz.

## Doğrulama

- Aşama 10 odaklı testler: **8 geçti, 0 başarısız** (`tests/test_stage10_key_rotation.py`).
- İlgili güncelleme/rotasyon regresyonu: **68 geçti, 0 başarısız** (`test_stage10_key_rotation.py`, `test_secure_update_1319.py`, `test_update_manifest_recovery.py`, `test_r443_review_security_integration.py`).
- Resmi hedefli regresyon: **605 geçti, 0 başarısız, 7 atlandı** (612 test, 43 dosya; `evidence/Stage10-targeted-regression-2026-12-16.xml`). Atlanan Windows/filesystem korumalı durumlar ve Windows'a özgü gerçek derleyici testidir.
- Testlerde ephemeral Ed25519 anahtarları ve yalıtılmış geçici politika kullanıldı. Kullanıcının kurulu anahtarı/güven deposu değiştirilmedi; özel anahtarlar teslim arşivine veya kanıta yazılmadı.

## Kabul sınırı

Kaynak ve sentetik anahtarlı geçiş kabulü tamamlandı. Gerçek eski PackPilot kurulumundan imzalı köprü sürümüne Windows üzerinde canlı geçiş denenmedi; bunun için gerçek eski sürüm imajı, geçerli sürüm manifestleri ve kullanıcı tarafından yönetilen imzalı rotasyon belgesi gerekir. Dolayısıyla bu kanıt üretim rotasyonu/yayını veya Windows kurulum kabulü değildir. `release_ready=false` ve `publication_authorized=false` korunur.
