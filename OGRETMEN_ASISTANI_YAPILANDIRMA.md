# Öğretmen Asistanı — Windows paketleme ön kontrolü

Öğretmen Asistanı'nın mevcut **Next.js standalone + PowerShell + Inno Setup** derlemesi, public Supabase proje bilgilerini gerektirir. Paketleme Merkezi bu değerleri **kendiliğinden oluşturmaz** ve kullanıcıdan gizli service_role anahtarı istemez.

## Geçerli PowerShell oturumunda

Paketleme Merkezi'ni başlatmadan önce, doğru Supabase projesinden elde ettiğiniz public değerleri girin:

```powershell
$env:NEXT_PUBLIC_SUPABASE_URL = 'https://PROJE_KIMLIGINIZ.supabase.co'
$env:NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY = 'sb_publishable_PROJENIZE_AIT_DEGER'
py -3 main.py
```

Bu komutlar yalnızca ilgili PowerShell oturumundan başlatılan uygulamanın alt süreçlerine ortam değişkenlerini aktarır. URL ve publishable key değerleri kullanıcı tarafından kendi Supabase projesinden alınmalıdır. Örnek değerlerle gerçek derleme yapmayın. İlgili değerleri terminalde veya oturum kaydında göstermemeye dikkat edin. `service_role`, `sb_secret_` veya başka gizli anahtarları kullanmayın.

## Güvenlik ve durum

- Değerler yoksa paketleme, eksik değişken adlarını göstererek güvenli biçimde durur.
- Yanlış biçimdeki değerler kabul edilmez; hata mesajına değerlerin kendisi yazılmaz.
- Bu düzenleme yeni imza veya yayın yetkisi sağlamaz.
- Gerçek Windows paketleme, kurulum ve yükseltme bu Linux tabanlı doğrulama ortamında çalıştırılmadı.
