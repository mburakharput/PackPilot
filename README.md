# PackPilot 1.3.29

PackPilot, Python ve PySide6 tabanlı; Windows uygulamalarını test etme, paketleme ve kontrollü yayın hazırlığı için kullanılan bir masaüstü aracıdır.

## Durum ve devam

Bu arşiv `r441-stage14-source-delivery-2026-12-17` kaynak adayıdır. Son hedefli regresyon **618 geçti, 0 başarısız, 7 atlandı**; tam regresyon ve ürün kabulü değildir. Windows Sandbox CLI/özelliği, gerçek çoklu mimari kurulum/yükseltme ve bağımsız teknoloji kabul kayıtları eksiktir. Üretim cache kapalıdır; Sandbox başarısızlığında ana sisteme fallback yoktur. `release_ready=false` ve `publication_authorized=false`.

- Güncel aşama ve kabul tablosu: [GELISTIRME_DURUMU.md](GELISTIRME_DURUMU.md)
- Sonraki işler için tek liste: [CODEX_KALAN_ISLER.txt](CODEX_KALAN_ISLER.txt)
- Son teslim ve sınırlamalar: [evidence/STAGE14_FINAL_DELIVERY_2026-12-17.md](evidence/STAGE14_FINAL_DELIVERY_2026-12-17.md)
- Test kanıtları: [evidence](evidence/)
- Güvenlik ilkeleri: [GUVENLIK.md](GUVENLIK.md) ve [docs/SECURITY.md](docs/SECURITY.md)

## Çalıştırma

Windows 11 ve Python 3.12 önerilir. Geliştirme ortamında bağımlılıkları kurup `main.py` çalıştırın:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-test.txt
.\.venv\Scripts\python.exe main.py
```

Tam Windows kabulü tamamlanana kadar bu kaynak arşivi ürün kurulum paketi veya yayın onayı sayılmaz.

## License

PackPilot is licensed under the MIT License.
See the [LICENSE](LICENSE) file for details.

Copyright (c) 2026 Mehmet Burak Harput
