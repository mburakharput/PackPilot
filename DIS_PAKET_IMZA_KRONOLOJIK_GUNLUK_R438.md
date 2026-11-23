# Dış paket imzalama — kronolojik işlem günlüğü (r438)

İmza ve Güvenlik → Dış paketi imzala, kayıtlı uygulama seçimi olmadan
çalışır. İşlem günlüğü, işçinin gerçekte başlattığı adımları sırasıyla gösterir:

1. Dış paket dosyasını seç ve denetle
2. Uygulama kimliğini doğrula
3. Kayıtlı Ed25519 anahtarını doğrula
4. Paket dosyasının SHA-256 bütünlüğünü doğrula
5. Yerel Ed25519 imzasını oluştur
6. Oluşturulan imzayı doğrula

Gerçek `[n]` işçi olayları üzerinden önceki satırlar yeşile döner, çalışan
satır sarı gösterilir, henüz başlamayanlar bekler. Bir iş başarısızsa sonraki
adımlar tamamlanmış sayılmaz. Ayrıntılı loglar korunur.

Yerel imza ancak GUI iş bitiminde seçilen özgün dosya, SHA-256, kayıtlı
Ed25519 anahtarı ve `.sig` tekrar doğrulandığında 7. Uzman Modu aşamasının
başarılı olmasını sağlar ve 8. aşamanın **inceleme sayfasına** geçişe izin verir.
Bu, önceki kaynak/test/derleme/kurulum kontrollerini tamamlamaz; Authenticode
imzası veya GitHub yayınına yetki vermez. Yayın güvenliği ayrı kontrollerde
kalır.

Bu ortamda 87 ilgili test geçti; Windows Qt GUI uçtan uca testi ve tam
regresyon burada yapılmadı. Kurulu EXE, bu kaynak ZIP ile kendiliğinden
güncellenmez.
