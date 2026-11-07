# 1.1.4 Test ve görünüm uyumu

- Günlük paneli kompakt; aşamalar yalnızca panel içindeki renkli satırlarda gösterilir. Tamamlanan satırda yeşil ✓ işareti vardır.
- % değeri **tamamlanan aşama sayısının oranıdır**, derleyiciye ait gerçek çalışma yüzdesi değildir; işlem çıktısındaki rastgele yüzdelere göre değişmez.
- Ayrıntılı teknik günlük varsayılan olarak gizli, düğmeyle erişilebilir. İş kayıtları silinmez.
- Eski tasarımı varsayan 6 regresyon testi güncel işleyişe uyumlu kontrollerle yenilendi. İlgili testler devre dışı bırakılmadı.
- Testler başarısızsa EXE derlemesi güvenli biçimde başlatılmaz. Gerçek Windows PyInstaller oluşturma ve çalıştırma testi ayrıca gereklidir.
