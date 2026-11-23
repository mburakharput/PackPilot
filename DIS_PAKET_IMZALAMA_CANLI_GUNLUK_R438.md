# Dış Paket İmzalama — Canlı Ön Kontrol Günlüğü (r438)

Dış paketi imzala tıklanır tıklanmaz günlüğün altı adımlı oturumu başlar. Dosya seçimi, uygulama kimliği, anahtar onayı, SHA-256 ön kontrolü ve imzalama onayı aşamalarında aynı günlük korunur. Son onaydan sonra işçi ilk dört aşamayı tekrar doğrular ama ekrana ikinci kez oynatmaz. İmza oluşturma ve imza doğrulama olayları aynı oturumu tamamlar. İptal/hata yeşil tamamlanmış sayılmaz. Eksik yayın ve test kanıtları tamamlanmış sayılmaz. Windows PySide6 UI uçtan uca doğrulaması gereklidir.
