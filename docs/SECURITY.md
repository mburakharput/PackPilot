## 1.3.29 · r441-audit-06

Kök dizindeki GUVENLIK.md ve GUNCELLEME.md geçerlidir. İmzalı geçişi yerel onayla yapın. Tarama hatasını başarı saymayın. Gerçek sertifika ve yayın için ayrı onay gerekir.

# PackPilot Güvenlik Politikası

- **Ed25519 & SHA-256**: Tüm yayın manifestleri şema 1, ASCII hex Ed25519 imzası ve akış tabanlı SHA-256 doğrulaması kullanır.
- **Authenticode (İsteğe Bağlı)**: `packpilot_core/services/security_service.py` üzerinden RFC3161 zaman damgalı SignTool komutu oluşturulur; Ed25519 yayın imzası ile Windows Authenticode imzası birbirine karıştırılmaz.
- **Anahtar Yönetimi**: Windows ACL (`icacls`), özel anahtarların log/ZIP/GitHub dışında tutulması ve eski güvenilir anahtarla kriptografik olarak imzalanmış anahtar rotasyonu (`create_key_rotation_attestation` / `verify_key_rotation_attestation`).
- **Kaynak Güvenliği**: Path traversal, ZIP bombası, sembolik bağlantı, junction/reparse point (`path_safety.resolve_existing`), Windows ayrılmış adları, büyük/küçük harf çakışmaları ve gizli bilgi/token taraması (`scan_secrets`).
- **Bağımlılık Güvenliği & SBOM**: CycloneDX 1.5 ve SPDX 2.3 SBOM üretimi. Çevrimdışı ortamda CVE taraması yapılmadığı açıkça bildirilir; asla başarılı CVE taraması gibi gösterilmez.
- **İzole Derleme**: Geçici klasöre kopyalama güvenlik izolasyonu değildir. Gerçek izolasyon için Windows Sandbox (`.wsb`) yapılandırması (`generate_windows_sandbox_config`) desteklenir.
- **Yayın Onayı**: Nihai GitHub yayını hiçbir koşulda açık kullanıcı onayı olmadan yapılmaz; GitHub Actions yalnız manuel `workflow_dispatch` ile çalışır.
