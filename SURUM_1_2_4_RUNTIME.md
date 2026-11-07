# 1.2.4 — Kurulu EXE açılışı için test adayı

- Paketleme Merkezi kendi kaynaklarını derlerken `assets/` ve yerel CLI betiklerini güvenli paketleme alanına ekler.
- Kurulu EXE üzerinden çağrılan iç `.py` komutları ayrı Python yorumlayıcısı yerine `--pilotage-cli` ile çalışır.
- Setup hazırlanmadan önce oluşturulan EXE, Qt `offscreen` ortamında ana arayüz başlangıç testi geçirir.
- Herhangi bir başlangıç testi hatası kurulum paketi üretimini durdurur; SHA-256 tek başına çalışma kanıtı sayılmaz.

**Sınır:** Bu ortamda Windows kurulumu ve gerçek Qt GUI çalıştırılmadı. Çalışma zamanı testi yalnızca yeni paketlemede Windows üzerinde çalışır. Var olan kurulu EXE'nin kesin hatasını belirlemek için hata penceresindeki tam metin gerekir.
