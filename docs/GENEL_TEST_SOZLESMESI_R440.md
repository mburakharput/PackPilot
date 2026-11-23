# Genel test keşfi ve sözleşme geçişi

- `test_recipes.describe()` artık PackPilot dosya adlarını ve `pilotage-smoke` tarifini istisna olarak tanımaz.
- Tüm uygulamalarda aynı öncelik geçerlidir: tek ve doğrulanmış `packpilot-tests.json` → genel güvenli keşif → belirsizlikte durdurma.
- Sözleşme `schema: 1`, açık `commands` ve `inputs` listesini gerektirir. `app` isteğe bağlıdır; varsa görünen uygulama adıdır, yayın/güncelleme `app_id` değildir. Doğrulanabilir kaynak kimlik metaverisinde görünen ad ve gerçek uygulama kimliği bulunduğunda bunlar ayrı ayrı kontrol edilir. Somut seçilmiş uygulama kimliğiyle kaynak kimliği uyuşmazsa işlem durur. `generic-project` yalnızca uygulama kaydı bulunmayan önizleme akışının geçici değeridir; yayın kimliği sayılmaz.
- Projeye özel test komutları sözleşme *verisi* olarak bulunabilir; genel test motoru içinde proje adı kontrolü bulunmaz.
- PackPilot sözleşmesi `tools/run_audit_tests.py -v tests` komutunu seçer; bütün mevcut pytest dosyaları bu kapsamda kalır.
- Test dosyaları, tarif girdileri ve sözleşmenin kendisi SHA-256 ile izlenir. Kaynak/test tarifi değişikliği başarılı test kanıtını geçersiz kılar.
- Kullanıcıya ait Windows betiklerini çalıştırmadan inceleme prensibi ve birden fazla belirsiz başlatıcıda durdurma korunur.
- Bu pakette Windows gerçek uçtan uca test ve tam regresyon sonucu iddia edilmez.

## r438 genel isim alanı düzeltmesi (23 Kasım 2026)

- `app` isteğe bağlı görünen addır; uygulama adı ve `app_id` karşılaştırılmaz.
- Kaynak meta verisinde açık ad/kimlik varsa yanlış ad veya seçilmiş farklı kimlik reddedilir.
- Sözleşme içindeki bilinmeyen alanlar, dinamik komutlar, bağlantılı yollar ve çoklu belirsiz sözleşmeler yine reddedilir.
- Kaynak ve sözleşme SHA-256 kanıtı korunur.
- 84 ilgili Python testi başarılı; gerçek Windows/PySide6 ve tüm regresyon kabulü yapılmadı.
