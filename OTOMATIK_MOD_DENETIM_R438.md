# Otomatik Mod · Denetim Modu (r438)

- Otomatik Mod başlangıç ekranındaki **Denetim Modu · tamamlanan aşamaları sonradan incele** kutusunu **Paket hazırla** işleminden önce seçin.
- İşlemler gerçek hızında devam eder. İşçi ve güvenlik doğrulamaları değiştirilmez.
- Gerçek Uzman/Otomatik ortak alt iş kayıtlarındaki durum değişimleri yalnızca görüntüleme amacıyla zaman sırasına kaydedilir.
- **Aşamaları incele** düğmesiyle 8 aşama veya tüm zaman çizelgesi seçilir. **Önceki olay / Sonraki olay** ile değişimler tek tek görüntülenir.
- Bir aşamada olay üretilmemişse `Kayıt yok` görünür; hiçbir kontrol, test veya yayın tamamlanmış sayılmaz.
- Kaynak veya hedef değişip yeni otomatik çalıştırma başlatılırsa yeni inceleme oturumu açılır; liste eski işe ait olayları taşımaz.
- İnceleme yalnızca mevcut uygulama oturumunda tutulur; uygulama yeniden başlatıldığında korunmaz. Kalıcı sonuçlar için mevcut İşlem Geçmişi ve doğrulama makbuzları kullanılmaya devam edilir.
- En fazla 1500 durum değişimi yakalanır; veri güvenlik veya yayımlama kanıtı değildir.

Kontrol: `pytest -q tests/test_r438_automatic_audit_review.py tests/test_r372_shared_stage_session.py tests/test_r438_auto_mode_eight_stage_dynamic_footer.py`.
