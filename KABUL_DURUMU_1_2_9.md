# 1.2.9 — Derleme tarifi seçimi ve ortak paketleme arayüzü

## Uygulanan
- Tek paketleme ekranında yerel klasör veya ZIP için kaynak adayları salt okunur taranır.
- Python `main.py`, `app.py`, `__main__.py` giriş adayları görünür; birden fazlası varsa giriş seçilmeden başlatılmaz.
- .NET `.csproj` adayları açılır listede sunulur; seçim `--recipe` ile gerçek paketleme işlemine aktarılır.
- Çalışma kopyasına kopyalanan kaynakta seçilen .NET tarifi yeniden doğrulanır; geçersiz tarif fail-closed durur.
- Alt klasörlerdeki `.csproj` dosyaları ortak planlayıcı tarafından tanınır.
- Otomatik/Manuel aynı ekran ve gerçek backend doğrulamasını kullanır.
- Kaynak klasöründe derleme motoru ve beklenen çıktı türü ön izlemesi bulunur.

## Kanıt ve sınırlar
- Linux ortamında 21 hedefli pytest başarıyla geçti. PySide6 olmadığı için gerçek Qt arayüzü ve tam test kümesi burada çalıştırılamadı.
- Gerçek Windows EXE/Setup, kurulum, GitHub hesabı, Actions ve yayın taslağı testleri YAPILMADI.
- Python .spec doğrudan çalıştırılması bu paketleme yoluna henüz bağlı değildir; destek varmış gibi gösterilmez.
- GitHub projeleri kaynak indirilince yeniden doğrulanır. Güvenli olmayan/çoklu tariflerde durdurma uygulanır.
- Diğer kalan aşamaların son kabulü beklemektedir.
