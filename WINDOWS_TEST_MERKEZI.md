# Ortak Windows Kurulum ve Güncelleme Test Merkezi

`common_windows_test_center.py` tüm Windows uygulamaları için aynı denetim listesini hazırlar.

- `plan(artifact, receipt)`: Kaynağa bağlı, çalıştırılmamış altı denetim oluşturur.
- `verify(artifact, receipt, evidence, signature, trusted_test_key, trusted_publisher_key=None)`: Var olan `windows_install_test_gate` üzerinden Ed25519 imzalı bağımsız Windows test kanıtlarını doğrular.
- Doğrulama yalnızca Windows'ta gerçekten üretilmiş, güvenilir test anahtarıyla imzalanmış kanıtlar için başarılı olur.
- Dosya kaydı, Windows testini çalıştırmaz; onay, imza veya yayınlama yetkisi vermez.
- Masaüstü arayüzüne yeni bir düğme henüz eklenmedi. Bu sürüm doğrulama çekirdeğidir.
