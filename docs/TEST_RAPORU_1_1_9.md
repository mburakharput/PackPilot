# Package Pilotage 1.1.9 — doğrulama özeti

- Kaynak temel sürümü: 1.1.2; bu ZIP geliştirme/düzeltme revizyonu 1.1.9.
- Windows dışında çalıştırılan, PySide6 ve Windows derleme bağımlılığı gerektirmeyen **1052 test geçti; 8 alt test geçti**.
- Hedefli Qt arayüz davranışı için Windows/PySide6 doğrulaması gereklidir.
- Windows Setup/kurulum dosyası üretilmedi; gerçek Windows kurulum/yükseltme testi yapılmadı.
- `candidate_validation.py`: Python, Electron, Next.js ve .NET aday çıktılarını okur, SHA-256 envanteri çıkarır. Bu, yayın/imza onayı veya kurulum testi değildir.
- `generic_exe.py`: Python EXE, Electron kurulum adayı, Node/Next.js web çıktısı ve .NET yayını için ortak aday doğrulamasını çağırır.
- `setup_integration.py`: mevcut sabit Inno Setup AppId'yi öneri betiğinde korur.
- `python -m pytest -q` komutu Windows üzerinde tüm testleri doğrulamak için çalıştırılmalıdır.
