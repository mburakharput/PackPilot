# 1.3.0 — İşe özel araç denetimi ve yapılandırma dosyasıyla yeniden deneme

- `planned_build` çalışmadan önce `PROJECT_TOOL_CHECK` çıktısı oluşturur; eksik araç halinde proje testleri/derlemesi başlatılmaz.
- `PROJECT_INPUT_REQUIRED` içindeki yalnızca alan adları arayüzde görünür; dosya değerleri görünmez.
- Dosya seçilince gerekli açık alanlar yeniden çalıştırmadan önce kontrol edilir. Seçilen dosyanın gizli veya ilgisiz alanları derleme ortamına aktarılmaz.
- Yalnızca mevcut planlayıcının desteklediği tarifleri kapsar; Python/özel tek dosya akışının tüm eksik araçları bu yeni kapıdan geçmez.
- Bu pakette gerçek Windows Setup/kurulum/açılış veya canlı GitHub kabulü yapılmadı. Yayın uygunluğu doğrulanmadı.
