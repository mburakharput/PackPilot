# PackPilot — Birleştirilmiş geliştirme geçmişi

Bu dosya eski sürüm bazlı R*.md raporlarının tam metinlerini korur. Başlıkların altındaki dosya adları özgün belgenin adıdır; güncel kullanım için README.md ve TEKNIK_RAPOR.md esas alınır.


---

## R308_KALAN_TESTLER_TEKNIK_INCELEME.md

# PackPilot r308 — Kalan Windows regresyonunun ayrıntılı incelemesi

## Dayanak
- Windows r305 XML: 3460 test, 3377 geçti, 79 başarısız, 3 ERROR, 1 atlandı (2026-11-20 23:52 TSİ).
- r307 bunların bir kısmını hedefledi; r307 üzerinde yeni Windows tam regresyonu mevcut değildir.
- Bu dosya r308'i **tam regresyonu geçmiş** veya **yayına hazır** olarak ilan etmez.

## r308'de değiştirilen üretim kodu
- `windows_build.py`: tarihî Windows TEST build adaptörünün pytest çağrısına `--maxfail=1` eklendi. Başarısız test sonrası build zaten yükseltilmeden duruyor; ilk hatada durma da açık hale getirildi. Uzman/Otomatik Mod ve Test Merkezi politikaları korunur.

## Güncel davranışa getirilen testler
- `test_r106_kapcatch_runner_and_visual.py`: stdout'u canlı aktaran test çalıştırıcısı taklit ediliyor; hover/pressed görsel geri bildirimi güncel QSS ile sınanıyor.
- `test_auto_sign_workflow.py`: kaldırılmış `izrota` kataloğunun işleme/imzalamaya ulaşamadığı doğrulanıyor; güvenlik kapısı açılmadı.
- `test_release_session_bridge.py`, `test_release_session_selection.py`: eski `mizansen` uygulama kaydı yerine yalıtılabilir yönetilen `generic-project` işi kullanılıyor.
- `test_local_folder_nonblocking_r31.py`: kaynak worker'ının mevcut kapatma guard'ı test ediliyor (yalnızca metinsel beklenti güncellendi).
- `test_standard_workflow_route.py`: genel kayıtlı uygulamanın emekliye ayrılan özel workflow tarafından reddedilmesi, sürüm uyumsuzluğu ve mevcut güvenli derleme planı doğrulanıyor.
- `test_windows_artifact_check.py`: eski `rundows` workflow'u üzerinden hayali EXE üretimi beklenmiyor; eski rota çağrısının hiçbir işlem çalıştırmadan reddi doğrulanıyor. Taze/stale artifact doğrulayan diğer mevcut testler korunuyor.
- `test_teacher_managed_build_route.py`: kayıtlı Öğretmen Asistanı için eski workflow reddediliyor; PE başlığı olan adayın schema=2 kayıt olmaksızın staged hale gelemeyeceği sınanıyor. Gerçek Windows derleme testi Windows dışındayken atlanıyor.
- `test_windows_build.py`: eski adaptörün varlığının yeni kayıtlı uygulamalara otomatik yayın izni vermediği ve `--maxfail=1` kullanımı sınanıyor.
- `test_automatic_mode_ui.py`: ayrıntılı günlük kapandığında pytest/build ayrıntısının gizlenmesi kontrol ediliyor; eşzamanlı gerçek GitHub hata mesajları yanlışlıkla yok sayılmıyor.
- `test_repository_preview_failure_ui.py`: ağ önizleme süresinin sınırlı olduğu, eski sabit 45 saniyeye zorlanmadan doğrulanıyor.
- `test_audit_20261105.py`: üç Qt testinde Qt yüklü olmayan ortamlarda açık atlama, Windows üzerinde normal yürütme.

## Doğrulanmış hedefli Linux testleri
`141 passed, 4 skipped`, tam çağrı 18 test dosyası. Ek `test_repository_preview_failure_ui.py`: `3 passed`. Başka kısa test grupları da geçmiştir; örtüşen testler toplama eklenmemelidir.

## Kapatılmamış Windows test grupları (r305 temelinden)
1. **Qt ve eşzamanlılık:** `test_expert_source_r60::test_source_first_eight_expert_stages`, `test_navigation_responsive_qt_132` (günlük/simge/ekran geometrisi), `test_packpilot_identity` canlı düğmeler, `test_release_overview_r77`, `test_release_preparation_r65`. Gerçek Windows UI gerektirir; bu ortamda PySide6 kurulamadı.
2. **İmzalı yayın ve bütünleşik çevrim:** `test_recovery_pipeline_integration` (3 setup error) halen eski `workflow.commands` yolunu kullanıyor. Bunları eski yayın yolunu açmadan güncel kaynak/test/build/schema=2/sign/draft/remote doğrulama hattına aktarmak gerekir. Bu r308 turunda tam uçtan uca doğrulanmadı.
3. **Tarihî Qt kaynak-metin testleri:** `r171/r179/r273/r274/r275/r88/r89`, `test_source_reference_layout_r11`, `test_ui_application_selector_compact`, `test_unselected_application_guard` testleri eski bileşen/hizalama metinlerini arıyor. Gerçek Qt widget geometri ve eylem testleriyle yenilenmeli; yanlış pozitif için kodu eski görünüme döndürmeyin.
4. **Güncelleme/yayın sözleşmeleri:** `test_universal_release_r76`, `test_release_preparation_r65`, `test_registered_source_refresh_r152` ve `test_worker_operation_start_phase16` henüz Windows üzerinde doğrulanmadı.
5. **Diğer kayıt/kimlik/çıktı:** `test_runner_artifact_select`, `test_ui_package_checkbox`, `test_release_session_selection`, `test_packpilot_identity` bazı durumları doğrulama bekliyor.

Önemli: Son r305 raporunun **82 sonucu için r308 son durumu sayısal olarak doğrulanamadı**; önceki r307 düzeltmeleri, bazı testlerin yeniden adlandırılması ve Windows'a özgü senaryolar bulunduğundan 82'den hedefli test sayısı çıkarılarak sonuç üretilemez.

## Korunan güvenlik/süreç kuralları
- Derleme için Expert/Automatic pytest `--maxfail=1`; başarısız testte EXE/Setup/imza/yayın yok.
- Bağımsız Test Merkezi, istenirse hatadan sonra da taramaya devam edebilir.
- Normal günlük kompakt aşamalar, ayrıntılı günlük gerçek test/işlem satırları.
- `schema=2` kanıtı doğrulanmamış kayıtlı uygulama paketlerine imza/teslim/yayın izni verilmez.
- Önceden onaylı RunDows/Playlist Studio vb. etiketler, sabit EXE adı, `-Version` betik davranışı, onay kapıları değiştirilmedi.

## Sonraki Windows doğrulaması
`Tam-Testi-Baslat.bat` çalıştırılmalı; hem `.xml` hem `.log` raporu tekrar incelenmeli. **r308 yayın adayı değildir.**

---

## R309_DUZELTME_VE_ACIK_KONTROLLER.md

# PackPilot r309 — Doğrulanabilen kalan regresyon sorunları

## Giriş raporu
r305 Windows regresyon XML: 3460 test, 3377 başarılı, 79 başarısız, 3 ERROR, 1 atlandı. Bu rapor r309 için yeniden çalıştırılmış **değildir**. r308 üzerinde hâlâ açık kalan bir kısım teste müdahale edildi.

## Yapılan değişiklikler
1. `tests/test_recovery_pipeline_integration.py`: kaldırılmış `rundows` özel derleme yolunu çağırdığı için kurulum aşamasında oluşan 3 ERROR yerine güncel generic managed job iş akışında 3 bağımsız canlı güvenlik entegrasyonu doğrulanır. Kaynak testten sonra değiştirilirse derleme kaydı verilmez. Test sonucu olmadan `tests_passed=True` kaydı tek başına test kanıtına dönüşmez. Doğrulanmış EXE değişirse build adımı iptal edilir ve imza/yayın yetkisi kazanılmaz. Bunlar dış ağda gerçek yayın/Windows kurulum testi **değildir**; önceki tam signed release senaryosu halen ayrıca Windows'ta sınanmalıdır.
2. `tests/test_registered_project_sync_20261117.py`: kaynak kimliğinin eşitlenmesinde artık `icon_path` taşıyan güncel çağrı doğrulanır; önceki iki parametreli kod parçası arama beklentisi geçersizdi.

## Testler
Birleştirilmiş seçili başsız pytest grubunda **66 passed**. Ayrıca ilk değişiklikte 3 modern entegrasyon testi ve 38 testlik alt grup geçti. Bu örtüşen sonuçlar toplanmamalıdır. Windows Qt/GUI testi çalıştırılamadı (bu ortamda PySide6 yüklü değil). Tüm 79 FAILED ve 3 ERROR'un düzeldiği iddia edilmez.

## Kalan riskler
- Qt: kaynak inceleme `pending` durumunda kalma, günlük genişleyince düzen, proje kaldırma düğmesi, otomatik modda eşzamanlı GitHub hata satırları.
- Arayüz: güncel yerleşimi eski `addWidget` metniyle denetleyen tarihî testler; Windows gerçek widget testlerine dönüştürülmesi gerekir.
- Yayın: gerçek schema=2 doğrulanmış kayıt, Ed25519 imza ve uzak taslak/yayın geri doğrulaması uçtan uca Windows ortamında tekrar test edilmeli.
- Uygulama ve sürüm kayıtlarının kullanıcı yetkisine bağlı bölümleri; etiket sözleşmeleri değiştirilmedi.

## Korunan ilkeler
Uzman ve Otomatik Mod ilk test başarısızlığında derlemeyi engeller. Bağımsız Test Merkezi isteğe bağlı devam edebilir. Normal günlük kompakt aşamaları, ayrıntılı günlük gerçek test sonuçlarını korur. Eski kayıtlı-uygulama workflow'unun reddi, schema=2 kanıt zorunluluğu, açık yayın onayı ve imza güvenliği gevşetilmedi.

**Durum: ara geliştirme paketi, yayın onaylı değil.**

---

## R310_REGRESYON_DUZELTMELERI_VE_DOGRULAMA.md

# PackPilot r310 — Sıralı regresyon düzeltmeleri

## Referans
Son kullanıcı Windows raporu: `regresyon-20261121-002857-170.xml`; toplam 3460, 3417 PASSED, 42 FAILED, 0 ERROR, 1 SKIPPED. Bu **r309** raporudur; r310 için yeni tam Windows sonucu mevcut değildir.

## Ürün kodu düzeltmesi
- `recovery_panel.py`: Proje listesi yenilemesi sonrasında korunmuş olan seçili proje, `scrollToItem` ile tekrar görünür alana alınır. Seçim silinmiş, filtrelenmiş veya öğe artık yoksa hiçbir öğe zorla seçilmez.

## Test sözleşmelerinin güncellenmesi
- R171, R179, R273–275, R88–89 eski `addWidget`/değişken/satır sırası varsayımları yerine mevcut dört düğmeli, 1/2 sütunlu duyarlı kart yerleşimi, gerçek kaynak yenileme, seçim ve güvenli PR onayı denetlenir.
- Ana ekran/yayın sürüm başlığı, test merkezi menüsü, kategori seçiminin GitHub kaynağı ile ilişkisi ve paket türü kısıtı artık güncel kaynak tasarımıyla karşılaştırılır.
- İş bitişi sinyal slotunda, PR birleştirme sonucunun güvenli kaydı korunarak `_finished` çağrıldığı AST üzerinden doğrulanır.
- Kaldırılan wrapper'larda doğrudan `_require_application` satırı aranmaz; çağrılan merkezi seçim korumasının varlığı doğrulanır.
- Kaynak inceleme Qt testindeki 6 saniyelik yapay bekleme, yavaş Windows kaynak taraması için 20 saniyeye yükseltildi. Bu, bekleme sorununun gerçekten giderildiğinin kanıtı değildir.
- Yayın anahtarının tekrar oluşturulmasının engellenmesi gerektiği korunur; yalnızca güvenli mesajın metin varyantı kabul edilir.

## Gerçekten çalıştırılan testler
- Birleştirilmiş 23 modül / 95 seçili başsız pytest testi: **95 PASSED**. Bu sayının tamamı, daha önce başarısız olan 95 test değildir.
- Kaynak / gezinme / yayın sözleşmelerinden ayrı ikinci grup: **23 PASSED** (ilk grupta test isimleriyle örtüşebilir; toplama yapılmamalıdır).
- Tam Windows regresyonu ve PySide6 Qt arayüzü: **çalıştırılamadı**. Ortamda PySide6 kurulu değil ve pip ağ erişimi yok.

## Açık kalan doğrulamalar
- Qt: işlem raporu açılıp kapanması, asenkron kaynak inceleme `pending` yaşam döngüsü, günlük kontrol geometrisi, kayıt kaldırma/etkinlik, kaynak seçiminde eşzamanlı yenileme.
- Yayın Merkezi: geri/anasayfa senkronizasyonu, ayrı gerçek güncelleyici durumunun doğru bildirilmesi, desteklenmeyen updater/sürüm kanıtı, gerçek Windows ekran davranışları.
- `test_packpilot_identity` ile ilgili gerçek Qt seçimi, yerel kaynak ve kayıt durumları.
- `REGRESYON_R309_ACIK_TESTLER.tsv` listesi **42 testin tamamını** içerir. `Test-Kalan-r310.ps1` Windows üzerinde yalnızca bu testleri yeniden çalıştırır. Sonuçlar temizlenmeden r310 onaylı sayılmamalı.

## Güvenlik garantileri
Uzman/Otomatik derleme testlerinde ilk hatada durma; Test Merkezi isteğe bağlı devam; gerçek test sayısı/ayrıntılı günlük; `schema=2` doğrulanmış kayıt, Ed25519, imzalı yayın ve açık kullanıcı onayı gereklilikleri korunur. Kaydı olmayan uygulamalar için eski özel workflow yeniden açılmadı.

**Durum: kısmi doğrulanmış geliştirme adayı, yayına hazır değil.**

---

## R311_KALAN_TESTLER_DURUM.md

# r311 — Windows r310 kalan 42 test raporu

Kaynak: `kalan-r310-20261121-005345-184.xml` (2026-11-21 00:53:45 +03:00).
Gerçek Windows sonucu: 42 test, 26 PASS, 16 FAIL, 0 ERROR, 0 SKIP.

## r311 değişiklikleri
- recovery_panel.py: kaynak gerçekleri ve kimlik değişmediyse `source_checked_at` tek başına güncelleme tetiklemez; "Kaynak bilgileri zaten güncel" korunur.
- main.py: ilk açılışın gecikmeli Ana Sayfa tazelemesi ancak Ana Sayfa hâlâ görünüyorsa çalışır; hızlı Yayın Merkezi gezintisini ezmez.
- tests/test_r267_real_repository_patterns.py: Windows ters-eğik-çizgi yolu, SVG dosyasının yanlış reddedilmesine yol açmaz.
- tests/test_automatic_mode_ui.py: teknik PyInstaller satırları varsayılan "önemli olaylar" filtresi yerine açıkça "Tümü" filtresiyle sınanır.
- tests/test_packpilot_identity.py: güncel başlıkta Yenile düğmesi ve settings.json konumu doğru beklenir.
- tests/test_release_overview_r77.py: güncelleme denetimi yapılamadığında uygulama yanlışlıkla "güncel" olarak kabul edilmez.

## Açık / Windows doğrulaması gerekenler
- Kaynak taramasında `_expert_source_pending` uzun süre True kalması.
- Kayıt kaldırma düğmesinin test senaryosunda pasif kalması; çalışan iş sırasında düğmeyi zorla etkinleştirmeyin.
- Günlüğün açık/kapalı düzeninde testin beklediği geometrinin gerçek görünür widget konumuyla uyuşması.
- PackPilot kendi kaynak seçimi ve PR gönderimindeki eylem kapıları.
- `release_preparation_r65` testlerindeki eski, kayıtsız Öğretmen Asistanı güncelleyici beklentileri: önce güncel yönetilen iş ve imza kanıtı güvenliği doğrulanmalı.
- `release_overview_r77` Qt gezinmesi ve güncelleme durumunun Windows üzerinde yeniden çalıştırılması.

**Onay durumu:** r311 yalnızca kısmi hedefli düzeltmedir. Tam Windows regresyon çalıştırılmadı; yayımlama yetkisi verilmez.

---

## R312_Windows_Kalan_10_Teknik_Rapor.md

# PackPilot r312 — Windows kalan 10 regresyon incelemesi

Kaynak: `kalan-r311-20261121-010427-235.xml`; **16 test, 6 geçti, 10 başarısız, 0 ERROR**. Bu r311 Windows çıktısıdır; r312 sonuçları değildir.

## Kaynakta değiştirilenler

- `release_from_result.py`: Bir yayın yerleşimi bulunması, güncelleyici uyumluluğunun kanıtı sayılamaz. Her kayıtlı hedef için `required_assets()` doğrulanır; uyumsuz/kanıtsız güncelleyiciye yayın rotası verilmez. Paket adı hatası da `universal_available` alanını kapatır.
- `worker_event_handlers.py`: Gerçek test/derleme worker çıktısı gelince eski kaynak incelemesi günlüğü işlem kanıtının üzerine yazılmaz. Ham `operation_log_lines` tutulur.
- `tests/test_navigation_responsive_qt_132.py`: Onaylı iki sütunlu Uygulamalarım kartı için konum testi güncellendi. Gruplu listedeki proje gerçek QListWidget satırından seçilir.
- `tests/test_packpilot_identity.py`: Otomatik moda checkable düğme ile ters-tetikleme yerine onaylı gezinme ile girilir; yayın işlemi için kayıtlı uygulama açıkça yeniden seçilir.
- `tests/test_release_overview_r77.py`: Uygulama seçme testi dış kullanıcı kayıtlarına dayanmak yerine test süresince yalıtılmış RunDows ve MediAsist kayıtları oluşturur.
- `tests/test_r312_release_contract.py`: Desteklenmeyen güncelleyicinin yayın rotası açmaması ve desteklenen sözleşmenin korunması için yeni iki davranış testi.

## Açık doğrulama

PySide6 Windows Qt koşucusu bu Linux ortamında kurulu değil. Bu nedenle kalan canlı Qt testlerinin r312 ile yeşil olduğuna dair kanıt yok. Yerel olarak 25 seçili başsız test geçti. Özellikle kaynak inceleme `_expert_source_pending` 20 saniyede tamamlanmama sorununun kök nedeni hâlâ Windows'ta ölçülmeli. Bu durum yayına hazır değildir.

Kalan 10 testi r312 klasöründe `Test-Kalan-r312-Baslat.bat` ile başlatıp yeni XML ve LOG sonuçlarını kullanın. Bu koşucu bilerek `--maxfail=1` eklemez; tek başına Test Merkezi regresyonu olduğu için tüm 10 hatayı raporlar. Üretimin Otomatik/Uzman test-derleme kapıları değişmedi.

## Son Windows raporundaki 10 açık test

1. `tests/test_automatic_mode_ui.py::test_worker_runs_off_ui_thread_and_event_loop_keeps_ticking`
2. `tests/test_expert_source_r60.py::test_source_first_eight_expert_stages`
3. `tests/test_navigation_responsive_qt_132.py::test_embedded_tools_preserve_control_geometry_when_journal_takes_space`
4. `tests/test_navigation_responsive_qt_132.py::test_remove_project_button_only_removes_registry_entry`
5. `tests/test_packpilot_identity.py::test_self_packaging_preserves_both_source_choices`
6. `tests/test_packpilot_identity.py::test_self_local_source_exposes_review_and_draft_actions`
7. `tests/test_release_overview_r77.py::test_release_pages_can_choose_app_and_updater_shows_result`
8. `tests/test_release_preparation_r65.py::test_recent_setup_surfaces_unsupported_updater_before_asking_for_a_job`
9. `tests/test_release_preparation_r65.py::test_unsupported_profile_dialog_has_no_upload_button`
10. `tests/test_release_preparation_r65.py::test_expert_release_button_automatically_uses_previous_output`

---

## R313_SON_UC_TEST_DURUM.md

# r313 — Windows regresyonunda kalan üç test

## Kaynak kanıtı
`kalan-r312-20261121-011356-467.xml`: 10 test, 7 PASS, 3 FAIL, 0 ERROR, 0 SKIP (Windows/PySide6 6.12).

## Müdahaleler
1. `test_expert_source_r60::test_source_first_eight_expert_stages`: Sahte GitHub API test penceresi kurulmadan önce yükleniyor. Böylece MainWindow açılışındaki gerçek ağ önizlemesi testin yalıtılmış işçi kuyruğunu tutmuyor. Üretimdeki en-yeni-istek önceliği ve güvenlik kuralları değişmedi. Canlı Qt testinin Windows'ta yeniden çalıştırılması zorunlu.
2. `test_packpilot_identity::test_self_packaging_preserves_both_source_choices`: Salt uygulama seçiminin doğrulanmış paketleme yetkisi oluşturmadığı kabul edilir. GitHub ve bilgisayar kaynak seçenekleri ayrı ayrı doğrulanır; seçimi kaydetmenin tek başına derleme başlatmadığı sınanır. Kaynak kimliği oluşturulmadan düğmeyi yapay olarak etkinleştiren hiçbir değişiklik yapılmadı.
3. `test_packpilot_identity::test_self_local_source_exposes_review_and_draft_actions`: Kaynak gönderim sayfasının güncel `_local_to_github_pr` ön inceleme kapısına devrettiği doğrulanır; doğrudan iş çalıştırıcısını çağırması beklenmez. Taslak gönderim için önizleme ve açık onay hâlâ zorunlu.

## Gerçek doğrulama
Yerel PySide6 olmadığı için Qt testleri bu ortamda çalıştırılamadı. 14 bağımsız kaynak işçisi / test ilerleme denetimi geçti. Bu 3 Qt testinin geçtiği iddia edilmez; `Test-Kalan-r313-Baslat.bat` ile Windows'ta çalıştırılmalıdır. r313 yayın adayı değildir.

---

## R314_SON_IKI_TEST_INCELEME.md

# PackPilot r314 — son iki Windows testi

r313 Windows regresyonu: 3 test, 1 PASSED, 2 FAILED, 0 ERROR.

- `test_source_first_eight_expert_stages`: UI profil/sekiz aşama testi, gerçek ağ/arka plan kuyruğundan ayrıldı. Aynı `inspect_source_safely` sonucu üretim `completed` sinyaliyle Qt olay döngüsüne veriliyor. **Gerçek çalışan işçinin beklemede kalma sorununun üretimde giderildiği anlamına gelmez**; ayrı gerçek-işçi testi ve kullanım kabul testi gerekir.
- `test_self_local_source_exposes_review_and_draft_actions`: uygulama kategorisi ve kayıtlı kimlik açıkça doğrulanıyor; PR ön incelemesinin `thread`, uygulama ve klasör koşulları kontrol ediliyor. PR yayınlama güvenliği değiştirilmedi.

Windows r314 henüz doğrulanmadı. İlk iki testte kalan hata raporu, kök nedeni ayırt etmek için net önkoşulları gösterecek. Yayın yetkileri ve korumalar değiştirilmedi.

---

## R315_SON_IKI_TEST.md

# PackPilot r315 — Son iki Windows regresyon testi

Kaynak: kalan-r314-20261121-012755-733.xml, Windows: 3 test, 1 PASS, 2 FAIL.

1. `test_expert_source_r60.py::test_source_first_eight_expert_stages`: kaynak incelemesi artık tamamlanıyor fakat `_expert_source_error=True`. Sahte GitHub transportu `_api(endpoint, *, timeout=...)` sözleşmesini karşılamıyordu; keyword timeout parametresi eklendi. Ayrıca olası sonraki hatanın kodu ve çağrı listesi assertion'a eklendi. Bu test gerçek ağdan izole bir UI/regresyon testidir.
2. `test_packpilot_identity.py::test_self_local_source_exposes_review_and_draft_actions`: `findText` ile genel seçim listesinde PackPilot aranıyordu; Yayın Merkezi'ndeki bağımsız kayıtlı uygulama seçici `source_app_choice` artık sabit `packpilot` kimliğiyle kullanılıyor. Seçim değişiminde klasör alanı sıfırlanabildiği için kaynak klasörü sonrasında ayarlanıyor. PR ön incelemesinin onaysız yükleme yapması hâlâ yasak.

Testler, Windows Qt ortamında yeniden çalıştırılmadan başarılı sayılmaz. Güvenlik ve yayın yetkilerinde hiçbir gevşetme yapılmadı.

Çalıştırma: `Test-Kalan-r315-Baslat.bat`. LOG ve XML çıktısı `test-sonuclari` klasörüne yazılır.

---

## R316_DINAMIK_YAYIN_DEPOSU.md

# r316 · Merkezi ve dinamik GitHub yayın deposu

- Geliştirici Profili'nde GitHub'dan erişilebilir depolar (özel depolar uyarıyla) listelenir; herkese açık etkin depo kaydedilir.
- Seçim yerel `~/.package-pilotage/release-center.json` dosyasına `default_repository_id` (pozitif sayısal GitHub kimliği) ve son görülen `default_public_repository` adıyla atomik olarak yazılır.
- Yeni yayın planlarında ID yeniden GitHub üzerinden çözülerek güncel `owner/repo` bulunur; isim değişikliği için kod düzenlemesi gerekmez. API erişilemiyorsa işlem fail-closed durur.
- Merkezi ID, önceki uygulama bazlı metin eşleştirmelerinden önceliklidir. Yayın Merkezi'nin eski ayar formu ID kaydını sessizce silemez.
- Yeni **PackPilot bağımsız güncelleyici** derleme aracı `tools/build_self_updater.py` artık kaynak koduna sabit depo yazmaz; kayıtlı ID'yi doğrular ve oluşturacağı `update-policy.json` içine `repository_id` ekler.
- Yeni politika ile dağıtılan güncelleyici `secure_update.effective_repository()` üzerinden GitHub'ın herkese açık sabit kimlik API'sinden güncel depo adını bulur; yanlış ID, private/arşiv, redirect, başarısız yanıt reddedilir. Manifest Ed25519/SHA-256 ve açık kurulum onayı korunur.
- **Eski kurulu güncelleyicilerin imzalı/kurulumla gelen sabit politikası yerel Geliştirici Profili ayarından değiştirilmez.** Bu güven sınırını korumak için mevcut kaynak `update-policy.json` otomatik üzerine yazılmaz. Eski kurulumlardan farklı depoya geçiş için ayrıca güvenilir imzalı geçiş planı ve eski sürüm uyumluluğu gerekir.
- Bütün uygulamalar Yayın Merkezi'nin ortak hedef seçimini kullanır; başka uygulamaların kendi güncelleyici istemcileri de ID temelli politikayı desteklemiyorsa yalnızca yayın hedefi seçimi otomatik olarak geçerlidir, istemci güncelleme keşfi ayrı uyumluluk doğrulaması gerektirir.
- Sürüm **kaynak geliştirme r316**; Windows Qt, tam regresyon, EXE, Setup, imza ve GitHub yayın testi burada yapılmamıştır. Bu paket hiçbir GitHub işlemine yetki vermez.

---

## R317_ORTAK_APP_ID_KIMLIK_VE_YAYIN.md

# r317 — Ortak app_id kimligi ve yayin/imza eslestirmesi

## Kapsam
- Uygulamaya ait `app_id` kaynak manifesti / dogrulanmis kaynak profilinden alinir; kullaniciya gorunen isimden, GitHub repo adindan veya yayin deposunun sayisal ID'sinden turetilmez.
- Kayit ID'si (`gh-...`) degistirilmez. Ortak `common_application_identity.py` kaynak deposu ve kalici `app_id` arasindaki baglantiyi dogrular; birden fazla eslesmeyi ve celiskileri reddeder.
- Ilk kayitta GitHub onizlemesinin `app_id` degeri saklanir. Dogrulanmis kaynak yenilemesinde mevcut kayitta eksik olan `app_id` sabitlenir. Sonraki sessiz degisiklik ve iki uygulamanin ayni `app_id`'yi kullanmasi reddedilir.
- Eski PackPilot masaustu `gh-mburakharput-packpilot` kimligi, **yalnizca kendi dogrulanmis eski kimlik ciftinde** updater sozlesmesi `packpilot` ile eslestirilir. Genel olarak GitHub adi => app_id tahmini yapilmaz.
- `release_from_result`, `common_release_layout`, `common_updater_compatibility`, `update_manifest`, `universal_release` ve imza hazirligi ayni sozlesme cozumlemesini kullanir.
- Paket makbuzu ve dogrulama kanitlari eslesmeden imza/yayin acilmaz. Eski kayit kimlikleri ve mevcut Ed25519 guven kokleri korunur.
- Secilen dinamik yayin hedefi imza oncesi kaynak profilindeki repo ile eslesmek zorundadir. Eski kayit deposu ile yeni hedef farkliysa islem durur; sessizce yeni depo yuklenmez.

## Sinirlar
- Her uygulamanin genel `app_id` kimliginin bulunmasi, otomatik olarak o uygulama icin **dogrulanmis updater sozlesmesi** veya ozel imza anahtari bulundugu anlamina gelmez. Bilinmeyen updater'lar icin bagimsiz imzali yayim guveni gerekir.
- r316 dinamik depo secimi korunur; eski kurulu uygulamalarin govdelerine gomulu updater politikalari otomatik degismez. Eski surumlerden yeni depoya gecis ayrica dogrulanmalidir.
- PackPilot icin dahili otomatik imza profili sabit anahtar kayitlarinda bulunmuyorsa mevcut bagimsiz guven dosyalariyla dogrulama gerekir; guvenlik kontrolu kaldirilmadi.
- Kaynaklarda GitHub yayini yapilmadi, imza anahtari uretilmedi veya anahtarlar paylasilmadi.

## Yerel dogrulama
`python -m pytest -q tests/test_r317_shared_application_identity.py tests/test_r316_dynamic_release_identity.py tests/test_r312_release_contract.py tests/test_r175_dynamic_release_layout.py tests/test_r156_github_application_registry.py tests/test_r177_registry_bound_legacy_gates.py tests/test_automatic_signing.py tests/test_update_manifest_recovery.py tests/test_recovered_features.py tests/test_packaging_contract_133.py tests/test_r267_real_repository_patterns.py tests/test_r178_repository_identity_and_grouping.py`

**106 PASS, 1 SKIP** (Linux, Windows/PySide6 UI regresyonu burada yapilamadi).

## Windows kontrol
`Test-Kimlik-r317-Baslat.bat` dosyasini kaynak klasorunde calistirin. Raporlar `test-sonuclari/kimlik-r317-*.xml` ve `.log` konumlarina kaydedilir. Tam regresyon icin `Tam-Testi-Baslat.bat` ayrica calistirilmalidir.

---

## R318_PACKPILOT_RELEASE_IDENTITY.md

# r318 — PackPilot yayın adlandırması

Yeni PackPilot yayınları için imzalı manifestte `app=PackPilot`, GitHub etiketinde `PackPilot-v{version}`, manifest dosyasında `PackPilot-{version}-manifest.json` kullanılır. Kurulum EXE adı `PackPilot-{version}-64bit.exe` olarak korunur.

`secure_update.load_policy()` hem yeni `PackPilot` hem de eski `Package-Pilotage` imzalı politika kimliğini okuyabilir; her kurulum manifestin `app` alanını ve release etiketini kendi **paketlenmiş politikasına göre** katı biçimde doğrular. Eski kurulu sürümler otomatik olarak yeni etiketleri göremez; eski sürümlere geçiş için doğrulanmış çift-yayın/geçiş planı gerekir. Eski bağımsız updater EXE adı ve mevcut açık anahtar değiştirilmedi.

Yeni kodun imza, GitHub taslağı veya tam Windows regresyonu henüz çalıştırılmadı. GitHub'da daha önce yayımlanmış PackPilot Release etiketleri yeni adlandırmaya göre yeniden yazılmadı.

---

## R319_TEK_KIMLIK_MANIFEST_VE_DEPO_GECISI.md

# r319 — App ID, PackPilot manifest kimliği ve depo geçişi

## Uygulanan ve doğrulanan
- Kayıt ID (`gh-...`) kalıcı kaynak App ID ve güvenilir güncelleyici sözleşmesi birbirine karıştırılmaz; kaynak eşleşmesi `common_application_identity.py` üzerinden yapılır.
- PackPilot **yeni yayın** kimliği: `app=PackPilot`, `PackPilot-v{version}`, `PackPilot-{version}-manifest.json` ve `.sig`. Kurulum adı `PackPilot-{version}-64bit.exe`.
- Geliştirici Profilinin seçtiği yayın deposunun ID'si ortak yayın hedefi olarak çözülür. Aynı depoda ID eşleşirse yeni isim kabul edilir.
- `release_policy_compatibility.py` hem Yayın Hazırlığı hem de `universal_release.py` imza/manifest hazırlığında çağrılır. Eski `owner/repo` adresiyle çalışan güncelleyicide yeni depo seçimi onaysız geçiş sayılamaz.
- `legacy_updater_bridge.py` eski politikaya göre **bellekte** aynı Setup'a ait eski adlandırmalı manifest ve Ed25519 imzası üretebilir. Eski güvenilir açık anahtarla eşleşmeyen özel anahtar reddedilir. Bu bir **yayın değildir** ve ayrıca yayın onayı, GitHub dosya doğrulaması, Windows kanıtı gerekir.

## Hâlâ gerçek Windows/güncelleme kanıtı gereken alanlar
- Eski kurulu sürümler yalnızca eski `Package-Pilotage-v...` etiketini ve eski depoyu arar. Yeni depo/etiket seçimi onları kendiliğinden taşıyamaz. Eski repoda eski adlandırmayla uyumluluk yayını veya doğrulanmış güncelleyici yükseltmesi gereklidir.
- `update-policy.json` kaynak dosyasını yalnızca Geliştirici Profilinde depo seçildi diye değiştirmek doğru değildir: derlenen uygulamanın içine konan politika ayrıca doğrulanmalıdır. `tools/build_self_updater.py` yeni depo ID'sini kaynak politikadan bağımsız derleme alanına koyar; kurulu uygulamaların güven kaydı yerinde korunur.
- Bu kaynak ZIP'te hiçbir gerçek EXE, Authenticode sertifika imzası, GitHub taslağı veya genel yayın yapılmadı. Windows PySide6 tam regresyonu çalıştırılmadı.
- Yayın başlamadan önce geliştirici profilinde seçilen depo ID, derlenen uygulamaya gömülü politika, kayıtlı imza anahtarı, tam test kanıtları ve eski istemci yükseltme yolu ayrı ayrı doğrulanmalıdır.

---

## R320_ORTAK_DERLEME_CIKTI_HEDEFI.md

# r320 - Ortak Derleme Çıktı Klasörü

## Tasarım
Ayarlar > Geliştirici Profili içindeki **Derleme çıktı klasörü · Tüm uygulamalar** alanı tüm yeni yerel paket/EXE üretimlerinde kullanılan tek çıkış tercihidir. Kullanıcı mevcut dizini seçebilir veya yeni bir dizin oluşturup açıkça kaydedebilir. Alan `~/.package-pilotage/build-output.json` içinde atomik, sürümlü ve gizli bilgi içermeyen biçimde saklanır. Bu ayar yoksa önceki masaüstü varsayılanı korunur.

## Uygulanan bağlar
- `output_paths.default_output()` ve `output_location()`: hem GUI hem CLI/işlem kuyruğu, kaydedilen ortak dizini kullanır. Eski uygulamaya özel `output_dirs` ayarı seçili ortak hedefi değiştiremez.
- `main.py`: Geliştirici Profili seç/oluştur/kaydet işlemleri; aktif derleme sırasında ayar değiştirme kapısı; mevcut çıktı bilgisinin güncellenmesi.
- `main_page_builders.py`: kompakt, bağımsız ve kalıcı ayar alanı.
- `expert_stage_layout.py`, `package_customization_panel.py`, `main_workflow_actions.py`: ortak hedef kullanılır, eski paketleme alanlarının seçimi öncelik alamaz.
- `generic_package_page.py`, `home_dashboard.py`: eski sabit masaüstü konumu yerine ortak tercih okunur.
- `queue_local_runner.py`: paket işi için hedef **başlangıçta bir kez** belirlenerek CLI ve kanıt doğrulamasında aynı yol kullanılır.

## Güvenlik
- Klasör var olmalı; disk kökü, ev dizini, simgesel bağlantı/junction ve yazılamayan hedefler reddedilir.
- Çıktı hedefi kaynak projenin altında olamaz; paketleme aşamasındaki mevcut kaynak-dışı hedef kontrolü korunur.
- Kullanıcı tercihinin değiştirilmesi başlatılmış bir işin `--output` argümanını değiştirmez.
- İmza anahtarları, geçici çalışma alanları, kaynak kod ve GitHub yayını bu alana taşınmaz.
- Kaydedilen hedef silinirse veya geçersiz olursa otomatik olarak masaüstüne yönelmek yerine işlem durur.

## Doğrulama
`python -m pytest -q tests/test_global_build_output_r320.py tests/test_output_paths_ui.py tests/test_package_output_folder.py tests/test_r178_private_default_and_queue.py tests/test_r57_home_and_output_row.py tests/test_r148_reviewed_setup_output_root.py tests/test_r166_generic_output_stage.py tests/test_embedded_settings_645.py tests/test_settings_publisher_ui_642.py tests/test_generic_package_page_phase9.py tests/test_expert_package_folder_compact_r56.py`

**Yerel sonuç: 53 passed.** Windows Qt çalışma zamanı burada yok; masaüstündeki seçim/kaydetme davranışı ve gerçek EXE dosyası üretimi Windows ortamında ayrıca sınanmalı. `Test-Cikti-r320-Baslat.bat` ve `Test-Cikti-r320.ps1` eklendi.

---

## R321_GELISTIRICI_PROFILI_DUZENI.md

# r321 — Geliştirici Profili kompakt düzen

- Geliştirici Profili dört kısa bölüme ayrıldı: Windows Yayıncısı, GitHub Yayın Deposu, Derleme Çıktıları, Ed25519 İmza Anahtarları.
- Uzun, tekrarlı açıklamalar kaldırıldı; kısa yardımcı ifadeler ve gerekirse alan ipuçları kullanılıyor.
- Yayıncı ve yayın deposu işlem düğmeleri dengeli çift sütunda; derleme klasörü işlem düğmeleri dengeli üç sütunda.
- Alt kaydet çubuğu ve tüm mevcut kayıt/taşıma işleyicileri korundu.
- Yatay scrollbar kapatıldı, dikey kaydırma korundu. Butonlar küçük ekranlara uygun minimum genişliklerle ayarlandı.
- 12 hedefli pytest testi başarılı. Tam test toplama işlemi bu Linux ortamında PySide6 bulunmadığından çalıştırılamadı; Windows Qt görsel testleri yapılmalıdır.
- Bu çalışma GitHub yayını ya da EXE üretimi yapmaz.

---

## R323_OTOMATIK_YAYIN_GUNLUGU_VE_YENI_KLASOR.md

# PackPilot r323 — Otomatik yayın günlüğü ve yeni çıktı klasörü

## Otomatik Mod
- Derleme aşamalarının tamamlanmış adımları sonraki yayın işine taşınır (`automatic_release_journal.py`).
- Yayın hazırlığı/onay bekleme durumu ayrı aşama olarak görünür; kullanıcı onayı tamamlanmış aşama olarak işaretlenmez.
- Taslak ve nihai yayın aşamaları birbirinden ayrı ilerler. Son aşamanın başarı durumu, uygun uygulama/sürüm/depo/etiket için doğrulanmış `UNIVERSAL_RELEASE_VERIFIED` kanıtına bağlıdır.
- Hata/iptal veya kanıt uyuşmazlığı sonraki adımları otomatik tamamlanmış göstermez.

## Ayarlar → Geliştirici Profili → Derleme Çıktıları
- `Yeni oluştur` akışı artık önce ad sorar, sonra üst klasör seçtirir, klasörü gerçekten oluşturur.
- Başarılı oluşturma sonunda seçilen yeni yol gösterilir ve kullanıcıya `Hedefi kaydet` ile etkinleştirme bilgisi sunulur.
- Var olan klasörün üstüne yazılmaz, geçersiz Windows klasör adları ve junction/symlink üst klasörler reddedilir.
- Geçersiz çıktı hedefi ortaya çıkarsa yalnızca yeni oluşturulan boş klasör geri alınır.

## Doğrulama
- Hedefli 31 pytest testi başarılı (r322, r323, r320 çıktı yolu/UI testleri).
- `main.py`, `output_paths.py`, `automatic_release_journal.py` Python sözdizimi kontrolü başarılı.
- PySide6 mevcut ortamda kurulu olmadığından gerçek Windows/Qt GUI testi çalıştırılamadı.

---

## R324_YAYIN_GUNLUGU_TEST_DUZELTMESI.md

# r324 — Otomatik yayın günlüğü testi düzeltmesi

Windows proje testlerinde görülen iki hata (`test_release_launcher_supplies_the_journal_plan`) giderildi. `release_preparation_dialog.launch` artık otomatik yayın bağlamı olmayan normal çağrılarda `_release_preparation_context` alanına doğrudan erişmez; `getattr(..., None)` ile güvenli varsayılan kullanır.

Değişiklik yalnızca eksik alan erişimini düzeltir; imza, manifest, GitHub yayın onayı ve güvenlik kapıları değiştirilmedi.

Doğrulama: Python sözdizimi, Qt bağımlılığı olmadan ayrıştırılmış `launch` işlevine yönelik iki izole senaryo ve ZIP CRC kontrolü başarılı. Tam Windows/PySide6 testleri bu ortamda çalıştırılamadı; Windows'ta `python -m pytest -q tests/test_universal_release_r76.py` ile tekrar kontrol edilmelidir.

---

## R325_OTOMATIK_BOLUM_GUNLUGU_YAYIN_KURTARMA_ANAHTAR.md

# r325 — Otomatik Mod: kısa bölüm günlüğü, yayın kurtarma ve Ed25519 klasörü

- İşlem Günlüğü artık yalnızca yürütülmekte olan alt işin bölüm adımlarını gösterir; tamamlanmış derleme adımları sonraki yayın aşamasına yeniden eklenmez. Yayın onayı bekleme durumu tek satır olarak gösterilir.
- Ayrıntılı Günlük otomatik kaynak incelemesi ve derleme → taslak → yayın bölümlerindeki ham kayıtları kesintisiz birleştirir. Kopyalama bu geçmişi kapsar. Kanıt doğrulama/sürüm politikası için eski satırlar yeniden kullanılmaz.
- Güncelleme seçildikten sonra yayın komutu başlamadan önce eski kararlı GitHub yayınının mevcutluğu, imzası ve kayıtlı yayın güveni kontrol edilir. Uygun önceki yayın yoksa uyarı ve ayrıntılı gerekçe kaydedilir; mevcut doğrulanmış taslak korunur ve seçim penceresine dönülür. GitHub yetkilendirme/ağ hataları eski yayın yokmuş gibi değerlendirilmez.
- Kayıtlı imza anahtarı eksikse Ayarlar'daki ortak Ed25519 klasörü tekil, güven parmak iziyle doğrulanmış özel anahtar için taranır; doğrulanan anahtar mevcut kayda alınarak kullanılır. Yok/çoklu/yanlış anahtar elle seçim ister. Anahtar oluşturma/güven/publish onayları korunur.
- Kaynak veya proje türüne ilişkin güvenlik/bütünlük kontrolleri silinmedi; yalnızca İşlem Günlüğü'nün bölüm görünümü değişti.
- 26 odaklı başsız test başarılı; Windows Qt testi ve gerçek GitHub yayın denemesi bu ortamda yapılamadı.

---

## R326_YAYIN_MERKEZI_TASLAK_LISTE_PERFORMANS.md

# r326 — Yayın Merkezi: taslak devam, liste doğruluğu ve navigasyon akıcılığı

- Taslaklar sayfasına seçili kayıt için doğrulama ve yayına devam etme işlemleri eklendi. Her iki işlem de yerel yönetilen işin uygulama, sürüm, depo, etiket ve kanıtlarıyla eşleşmesini gerektirir; yalnız GitHub listesi üzerinden yayımlama yapılmaz. Yayın öncesi onay korunur.
- Yayımlanmış sürümler sayfasındaki sayaç, GitHub toplamı yerine filtrelenmiş kayıt sayısına bağlandı; yalnız taslak varsa yayımlanmış sürüm sayısı sıfır gösterilir.
- Sürüm ayrıntıları ve seçili taslak kontrolleri eklendi.
- Sol Yayın Merkezi düğmesine sayfa zaten açıkken yeniden tıklanması, uygulama seçimlerini ve ikonları baştan oluşturmuyor. Alt sayfadaysa yalnızca ana Yayın Merkezi ekranına dönüyor.
- Başka ekrandan ilk girişte sayfa önce gösterilip yenileme Qt olay döngüsüne ertelenir; yinelenen ikon ve kaynak özeti yenilemeleri kaldırıldı.

## Doğrulama

24 seçili headless test başarılı (r326 listeleme, navigasyon regresyonu, r325 akış ve temel navigasyon testleri). Python sözdizimi kontrolü başarılı. Bu ortamda PySide6 bulunmadığından Windows UI ve gerçek GitHub uçtan uca yayını ayrıca doğrulanmalıdır.

## Kısıt

Taslağı yeniden kullanmak için aynı uygulama/sürüm ve özgün yerel Jobs kanıtları gerekir. Bunlar yoksa otomatik yayınlama yapılmaz.

---

## R327_OTOMATIK_AKIS_TASLAK_ONBELLEK.md

# r327 — Otomatik akış, taslaktan devam, Yayın Merkezi önbelleği

## Kaynak ve proje kontrolü
- Önceden doğrulanmış kaynak profilinin salt-okunur teknoloji keşfi yeniden kullanılabilir. Yerel kaynaklar için kaynak ağacının (güvenli ve sınırlı) SHA-256 parmak izi eşleşmesi zorunludur. GitHub kaynağında doğrulanmış kaynak/commit bağlamı korunur.
- Testler, derleme kopyası, SHA-256, reçeteler, yönetilen iş kanıtları ve imza/yayın güvenlik kontrolleri **atlanmaz**. Kaynak parmak izi alınamaz veya değişirse yeniden ön kontrol yürütülür.

## İşlem Günlüğü
- Kısa günlüğün üst başlığı etkin bölüm adını gösterir: Kaynakları Hazırlama / Proje Kontrolü / Test Merkezi / Derleme ve Paketleme / Dijital İmzalama / GitHub Yayını.
- Mevcut işin numaralı alt aşamaları görünür; önceki bölümün durum satırları yeni bölümde yinelenmez.
- Otomatik Mod'un test → derleme → yayın hazırlığı geçişlerinde teknik günlük geçmişi biriktirilir; kopyalama ve ayrıntılı görünümde tüm geçmiş korunur.

## Mevcut GitHub taslağı
- Otomatik Mod'da kaynak ve sürüm kararlaştırıldıktan sonra testler başlamadan; Uzman Modu'nda sürüm girilmiş test/derleme komutu başlamadan önce `DraftResumeWorker` ile asenkron GitHub sürümleri okunur.
- Uygulama, sürüm, depo ve etiket alanları ile tekil doğrulanabilir yerel `Jobs` yayın işi eşleşiyorsa kullanıcıya **Mevcut taslaktan devam et** sorulur.
- Onayda aynı yönetilen iş mevcut güvenli yayın oturumuna devredilir. Yayın işlemi mevcut anahtar, manifest, Windows kanıtları, güncelleme/yeni yayın seçimi ve açık nihai kullanıcı onayını tekrar uygular; hiçbir GitHub sürümü sessizce yayınlanmaz.
- GitHub erişim/kimlik hatası, belirsiz yerel iş veya doğrulama problemi ayrı gösterilir; kullanıcı isterse normal test/derleme yoluna dönebilir. GitHub taslağı üzerine otomatik yazılmaz.

## Yayın Merkezi
- Yeniden girişte uygulama/depo listesi, simge seçicileri ve kaynak özetleri gereksiz yere yeniden üretilmez.
- Önbellek uygulama, kaynak bağlamı, commit ve ilgili metaveri değiştiğinde yenilenir; açık `refresh()` komutları mevcut şekilde zorla yenileyebilir.

## Test
- 59 hedefli başsız Python testi geçti; Python sözdizimi doğrulandı.
- PySide6/Windows Qt, gerçek GitHub hesabı, gerçek derleme ve yayımlama uçtan uca testleri bu ortamda çalıştırılamadı. Bu nedenle tamamlanmış uçtan-uca yayın iddiası yoktur.

---

## R328_ALT_KLASOR_IMZA_ANAHTARI.md

# r328 — Alt klasörlerde güvenli Ed25519 özel anahtar arama

- Geliştirici Profili'ndeki ana imza klasörünün alt dizinleri taranır.
- `.key`, `.pem` ve `.hex` uzantılı özel anahtar adayları bağımsız güven parmak iziyle doğrulanır.
- Sembolik bağlantı, Windows junction ve reparse bağlantıları izlenmez.
- Birden fazla eşleşme olduğunda otomatik seçim yapılmaz.
- Tarama sınırları: 12 seviye, 10.000 giriş; sınır aşılırsa işlemi güvenli biçimde durdurur.
- Özel anahtar dosyaları başka klasöre taşınmaz, GitHub'a gönderilmez.
- Gerçek Windows GUI ve uçtan uca yayın testleri ayrıca gereklidir.

---

## R329_GITHUB_SURUM_ON_KONTROLU.md

# r329 — GitHub sürüm durumunu işlem başlamadan kontrol etme

- r328'deki güvenli alt klasör Ed25519 özel anahtar taraması korunmuştur.
- Otomatik Mod ve Uzman Modu'nun daha önce eklenen asenkron taslak ön kontrolü, aynı sürümün GitHub'da yayımlanmış olup olmadığını da denetler.
- Yayımlanmış sürüm tespit edilirse test/derleme başlatılmaz; depo, etiket ve sürümle uyarı gösterilir; ayrıntılı günlüğe kayıt düşülür.
- Taslak tespit edilirse kayıtlı yerel kanıt ile eşleşen taslak için devam seçeneği gösterilir. Kanıt yoksa durum uyarıyla açıklanır; normal derlemeye geçiş ancak açık seçimle mümkündür.
- GitHub kontrolünde hata oluşursa sessizce 'sürüm yok' kabul edilmez, uyarı gösterilir ve kullanıcı seçimi beklenir.
- Taslaktan nihai yayın için bağımsız kanıt doğrulaması ve açık yayın onayı korunmuştur.

## Testler

23 hedefli test geçti (`test_r329_remote_release_gate.py`, r327, r325, r326 ilgili testler).
Gerçek Windows/Qt ve GitHub uçtan uca kabul testleri bu ortamda çalıştırılamadı.

---

## R330_SURUMLER_UYGULAMA_SECIMI.md

# r330 — Yayın Merkezi / Sürümler uygulama seçimi

## Sorun
Sürümler, Taslaklar ve Yayımlanmış sürümler ekranındaki uygulama listesi, ortak kayıtlı uygulama kataloğundan değil yalnızca ayrıca yayın deposu veya GitHub kaynağı eşleşmesi bulunan uygulamalardan dolduruluyordu. Merkezi GitHub yayın deposu seçili olmasına rağmen bazı kayıtlı uygulamalar listede görünmüyordu.

## Düzeltme
- Üç sürüm seçicisi artık ana Yayın Merkezi ile aynı `host.project_meta` uygulama kataloğundaki kayıtlı uygulamaları kullanır.
- GitHub kaynak PR seçicisi ayrı tutulur ve yalnızca geçerli GitHub kaynak deposu bulunan projeleri gösterir. Yayın deposu ile kaynak deposu birbirine karıştırılmaz.
- Merkezi GitHub yayın deposu kimliği kayıtlıysa yerel uygulamanın sürüm geçmişini sorgulaması için ayrıca uygulamaya özel yayın deposu eşleştirmesi zorunlu değildir.
- Gerçek yayın okuma işlemi yine seçili uygulama kimliği, uygulamaya ait etiket öneki ve gerçek yayın deposuna göre yapılır. Listeye görünmek kendi başına imza doğrulaması veya yayın izni değildir.

## Doğrulama
- İlgili 25 pytest testi başarılı (3 yeni regresyon, 22 mevcut).
- Python sözdizimi doğrulandı.
- Windows/PySide6 arayüz ve gerçek GitHub uçtan uca testi bu ortamda çalıştırılmadı.

---

## R331_ISLEM_GUNLUGU_ASAMA_SONUC.md

# r331 — İşlem Günlüğü ana aşama ve sonuç bildirimi

- Kompakt İşlem Günlüğü aktif ana aşamayı numaralı alt aşamaların üstünde gösterir.
- İşlem sürerken aşama adı ile `devam ediyor` durumunu gösterir.
- Sonuç gerçek iş akışı dönüş koduna göre aynı aşama adıyla başarılı/başarısız/durduruldu/kısmen tamamlandı olarak gösterilir.
- İşlem tamamlandığında alt durum satırı genel son adı tekrar etmek yerine ilgili ana aşamanın sonucunu bildirir.
- Ayrıntılı günlük, imza/paket/uzak yayın doğrulama kuralları korunmuştur.
- 39 ilgili başsız test başarılı; gerçek Windows Qt ve GitHub uçtan uca testleri çalıştırılamadı.

---

## R332_HIZLI_GUNCELLEME_TEMELI.md

# r332 — Hızlı güncelleme güvenlik temeli (uygulama henüz etkin değil)

## Tamamlanan
- `delta_update.py`: imzalı JSON delta manifestini kurulumla gelen sabit Ed25519 güven anahtarıyla doğrular.
- Uygulama adı, tam başlangıç sürümü, artan hedef sürüm, yayın etiketi, ZIP adı, boyut ve SHA-256 bilgilerini kontrol eder.
- ZIP içindeki dosyaları manifestteki kapalı listeyle eşleştirir; yol geçişi, mutlak yol, Windows ayrılmış adları, symlink ve beklenmeyen dosyaları reddeder.
- Geçici dizine çıkarılan her dosyanın boyutunu ve SHA-256 özetini doğrular; hata olursa geçici çıkarma klasörünü temizler.
- Kurulu uygulama dosyalarının eski sürüm SHA-256 değerlerini değiştirmeden kontrol eder.
- Eski Setup EXE güncelleme mekanizması korunmuştur. Yeni delta yeteneği varsayılan olarak **kapalıdır**.

## Henüz yapılmayan — yayına alınmadan önce şart
1. Gerçek Windows paketleme modu (PyInstaller onefile/onedir, dosyaların kurulum içindeki konumu) belirlenmeli. Tek EXE içinde gömülü Python modülleri dosya bazlı yama için uygun değildir.
2. Kurulum izinleri ve atomik güncelleme sınırları tanımlanmalı. Kullanıcı yönetimindeki Program Files dizini rastgele yerinde değiştirilemez.
3. İmzalı release manifestinin uyumlu bir üst şeması ve delta yayın üreticisi geliştirilmeli; yanlış başlangıç sürümünde otomatik **tam Setup** alternatifine dönülmeli.
4. İşlem dışı güvenilir uygulayıcı, kaynak kilidi, önce yedek sonra atomik değiştirme, geri alma, kilit/çökme sonrası devam ve tekrar açılış sağlık kontrolü yapılmalı.
5. Başarı doğrulandıktan sonra geçici ZIP/staging temizlenmeli, başarısızlıkta geri alma kanıtları korunmalı. Temizlik yalnızca gerçekten başarı teyidi geldiğinde yapılmalı.
6. Windows/PySide6 uçtan uca test ve kurulum testlerinden sonra özellik etkinleştirilmeli.

## Test
54 geçti, 2 atlandı: yeni r332 dosya doğrulama testleri ile mevcut güvenli güncelleme/manifest regresyonları. Gerçek Windows kurulumu test edilmedi.

---

## R333_HIZLI_GUNCELLEME_ISLEM_GERI_ALMA.md

# r333 — Hızlı güncelleme: çevrimdışı işlem, geri alma, sağlık onayı

## Eklenen
- `delta_transaction.py`: imzalı manifest ve doğrulanmış ZIP'den hazırlanmış içeriği tüketen, ayrı dosyalar için çevrimdışı işlemsel güncelleme çekirdeği.
- İzin verilen kökler `resources/`, `translations/`, `themes/`; yalnızca belirtilen veri/görsel/çeviri dosya uzantıları. `.exe`, `.dll`, `.py`, uygulama politikası, EXE içine gömülü modüller ve güncelleyici kodu yerinde yamalanmaz.
- Başlamadan önce kurulu sürüm dosyası ve güncelleme hazırlığı SHA-256 ile doğrulanır, tüm eski dosyalar ayrılmış işlem klasörüne yedeklenir.
- Değişiklik öncesinde kalıcı JSON işlem kaydı oluşturulur; her dosya ayrı geçici dosyaya kopyalanıp doğrulandıktan sonra `os.replace` ile değiştirilir.
- Uygulama aşamasında hata olursa eski dosyaları geri yüklemeye çalışır. Ara aşamada çökme olursa işlem kaydındaki `applying` veya `pending_health` durumu üzerinden, uygulama kapalıyken geri alma çağrılabilir.
- Yeni sürümün *harici* sağlık kontrolü başarı vermeden ve kurulu dosyaların özetleri doğrulanmadan yedekler silinmez. Doğrulanmış başarı sonrasında işlem klasörü temizlenir.
- Eski tam EXE güncelleme yolu değişmedi.

## Bu sürümde bilerek KAPALI tutulanlar
- Otomatik Mod, güncelleme paneli ve GitHub yayınına bu dosya değiştirme işlemi **bağlanmadı**.
- `stopped=True` yalnızca çekirdeğe ait bir ön koşul parametresidir, **işlem kapandığının güvenilir kanıtı değildir**. Gerçek uygulayıcı, ana PackPilot işleminin kapanmasını Windows proses handle üzerinden doğrulamalı ve işlemi tekil kurulum kilidiyle yürütmelidir.
- Windows Program Files izinleri, dosya paylaşım kilitleri, imzalı manifestin GitHub üzerinden seçilmesi, tam kurulum fallback, uygulamanın sürümü açıldıktan sonra güvenilir sağlık sinyali ve çökme sonrası otomatik kurtarma **henüz entegre edilmedi**.
- Çalışan uygulama veya PyInstaller EXE içindeki Python kodları için hızlı güncelleme etkin değildir; bu tür değişikliklerde mevcut imzalı Setup gerekir.
- `os.replace` tek dosya içindir; birden çok dosyada toplu atomiklik sağlanmaz. İşlem günlüğü/yedek ile geri alma sağlanır. Elektrik kesintisi ve gerçek Windows dağıtım testi yapılmadan canlıya alınmamalıdır.

## Test
- Yeni 9 test: başarı/sağlık teyidi/temizlik, açık onay, kısmi işlem hatasında geri alma, yeniden başlatma sonrası geri alma, kapsam dışı kod/EXE reddi, eski dosyanın veya sahnenin değiştirilmesi, erken temizlik engeli, bağlantı (symlink) reddi, dış müdahalede geri almayı durdurma.
- Toplam ilgili regresyon: **67 passed, 2 skipped** (Linux, Python 3.11). Gerçek Windows/PySide6/Setup/GitHub uçtan uca testleri yapılmadı.

---

## R334_WINDOWS_HIZLI_GUNCELLEME_KOPRUSU.md

# r334 — Windows hızlı güncelleme çevrimdışı köprüsü

## Eklenen
- `delta_windows_bridge.py`: r333 dosya işlemi çekirdeğine Windows işlem yaşam döngüsü için **ayrı** bir köprü. Uygulama kapandı varsayımı yerine, hâlâ çalışırken açılmış gerçek Windows `OpenProcess(SYNCHRONIZE)` handle'ını `WaitForSingleObject` ile bekler. Eksik/erişilemeyen PID veya zaman aşımı güvenli biçimde durdurur.
- Tekil işlem klasörü için Windows dosya kilidi; aynı işlemin eşzamanlı tekrar uygulanması engellenir.
- Yeniden başlatma yalnızca kurulu dizinin kökündeki mevcut EXE'ye izin verir; stage/depo içine indirilmiş çalıştırılabilirler veya yama dosyaları çalıştırılmaz.
- Yeniden başlatma başarısızsa çevrimdışı geri alma istenir. Yeniden başlatma başarılıysa `pending_health` durumu korunur.
- `confirm_startup_health`: yalnızca aynı kurulumun kendi açılış yaşam döngüsü UI hazır olduğuna karar verdiğinde ve doğru sürüm görüldüğünde `delta_transaction` üzerinden onay verir, yedek temizlenir.
- `recover_failed_startup`: sağlık onayı gelmeyen işlem için Windows ana işlem durduktan sonra geri alma bağlantısı.
- `tests/test_r334_delta_windows_bridge.py`: PID handle, kapanma zaman aşımı, onaysız işlem, yürütülebilir yolu, farklı kurulum sağlık sinyali, güvenli açılış ve geri alma koşullarını sınar.

## Güvenlik / teslim sınırı
**Canlı güncelleme henüz aktif değil.** Köprü henüz Otomatik Mod, uygulama ayarları, yayınlama, GitHub indirme veya kurulum yardımcısına bağlanmadı. Mevcut `updater_launcher.py` ile imzalı tam kurulum yolu değişmedi. Hiçbir otomatik EXE veya gömülü `.py` yaması etkin değil. `approved=True` tek başına yeterli bir kullanıcı onayı kanıtı değildir; bu API ancak yetkili ve imzası doğrulanmış kurulum yardımcı işlemi tarafından çağrılmalı. İmzalı delta indirme/manifest seçimi, güvenilir yardımcıda kurulum işleminin başlatılması, Windows Program Files yetkisi, açılış sağlığına bağlama ve kesintide kurtarma koordinasyonu daha sonra yapılmalıdır.

## Test
- Python/Linux regresyon: **78 passed, 2 skipped** (`tests/test_secure_update_1319.py`, `tests/test_update_manifest_recovery.py`, `tests/test_updater_launcher_1322.py`, `tests/test_r332_delta_update_foundation.py`, `tests/test_r333_delta_transaction.py`, `tests/test_r334_delta_windows_bridge.py`).
- Gerçek Windows/PySide6/Inno Setup/GitHub güncelleme testi yapılmadı.

---

## R335_IMZALI_DELTA_KESFI_GUNCELLEME_PANELI.md

# r335 — İmzalı hızlı güncelleme keşfi ve uygulama içi sürüm denetimi

## Gerçekleştirilen
- Mevcut `secure_update.check` imzası doğrulanmış ve yayımlanmış tam sürümün GitHub varlık listesini ayrıca döndürür.
- `delta_release.py` yalnızca **aynı tam sürümün yayımlanmış GitHub etiketinde** listelenen `PackPilot-<sürüm>-delta.json`, `.sig` (64 bayt ham Ed25519 imzası) ve manifestte adı belirtilen ZIP'i kabul eder. Kaybolmuş/çift kayıtlı delta dosyası geçersiz sayılır.
- Delta manifesti kurulumla gelen sabit Ed25519 açık anahtarla doğrulanır; uygulama, başlangıç sürümü, hedef sürümü, etiket, ZIP boyutu ve SHA-256, değişen her dosyanın boyutu ve özetleri kontrol edilir. İsteğe bağlı kurulu dosya SHA-256 ön denetimi vardır.
- Güncelleme panelinin arka plan denetimi, tam sürüm bulduktan sonra delta adayını da kontrol eder. Hiç delta yoksa tam Setup gösterir; aday geçersizse nedenini açıklayıp tam Setup seçeneğini korur; doğrulanmış adayda *hızlı kurulum henüz kapalı* uyarısı gösterilir. Kullanıcıyı hatalı biçimde bir delta kurulumuna yönlendirmez.
- `stage_delta_candidate` imzalı ZIP'i yalnız geçici hazırlama alanına çıkarır; kurulu uygulamayı değiştirmez. GUI'den çağrılmıyor.
- `tests/test_r335_delta_release_discovery.py` ve `tests/test_r335_panel_wiring_contract.py` eklendi.

## Yayın öncesi eksik ve sınırlamalar
- Kurulu sürümün Windows/PyInstaller yerleşimi, admin yetkisi ve güvenilir işlem dışı uygulayıcısı uçtan uca doğrulanmadan delta kurulumunu etkinleştirmiyoruz.
- Mevcut yayımlar yalnız tam Setup manifesti içeriyorsa delta indirme söz konusu olmaz. Yayımlama hattında aynı yayın etiketi için **ayrıca imzalı delta üreticisi** henüz bağlanmadı.
- `delta_windows_bridge.py` yalnızca çevrimdışı/deneysel köprü olarak duruyor. Uygulama içindeki `Kur` düğmesi **mevcut imzalı Setup** yöntemini çalıştırmaya devam eder.
- Windows/PySide6/gerçek GitHub e2e testleri bu ortamda çalıştırılmadı.

## Test
`89 passed, 2 skipped` — r335 delta keşfi, panel bağlantı sözleşmesi, r332/r333/r334 ve mevcut güvenli güncelleme regresyonları.

---

## R336_IMZALI_DELTA_PAKET_URETIMI.md

# r336 — Doğrulanmış harici kaynak dosyaları için imzalı delta üretimi

## Yeni bileşenler
- `delta_builder.py`: eski/yeni **açılmış kurulum dizinlerini** karşılaştırır. Yalnızca `resources/`, `translations/`, `themes/` içindeki mevcut ve güvenli uzantılı dosya değişikliklerini kabul eder. EXE, Python kodu, başka bir kurulum dosyası veya desteklenmeyen içerik değişirse delta üretimini reddeder; tam Setup gerektirir.
- Kaynak ekleme/silme, aynı ada farklı büyük/küçük harf, link/junction, geçersiz yollar, hatalı sürüm, aynı çıktı adına üzerine yazma yasaktır.
- Gerçek kurulum güven politikasına kayıtlı Ed25519 açık anahtarıyla eşleşmeyen özel anahtar imzalama için kabul edilmez.
- Üretim üç dosya verir: `PackPilot-<version>-delta.zip`, `PackPilot-<version>-delta.json`, `PackPilot-<version>-delta.json.sig`. İmza 64 bayt ham Ed25519 formatındadır ve r335 keşif/doğrulama koduyla uyumludur.
- `common_release_job.prepare_resource_delta_assets`: aynı işte doğrulanmış derleme ve imza kanıtı ister. Ürettiği üç dosya, **halihazırdaki** `common_release_job.draft(..., additional=...)` üzerinden açık yetki ve güvenlik kontrollerine tabi tutularak GitHub taslağına eklenebilir. Yeni yayın yolu veya otomatik yayın onayı yoktur.

## Bilinçli sınırlar
- Bu kaynak pakette delta **otomatik/uzman ekranlarına kendiliğinden bağlanmadı**. Önceki ve yeni **kurulu dosya ağaçlarının** doğrulanmış baz anlık görüntüleri sağlanmadan gerçek delta çıkarılmaz. Sadece kaynak kodu diff'i geçerli bir Windows yaması değildir.
- Çalışan `.exe`, Python uygulama modülleri, derleme bağımlılıkları, yeni/silinen dosyalar için tam imzalı Setup devam eder.
- Delta yükleme GUI'sinde r335'te olduğu gibi **kapalıdır**. Windows/PyInstaller/izin/geri dönüş uçtan uca doğrulanmadan etkinleşmemeli.
- Kullanıcı onayı olmadan GitHub taslağı oluşturulmaz veya yayımlanmaz. Önceki sürümden yeni sürüme aynı etiket/veri bütünlüğü doğrulaması korunur.

## Test
- 58 hedefli delta + güvenli güncelleme testi başarılı.
- 33 yayın taslağı / sürüm politikası / delta testi başarılı.
- Windows/PySide6 ve gerçek GitHub yayın doğrulaması yapılmadı.

---

## R337_HIZLI_GUNCELLEME_GUVENLI_ONIZLEME.md

# r337 — Uygulama içi hızlı güncelleme ön doğrulaması

## Eklenen davranış
- `delta_preflight.py`: İmzalı delta manifesti, kurulu başlangıç dosyalarının SHA-256 değerleri ve GitHub'dan alınan ZIP içeriğini **kurulumu değiştirmeden** doğrular.
- `app_update_panel.py`: İmzalı hızlı güncelleme adayı bulunduğunda "Hızlı Güncellemeyi İndir ve Doğrula" düğmesini gösterir. İndirme ve doğrulama ayrı Qt iş parçacığında yapılır; uygulama arayüzünü bloke etmez.
- İndirme/çıkarma geçici klasörü hem başarı hem de hata sonrası temizlenir. Tam Setup güncellemesi ayrı ve kullanılabilir kalır.
- Geçersiz delta adayı hiçbir zaman kurulabilir kabul edilmez. Ön doğrulama sonucu kurulum yetkisi değildir.

## Henüz etkin olmayanlar
- Hızlı delta paketini Windows kurulumuna uygulama, EXE kodunu yama, yeni sürüm başlatma ve sağlıklı açılıştan sonra işlem yedeği temizleme **bu sürümde etkin değildir**.
- Windows'taki güvenilir dış işlem/yardımcı ve kurulum izinleri, gerçek PyInstaller dağıtımı üzerinde test edilmeden hızlı kurulum açılmamalı.
- `r336` üreticisinin önceki ve yeni kurulu dizinleri mevcut otomatik/uzman ekranlarından kendiliğinden toplaması henüz bağlı değil. Güncelleme için doğrulanmış kurulmuş dosya görüntüleri gereklidir.

## Testler
- 102 başarılı, 2 atlanan ilgili güvenli güncelleme ve güncelleyici regresyon testi.
- Windows Qt GUI ve gerçek GitHub/Windows kurulum uçtan uca çalıştırılmadı.

---

## R338_DELTA_KURTARMA_DURUMU.md

# r338 — Güvenli delta kurtarma durumu ve ikinci işlemi engelleme

- `delta_recovery.py`, yalnızca açıkça belirtilen kurulum köküne ait, doğrudan `packpilot-transaction-*` dizinlerini okur. Bağlantıları izlemez, başka kurulumun işlemlerini karıştırmaz ve sınırı aşan dizin taramasını reddeder.
- `prepared`, `applying`, `pending_health`, `rollback`, `committed`, `rolled_back` durumlarını ayırır. Bozuk işlem kaydını veya güvenli olmayan bağlantıyı **başarılı işlem olarak görmez**.
- `delta_transaction.prepare_transaction()` artık önceki bir hızlı güncellemenin çözülmediği durumda ikinci işlem oluşturmayı reddeder. Hiçbir yedek yalnızca tarama sırasında silinmez.
- `committed` veya `rolled_back` durumundaki işlem kayıtları temizlenebilir olarak raporlanır ancak otomatik silinmez; `pending_health` sağlık onayı gerektirir ve `applying` / `rollback` çevrimdışı kurtarma gerektirir.
- Bu çalışma, r337'deki **salt doğrulama** kullanıcı arayüzünü değiştirmez. Windows güvenilir kurulum yardımcısı ve gerçek kapat/yükle/aç/sağlık onay mekanizması tamamlanmadığından **hızlı güncelleme kurulumu etkin değildir**. PyInstaller içine gömülü Python/EXE dosyaları hâlâ delta kapsamında değildir.
- Testler: 113 başarılı, 2 atlanan (ilgili güncelleme ve regresyon alt kümesi). Windows GUI, gerçek GitHub ve yerinde kurulum testi bu ortamda yapılmadı.

---

## R339_KALICI_DELTA_ISLEM_ALANI.md

# r339 — Hızlı güncelleme: çevrimdışı işlem için kalıcı doğrulanmış dosyalar

## Değişiklik

- `delta_transaction.prepare_transaction` doğrulanmış dosyaları artık yalnız geçici indirme/çıkarma klasörüne bağlı bırakmaz. Her dosyanın SHA-256 ve uzunluğu yeniden denetlenerek `packpilot-transaction-*/staged/` içine kopyalanır.
- İşlem kaydı `staged_root` alanıyla bu korumalı işlem alanına referans verir. İlk indirme klasörü temizlendikten sonra da Windows çevrimdışı yükleyicisi hazırlanmış dosyalara erişebilir.
- İşlem dosyaları sonradan değiştirilirse `apply_transaction` yeni ve eski dosyaların SHA-256 kontrolünü yaparak kapalı kalır; kurulum değiştirilmez.
- Başarılı sağlık onayı sonrası işlem klasörü, içine alınan staged dosyalar ve yedeklerle birlikte temizlenir. Rollback senaryosunda yedeklerin korunması sürer.
- `tests/test_r339_persistent_delta_stage.py` ile bu durumlar test edilir.

## Doğrulama

- İlgili regresyon: `114 passed, 2 skipped`.
- Windows/PySide6 gerçek kurulum, sağlık callback'inin gerçek uygulama açılışına bağlantısı, EXE gömülü kod değişiklikleri ve GitHub uçtan uca yayın **henüz doğrulanmadı**.
- **Hızlı güncelleme kurulum butonu etkinleştirilmedi.** Mevcut tam Setup güncellemesi korundu.

## Sıradaki gereklilik

Güvenilir Windows launcher'ın açık kullanıcı onayı, imzalı deltanın tekrar doğrulanması ve ana işlem kapanışını kanıtlama adımları tamamlanmalı. Ardından uygulama açılışındaki gerçek sürüm/arayüz sağlık kanıtını işlemle eşleştiren lifecycle callback'in kabul testi yapılmalı. Tek başına kaynak ZIP'inin değiştirilmesi kurulu uygulamayı güncellemez.

---

## R340_WINDOWS_YENIDEN_ACILIS_GOZETIMI.md

# r340 — Windows yeniden açılış ve sağlık gözetimi

## Uygulanan
- `delta_windows_bridge.monitor_restarted_application`: çevrimdışı güvenilir yardımcı için, yeniden açılan PackPilot işlemini Windows handle ile izleyen bağımsız kurtarma bileşeni.
- `pending_health` durumunu izleme başlamadan doğrular. Uygulama sağlık onayı verip işlem klasörünü temizlemişse işlem başarılı kabul edilir; klasör silinmişken yeniden kilit dosyası açmaya çalışılmaz.
- Yeni uygulama sağlık onayı olmadan **gerçekten kapandığında**, dosya yedeklerini kullanarak çevrimdışı geri alır.
- Kapanış zaman aşımı, erişilemeyen PID, değişmiş işlem kaydı veya Windows dışı ortamda **kurulu dosyaları değiştirmez**, yedekleri korur.
- `tests/test_r340_delta_restart_watchdog.py`: erken kapanış, başarılı sağlık, zaman aşımı, başka platform ve değiştirilmiş işlem kaydı testleri.

## Henüz açık olanlar
- Bileşen **canlı Windows kurulumuna veya Ayarlar → Güncelleme düğmesine bağlanmamıştır**. Güvenilir, paketlenmiş launcher ve yetki/manifest tekrar doğrulaması ayrıca tamamlanmalıdır.
- Yeniden başlatılan PackPilot'un gerçek Qt yaşam döngüsünden sağlık onayı vermesi ve doğru sürüm kimliğinin doğrulanması hâlâ Windows E2E testleri gerektirir.
- Gömülü Python/EXE değişiklikleri delta kapsamı dışındadır; mevcut imzalı tam Setup yolu korunur.
- Bu bileşen temizleme için başarı onayı almadan yedek silmez. Geri alınmış işlem yedekleri kurtarma kaydı olarak kalır.

## Doğrulama
- İlgili delta, mevcut güvenilir tam Setup güncelleyicisi regresyonları: **124 passed, 2 skipped** (Linux/Python ortamında).
- Gerçek Windows/PySide6/Inno Setup/GitHub uygulama testi yapılmamıştır.

---

## R341_DELTA_ACILIS_KURTARMA_BILDIRIMI.md

# r341 — Hızlı güncelleme açılış kurtarma denetimi

## Kaynakta uygulanan
- `delta_startup_status.py`: kurulu uygulamanın kullanıcıya ait `LOCALAPPDATA/PackPilot/DeltaTransactions` kayıtlarını salt okunur inceler; işlem kaydı bulunmamasını normal kabul eder.
- Tamamlanmamış `prepared`, `pending_health`, `applying`, `rollback` ve bozuk kayıtları, işlem kanıtı silmeden duruma özel Türkçe uyarıyla raporlar.
- `app_update_panel.py`: Qt UI iş parçacığını engellemeyen arka plan denetimi, ayrı görünür kurtarma uyarısı, denetim bitene dek hızlı delta önizlemesini kapalı tutma, çözülmemiş işlemlerde yeni delta önizlemesini engelleme.
- `tests/test_r341_delta_startup_status.py`: eksik işlem alanı, hazırlanmış/kısmen uygulanmış işlem, bozuk kayıt, okunamayan alan, güvenli klasör seçimi, UI bağlantısı ve otomatik kurulum/başarı onayı yapılmaması regresyonları.
- `tests/test_r337_delta_preflight.py`: buton etkinliğinin yeni kurtarma korumasını doğrulaması için yenilendi.

## Sınırlar — yanlış güven duygusu yaratma
- Gerçek Windows dosya değiştirme ve uygulama içinden delta kurulumu **bilerek etkin değil**. Bu sürüm bir açılış/kurtarma gözlem katmanıdır.
- Sağlık onayını otomatik vermez; mevcut `confirm_startup_health` fonksiyonunu arayüze güvenli bir yetkilendirme olmadan bağlamaz.
- Güvenilir, paketlenmiş Windows yardımcısı ile açık kullanıcı onayı, gerçek kurulum dizini, yetki yükseltme ve Windows Qt E2E testleri henüz tamamlanmadı.
- Python/EXE içine gömülen modüller hızlı delta kapsamı dışında kalır; tam Setup korunur.

## Doğrulama
- `python -m pytest -q tests/test_r33*.py tests/test_r34*.py tests/test_secure_update_1319.py tests/test_update_manifest_recovery.py`
- 136 başarılı, 2 atlandı (Linux başsız test ortamı). Windows Qt / gerçek kurulum çalıştırılmadı.

---

## R342_GERCEK_ACILIS_SAGLIK_ONAYI.md

# r342 — Gerçek Qt açılışında delta sağlık onayı

## Tamamlanan bağlantı
- `delta_health.py`: doğrulanmış güncellemenin aynı kurulum kökü, yalnızca tek pending-health işlemi, doğru çalışan uygulama sürümü, görünür ve hazırlanmış Qt arayüzü ile doğrulanmasının ardından mevcut SHA-256 doğrulamalı `confirm_startup_health` yolunu kullanır.
- `main.py`: yalnız paketlenmiş uygulama açıldıktan sonra Qt event loop içinde sağlık onayı denemesini yapar; başarıda kullanıcıya bildirir ve kurtarma uyarısını kaldırır.
- Sürüm uyuşmuyorsa veya kurulmuş kaynak bozuksa başarı onayı verilmez, geri alma yedekleri korunur.
- 7 yeni test; güvenli güncelleyici regresyonlarıyla birlikte 143 başarılı, 2 atlanan.

## Önemli gerçek sınırlar
- Bu kaynak **Windows üzerinden delta kurulumu başlatmaz**. Kurulum yardımcısının güvenilir, paketlenmiş, imzalı ve gerçek Windows ortamında sınanmış tetikleme yolu hâlâ eksik.
- `VERSION.txt` PyInstaller dağıtımında gömülü ise yalnız dış kaynak dosyalarını değiştirmek yeni uygulama sürümü anlamına gelmez; dolayısıyla mevcut modelde sırf tema dosyası değişikliği için hedef sürüm sağlık onayını geçemez. Bu güvenlik kontrolünü sahte sürüm beyanıyla aşmadık.
- PyInstaller içine gömülü Python modülleri hızlı güncelleme kapsamında değildir. İstenen küçük kod güncellemeleri için bir defalık yeni dağıtım mimarisi ve tam Setup gereklidir.
- Gerçek Windows kurulum ve Qt E2E testi bu Linux ortamında mümkün değil; bağımsız Windows kabul testi gereklidir.

---

## R343_IMZALI_MODULER_PYTHON_MIMARISI.md

# r343 — EXE'den bağımsız imzalı Python kod mimarisi

## Çözülen mimari engel
Mevcut PackPilot `--onedir` PyInstaller kurulumunda Python modülleri EXE/PYZ içinde derleniyordu. Derlenmiş EXE modüllerini `--add-data` ile eklenen kaynak `.py` dosyaları otomatik olarak geçersiz kılmaz. Önceki delta kodu bu nedenle gerçek Python kod güncellemelerini yapamıyordu.

r343'te yeni tam Setup derlemesinin başlangıç dosyası `frozen_bootstrap.py` oldu. Sabit, güvenilir başlatıcı açılışta `_internal/code-updates/active/{manifest.json,manifest.sig,code.zip}` üçlüsünü arar. Bulursa, **önce** güvenilir Ed25519 kamu anahtarı ve PIN'li politika ile imza, şema, temel sürüm, tüm dosyalar ve tüm SHA-256 özetleri doğrulanır; daha sonra yalnız açıkça listelenen saf Python modülleri PyInstaller importer'ından önce yüklenir. Harici `main.py` de bu kapsamdadır. Klasör yoksa EXE içindeki çalışır temel sürüm aynen başlatılır. Geçersiz imzalı paket varken asla kodu çalıştırmaz. Harici modüllerin `__file__` değeri mevcut `_internal` kaynak köküne işaret ettiğinden var olan ikon ve çalışma yolu beklentileri korunur.

`frozen_bootstrap.py`, `signed_code_overlay.py` ve başlatıcı güven zincirine ait `secure_update.py`, `release_center_profiles.py`, `release_repository_identity.py` kod paketine alınmaz. Bunlar güncelleme için tam Setup gerektirir. `runtime_version.installed_runtime_version` sürümü yalnız doğrulanmış sabit başlatıcının bellekteki kod sürümünden alır; kaynak `VERSION.txt` değişmedi diye yeni kodu eski sürüm saymaz. Açılış sağlık kontrolü ve Güncelleme ekranı bu değeri kullanır.

`tools/build_signed_code_update.py` explicit geliştirici komutuyla sürümü, sabit runtime temelini ve mevcut eşleşen özel anahtarı ister. Mevcut anahtarı **asla** yaratmaz veya değiştirmez. Kodun tamamını deterministik sıkıştırılmış ZIP, kapalı şema manifest ve Ed25519 imzası olarak üretir. Otomatik yayın veya kurulum yapmaz.

## Gereken geçiş
1. **Bir defa tam Setup:** Windows'ta yeni sabit başlatıcıyla 1.3.24 tabanlı EXE yeniden derlenir; normal güvenli kurulum ve kullanıcı onayıyla dağıtılır. Eski PackPilot EXE bu dış kod katmanını tanımadığı için eski kurulumlara doğrudan kod ZIP'i atmak işe yaramaz.
2. Bundan sonraki *yalnız Python kaynak değişiklikleri* için yeni bir tam kaynak kod imzalı `code.zip + manifest.json + manifest.sig` hazırlanabilir; EXE'yi yeniden derlemek gerekmeyebilir.
3. İmzalı kod paketini **kurulu bilgisayara uygulamak için** ayrı güvenilir Windows çevrimdışı işlem/çift slot, açık güncelleme onayı, gerçek Win11 kabul testi ve geri alma yaşam döngüsü henüz bağlanmadı. Kullanıcı arayüzünden kod güncelleme düğmesi **aktif değil**.
4. PyInstaller başlatıcısı, Python sürümü, üçüncü taraf bağımlılıklar, Qt/DLL dosyaları, imza politikası veya kaynaklar değişiyorsa tam Setup zorunlu. Saf Python değişiklikleri dahi gerçek Windows Qt ve CLI smoke testini geçmek zorunda.

## Doğrulama kapsamı
- İmzalı kod arşivi oluşturma; yükleme önceliği; aynı kaynak kökü; geçersiz imza; değiştirilmiş ZIP; değiştirilmiş dosya; yanlış temel sürüm; eksik dosya; bağlantılı yol ve üzerine yazma reddi.
- Önceki `delta_*`, `secure_update` ve tam Setup regresyonlarının seçilmiş alt grubu.
- **Bu Linux ortamında gerçek Windows derleme, PyInstaller import-hook, Inno Setup, kurulum, güncelleme/geri alma E2E çalıştırılamadı.**

## Güvenlik sınırı
Bu ilk sürüm **kaynak kod dağıtım mimarisini** çözer; gerçek Windows kurulumuna kod paketini otomatik uygulama mekanizması henüz etkin değildir. Eski resource-delta manifesti kod dağıtımı için yanlışlıkla kullanılmaz. GitHub yayımlama zinciri ve yayın onayı değiştirilmemiştir.

---

## R344_BES_URETIM_YONTEMI.md

# r344 — Beş üretim yöntemi: ortak karar ve güvenli seçim altyapısı

## Yapıldı
- Beş yöntem ortak `delivery_mode_policy.py` içinde tanımlandı: `auto` (varsayılan), `delta`, `patch_exe`, `full`, `full_patch`.
- Otomatik seçim, doğrulanmış teknik yetenek kanıtları mevcutsa önce delta, ardından yama EXE, ardından tam Setup seçer. Açık yöntem seçimlerinde başka çıktıya sessizce geçmez.
- Ayarlar > Paketleme'de genel varsayılan, Otomatik Mod'da seçim, Uzman Modu > Paket Yapılandırması'nda uygulama bazlı seçim eklendi. Tercihler ayrı tutulur; her uygulama genel varsayılanı geçersiz kılabilir.
- `generic_exe.py` derleyicisinde `--delivery-mode` CLI sınırı eklendi. Derleme başlamadan uygunluk denetimi yapılır. Otomatik ve Uzman arayüzünün ilgili yollarında aynı fail-closed denetim bulunur.
- Mevcut genel backend henüz yalnızca tam kurulum üretimini destekler. Bu nedenle delta, yama EXE ve tam+yama seçimleri doğrulanmış gerçek yama üreticisi bağlanana kadar açık hata ile reddedilir. `auto` bu backendde tam kurulum seçer.

## Henüz yapılmayanlar
- Tüm hedef uygulama teknolojileri için gerçek delta/yama EXE üretim motoru ve sürümler arası kanıt tedariki.
- Otomatik/Uzman/yayın merkezinin tüm alternatif yürütme yollarına aynı politikayı uçtan uca bağlama.
- Yama EXE'nin ayrı bir güvenilir, imzalı Windows uygulayıcısı olarak üretimi.
- Windows 11 üzerinde Qt görsel kabul testleri, gerçek kurulum ve geri alma denemeleri.
- Yalnızca delta yayımlanan sürümlerin mevcut sürüm manifesti/Setup zorunluluğu ile güvenli ilişkilendirilmesi.

## Doğrulama
- 41 seçilmiş başsız test başarılı.
- 2 Otomatik Mod GUI testi bu Linux ortamında PySide6 olmadığından çalıştırılamadı (test başarısızlığı değil, bağımlılık eksikliği).
- `generic_exe.py --delivery-mode delta` ve `patch_exe` reddetme denemeleri doğru şekilde hata kodu 1 verdi; yanlışlıkla tam Setup oluşturmadı.
- Kaynak sürümü 1.3.24, geliştirme revizyonu r344; herhangi bir yayın veya otomatik güncelleme yapılmadı.

---

## R345_DOGRULANMIS_UYGULAMA_DELTA_URETIMI.md

# r345 — Üçüncü taraf uygulamalar için doğrulanmış delta üretimi

## Somut olarak eklendi

- `delivery_evidence.py`: Önceki/yeni gerçek kurulum görüntülerinin **tamamını** karşılaştırır; yayıncının önceden sabitlenmiş Ed25519 anahtarıyla imzaladığı güncelleme yeteneğini ve mevcut kurulu yardımcının SHA-256'sını doğrular. Yalnızca `resources`, `translations`, `themes` altında zaten bulunan dış kaynak dosyaları değişmişse delta uygunluğu verir. EXE/kod/DLL değişikliği, ekleme-silme, yol çakışması, bağlantılar ve güvenilmeyen yardımcı kesin olarak reddedilir.
- `delivery_delta_builder.py`: Geçerli kurulum görüntüleri ve imzalı yetenekten **3 gerçek çıktı** üretir: ZIP, manifest (schema 2), ham Ed25519 imzası. Çıktıları imza/özet doğrulamasından geçirir; mevcut dosyaların üzerine yazmaz.
- `tools/create_delivery_delta.py`: Yerel kullanım için doğrulanmış girdiler isteyen komut satırı aracı; indirme, EXE çalıştırma veya GitHub yayını yapmaz.
- `common_release_job.prepare_registered_delivery_delta_assets`: Kayıtlı bir uygulamanın önceden **derlenmiş ve imzalanmış** işi altında bu üç çıktıyı ek yayın dosyaları olarak hazırlayan ortak fonksiyon. Mevcut yetkili GitHub taslağı akışını kullanmak üzere tasarlandı.
- `delivery_mode_policy.choose_delivery` mevcut 5 yöntemi korur; kanıt olmadan yama yöntemi seçimi reddedilir.

## Önemli bilinçli sınırlar

1. **Yama EXE üretilmiyor.** Her uygulamaya güvenle yüklenebilen, güvenilir Windows patch EXE için gerçek Windows imzalama/uygulama/geri alma kabul testi gerekli. Mevcut gerçek yama EXE yeteneği `False` kalıyor.
2. **Delta-only GitHub yayımlama kapalı.** Mevcut ortak yayın, imzalı tam kurulum temel eseri istiyor. Yeni schema-2 imzalı paket, hedef uygulamanın kurulu güncelleyicisi o şemayı kabul edecek şekilde dağıtılmadan yayınlanmamalı.
3. Otomatik ve Uzman GUI üretim yolları henüz gerçek kanıt girdilerini kendiliğinden sağlayamıyor; bu yüzden kullanıcıya her beş yöntemin çalıştığı iddia edilemez.
4. Sahte kaynak kodu karşılaştırması yapılmıyor: delta planı iki **kurulu dağıtım görüntüsünü** gerektirir. Dış kaynak sınırlaması nedeniyle Python modül güncellemeleri ve eklenen/silinen dosyalar desteklenmiyor.
5. Gerçek Windows 11 / Qt / Setup / yayından kurulum uçtan uca testi yapılmadı. GitHub taslağı veya yayını oluşturulmadı.

## Devam için kilit iş

- Kurulu güncelleyicide yeni schema-2 manifesti, uygulama kimliği, kurulu yardımcının sabit özeti ve sağlık onayını **gerçek Windows kurulumunda** doğrula.
- Güvenilir yama EXE derleyicisini Windows üzerinde üret ve imzala; `patch_exe` yeteneğini ancak bu testlerden sonra aç.
- Delta-only yayımlamada tam Setup yerine dağıtılacak yama eserinin imzalı makbuz/sürüm/etiket zincirini ortak yayın altyapısına sözleşmeli olarak ekle.
- Otomatik/Uzman/Yayın Merkezi işlerinde güvenilir eski sürüm görüntüsü tedariki ve yeni yöntemleri uçtan uca bağla.

---

## R346_ORTAK_URETIM_PLANI_VE_DELTA_TUKETICI.md

# r346 — Ortak üretim planı ve üçüncü taraf delta tüketicisi

## Gerçek uygulanan değişiklikler

- `delivery_output_engine.py`: Beş yöntemin **kanıta dayalı** kararlarını derleme başlamadan hesaplar. `auto` için doğrulanmış delta uygunsa yalnızca delta üçlüsünü üretir ve tam Setup derleyicisini çağırmaz. Delta uygunsuzsa yalnızca gerçek full backend varsa `full` seçer. `delta` ve `full_patch` zorlamasında sessizce farklı üretim yapılmaz. `patch_exe` desteği hâlen güvenle kapalıdır.
- `produce_verified_delivery`: Mevcut imzalı üçüncü taraf delta üreticisi ile standart tam Setup derleyicisinin callback tabanlı ortak çağrı noktası; bu yordamın **var olması** Windows kurulumunun veya GUI menülerinin bağlandığı anlamına gelmez. GitHub yayınına otomatik gönderim yapmaz.
- `delivery_delta_consumer.py`: schema-2 imzalı güncelleme paketi, kurulu güncelleyici özeti, dosya listesi, kurulu eski dosya özetleri ve ZIP girdilerini kontrol eder; yeni kaynak dosyaları ve yedekleri **korumalı, çevrimdışı işlem klasörüne hazırlar**. Çalışan uygulama dosyalarını değiştirmez; kurulum onayı vermez.
- `tests/test_r346_delivery_consumer.py`, `tests/test_r346_delivery_output_engine.py`: Tam/delta/otomatik kararları, yama EXE fail-closed, imza ve kurulu dosya değişimi, işlem alanının ayrılması, hazırlığın kurulumu değiştirmemesi, izin olmadan uygulamanın reddi ve geri alma kontrolleri.

## Testler

`python -m pytest -q tests/test_r344_delivery_modes.py tests/test_r343_signed_code_architecture.py tests/test_r342_delta_health_handshake.py tests/test_r341_delta_startup_status.py tests/test_r340_delta_restart_watchdog.py tests/test_r339_persistent_delta_stage.py tests/test_r338_delta_recovery.py tests/test_r337_delta_preflight.py tests/test_r336_delta_builder.py tests/test_r346_delivery_consumer.py tests/test_r346_delivery_output_engine.py tests/test_r345_signed_delivery_delta.py tests/test_r345_verified_delivery_evidence.py`

Sonuç: **112 passed** (seçilmiş başsız testler). Tam test paketi, PySide6 GUI ve gerçek Windows kurulum testi yapılmadı.

## Tamamlanmamış işler — özellikle açık bırakıldı

1. Genel Windows **yama EXE** derlenip Authenticode/Ed25519 ile güvenli kurulum zincirine bağlanmadı. `patch_exe=False` kalır.
2. **Delta-only GitHub yayın sözleşmesi** mevcut tam Setup imzalı makbuz/receipt doğrulamasını hâlâ gerektirir. Bu sürümde delta-only **yerel paket üretimi** mümkündür, delta-only GitHub **yayınlama** değildir.
3. Otomatik/Uzman/Yayın Merkezi'nin kendi ekranları ve `generic_exe` genel build backend'i yeni ortak çağrı noktasına henüz uçtan uca bağlanmadı. Bu bağlantının sağlanmış olduğu iddia edilmez.
4. Her uygulama kendine ait ve önceden kurulu, güvenilir schema-2 işlem uygulayıcısına ihtiyaç duyar. `prepare_signed_delivery_transaction` tek başına tam Windows güncelleme kurulum akışı değildir.
5. `.exe`, DLL, gömülü kod ve dosya ekleme/silme hâlâ bu delta türü için güvenle reddedilir. Windows üzerinde onaylı kapatma/geri alma/sağlık kontrolü olmadan bu özellik dağıtıma açılmamalıdır.

Hiçbir GitHub taslağı veya yayını oluşturulmadı. Gerçek kurulu uygulama üzerinde değişiklik yapılmadı.

---

## R347_DELTA_ONLY_YAYIN_ADAYI_VE_UERETIM_TEMIZLIGI.md

# r347 — Delta-only yayın adayı ve ortak üretimde hata temizliği

## Tamamlanan çalışma

- `delivery_delta_release_plan.py`: Üçüncü taraf uygulama için daha önce üretilmiş ZIP, JSON ve JSON.sig dosyalarından bağımsız, salt yerel delta-only yayın adayı oluşturur.
- Aday hazırlanırken uygulama kimliği, kaynak/hedef sürüm artışı, kurulu güncelleyicinin SHA-256 değeri, imzalı updater capability belgesi, ZIP/manifest/imza eşleşmesi ve Ed25519 doğrulaması tekrar yapılır.
- `recheck_delta_only_candidate` ile adaya eklenmiş alanlar, sahte `publishable` işareti, değişmiş dosya veya sürüm kimliği reddedilir.
- `delivery_output_engine.py`: Tam + delta üretiminde tam Setup üretimi/denetimi başarısız olursa o çağrıda oluşturulan üç delta dosyası temizlenir. Var olan dosyaların üzerine yazma yoktur.
- Yeni testler ve geçmiş güvenli güncelleme regresyonları çalıştırıldı: **169 passed, 2 skipped**.

## Henüz etkin olmayan yetenekler

- Bu yayın adayı GitHub taslağına otomatik yüklenmez veya yayımlanmaz (`publishable=False`). Mevcut GitHub sözleşmesi tam Setup makbuzu zorunlu kıldığı için, delta-only için uygun **ayrı uzaktan yayın/monotonik sürüm ve imza sürekliliği** sözleşmesi henüz yazılmadı.
- Windows yama EXE üretimi ve kurulu üçüncü taraf yardımcıya güvenli kurulum bağlantısı henüz tamamlanmadı.
- Otomatik Mod, Uzman Modu ve Yayın Merkezi GUI işlemlerinin tümü bu yeni üretim adayına uçtan uca bağlı değildir.
- Gerçek Windows, PySide6 ve GitHub yayımlama kabul testleri bu ortamda yapılmadı. Hiçbir canlı GitHub yayınına dokunulmadı.

## Güvenlik kararı

Yayın planında sahte Setup makbuzu üretmek veya doğrulanmamış bir yama EXE'yi `patch_exe` şeklinde ilan etmek yasak olmaya devam ediyor. Bu nedenle r347 **ara kaynak geliştirme sürümüdür; beş üretim yönteminin tamamlanmış dağıtımı değildir.**

---

## R348_SOZLESME_TABANLI_URETIM_MIMARISI.md

# r348 — Üretim sözleşmeleri ve delta-only yayın uyarlaması

## Gerçekleştirilen kod değişiklikleri

- `build_contracts.py`: beş kullanıcı modu için tek `BuildContract` / `resolve_contract` / `validate_contract_record` sözleşme yapısı. AUTO, doğrulanmış mevcut kapasiteden somut çıktı sözleşmesi seçer; seçilen ve etkin yöntem ayrı kayıt edilir.
- Her somut sözleşme için zorunlu çıktı rolleri sabitlenmiştir: tam Setup (`setup-exe`, `setup-manifest`, `setup-signature`), delta (`delta-zip`, `delta-manifest`, `delta-signature`), yama EXE (`patch-exe`, `patch-manifest`, `patch-signature`). `FULL_PLUS_PATCH` iki rol setini ister.
- `delivery_output_engine.py`: eski tuple tabanlı çağrıları korur; yeni `BuildContract` nesnesini de doğrulayarak üretim planına aktarabilir. `resolve_verified_build_contract` gerçek imzalı capability ve iki tam kurulum görüntüsünün mevcut doğrulama kapısından çözümleme yapar.
- `delivery_delta_release_plan.py`: `prepare_contracted_delta_candidate` ve `recheck_contracted_delta_candidate`, önceden imzası doğrulanmış üçüncü taraf delta adayını delta-only sözleşmesine bağlar. Canlı GitHub yayını kapalı kalır.
- `tests/test_r348_build_contracts.py`: otomatikin alt sözleşmeye çözülmesi, beş seçim, temel sürüm reddi, çıktılardaki zorunlu rol listeleri, değiştirilmiş kayıt reddi ve gerçek imzalı delta adayı uyumu.

## Sınırlar ve korunmuş güvenlik davranışı

- Sözleşme kaydı tek başına kriptografik kimlik kanıtı değildir; `evidence_sha256` kaydı, yetenek belgesinin Ed25519 doğrulamasının yerine geçmez. Gerçek uygulama kanıtı ve yayımlanacak baytlar ayrıca denetlenmelidir.
- Eski menülerde `current_generic_capabilities()` üzerinden tam Setup'a özgü ön kontrol hâlâ bulunuyor. Bütün GUI iş yolları sözleşme yöneticisine henüz uçtan uca taşınmadı; bunu tamamlanmış saymayın.
- `PATCH_EXE_ONLY` ve `FULL_PLUS_PATCH_EXE` çıktı sözleşmeleri tanımlanmıştır fakat doğrulanmış yama EXE üretici/uygulayıcısı olmadığı için genel motor bu işleri hâlâ reddeder.
- Delta-only GitHub yayın/provenance/installed updater kabul ve otomatik kurulum uçtan uca etkin değil. Canlı yayın yapılmadı; kullanıcı onayı gereksinimi devam ediyor.
- Gerçek Windows 11 / PySide6 GUI / Inno Setup / kurulum ve geri alma kabul testleri henüz çalıştırılmadı.

## Testler

`python -m pytest -q tests/test_r348_build_contracts.py tests/test_r344_delivery_modes.py tests/test_r345_signed_delivery_delta.py tests/test_r346_delivery_output_engine.py tests/test_r347_delta_only_candidate.py tests/test_r345_verified_delivery_evidence.py tests/test_r346_delivery_consumer.py tests/test_r343_signed_code_architecture.py tests/test_secure_update_1319.py tests/test_update_manifest_recovery.py`

Sonuç: **130 passed, 2 skipped** (seçilmiş başsız regresyonlar). Tam Windows test paketi yapılmadı.

---

## R349_ORTAK_SOZLESME_IS_KAPISI.md

# r349 — Ortak sözleşme iş kapısı ve çıktı makbuzu

## Yapılanlar

- `contract_job_runtime.py`: genel Windows derleyicisi için tek `generic_setup_gate` kullanılır. Genel derleyici sadece tam Setup üretebildiğinden `delta`, `patch_exe`, `full_patch` burada destekleniyor gibi gösterilmez. `AUTO` bu derleyicide yalnızca `FULL_SETUP` sonucuna çözülür; gerçek delta, doğrulanmış dış kurulum kanıtından `resolve_verified_job` ile çözülmelidir.
- `main.py` Otomatik Mod, `main_workflow_actions.py` Uzman Mod ve `generic_exe.py` CLI eski tekrarlı `choose_delivery/current_generic_capabilities` giriş kontrolleri yerine aynı kapıyı kullanır.
- `freeze_job` / `load_frozen_job`: iş başında çözülmüş sözleşmenin özetiyle beraber kalıcı kaydını hazırlar; sonradan ayar değişimi bu işi yeniden çözmez. Özet yanlışlıkla değişimleri tespit eder; **kimlik doğrulama imzası değildir**.
- `finish_job` / `recheck_finished_job`: tam sözleşme rol seti ve diskteki dosyaların SHA-256 değerlerinden **yayın yetkisi vermeyen** çıktı makbuzu hazırlar. Symlink/junction yolunda veya rol eksik/fazlaysa reddeder.
- Delta-only yerel yayın adayının Ed25519 doğrulaması (`delivery_delta_release_plan`) ve önceki tam Setup üretim zinciri korunur.

## Sınırlar

- **Bu sürüm delta-only GitHub yayımlamasını açmaz**, mevcut imzalı tam Setup yayınını etkilemez.
- **Genel Windows yama EXE üreticisi tamamlanmadı.** Doğrulanmamış üçüncü taraf yamaları kurulum veya yayımlama yetkisi verilmez.
- Yeni sözleşme iş makbuzu bütün otomatik/uzman kuyruk kayıtlarına ve Yayın Merkezi'nin tüm eski uçlarına henüz taşınmadı; bu adım için kaynak ve yayın kimliği üzerinde kalıcı iş şeması göçü gerekir.
- Gerçek Windows Qt/EXE uçtan uca kabul testi bu Linux çalışma ortamında yapılmadı.

## Testler

`python -m pytest -q tests/test_r349_contract_job_runtime.py tests/test_r348_build_contracts.py tests/test_r347_delta_only_candidate.py tests/test_r346_delivery_output_engine.py tests/test_r345_signed_delivery_delta.py tests/test_r344_delivery_modes.py tests/test_secure_update_1319.py tests/test_update_manifest_recovery.py tests/test_r343_signed_code_architecture.py`

Seçilmiş testler: **119 başarılı, 2 atlandı**.

---

## R350_SOZLESMELI_IS_YURUTUCUSU.md

# r350 — Sözleşmeye bağlı yerel iş yürütücüsü

## Uygulanan geliştirme

- `contract_workflow_executor.py`: `BuildContract` kararını işin başında donduran; `contract-check → produce → cryptographic-verification → output-receipt → local-handoff` aşamalarını yürüten yerel iş yürütücüsü.
- Üretici ve doğrulayıcılar etkin `BuildContract.outputs` aileleri üzerinden seçilir. Seçilmeyen çıktı ailesinin üreticisi çağrılmaz. Gerekli üretici veya kriptografik doğrulayıcı eksikse **herhangi bir üretimden önce** işlem durur.
- Üreticiler sözleşmenin belirttiği tam dosya rollerini döndürmek zorundadır. Fazla/eksik rol ve çıktıların sonradan değişmesi reddedilir. İş sonu makbuzu `publishable: false` olarak üretilir ve yeniden doğrulanabilir.
- `verified_delta_adapters`: r345 gerçek üçüncü taraf Ed25519 delta üreticisi ve güvenilir güncelleyici yeteneği doğrulayıcısı yürütücüye bağlandı. İmzalı ZIP/manifest/imza yeniden doğrulanır. `AUTO` delta seçmişse tam Setup çağrılmaz.
- `tests/test_r350_contract_workflow_executor.py`: sözleşme yönlendirmesi, eksik üretici/doğrulayıcı, tam Setup'a izinsiz geçiş, bozuk roller, değiştirilmiş makbuz/dosyalar ve gerçek imzalı delta üretimi için 13 yeni test.

## Güvenlik ve kapsam sınırları

- Yürütücü **GitHub'a yükleme veya yayın yapmaz** ve tek başına yayınlama/kurulum yetkisi vermez. Aşama günlüğü güvenlik imzası değildir; her yayın adımında iş makbuzu ve imzalı varlıklar yeniden doğrulanmalıdır.
- `full` ve `patch_exe` üretim aileleri için imzalı çıktı + gerçek Windows kurulum doğrulaması yapan güvenilir üretici/doğrulayıcı adaptörleri henüz genel iş akışına bağlanmış değildir. Yürütücü, bu üreticiler sağlanmadığında güvenli biçimde işlemi reddeder.
- Genel Windows yama EXE üreticisi, delta-only GitHub yayın sözleşmesi, Otomatik/Uzman UI kuyruk bağlantıları ve canlı Windows/PySide6 uçtan uca kabul testleri henüz tamamlanmadı.
- İş yürütücüsü yerel, senkron çekirdektir. İşin kuyrukta saklanması, iptali ve yeniden başlatılması Qt/işlem kuyruğu katmanında ayrıca entegre edilmelidir.

## Testler

`python -m pytest -q tests/test_r350_contract_workflow_executor.py tests/test_r349_contract_job_runtime.py tests/test_r348_build_contracts.py tests/test_r347_delta_only_candidate.py tests/test_r346_delivery_output_engine.py tests/test_r345_signed_delivery_delta.py tests/test_r344_delivery_modes.py tests/test_secure_update_1319.py tests/test_update_manifest_recovery.py tests/test_r343_signed_code_architecture.py`

Sonuç: **134 passed, 2 skipped** (seçilmiş Linux başsız testleri). Windows kabul testi yapılmadı.

---

## R351_SOZLESMELI_KUYRUK_VE_YAYIN_DEVRI.md

# r351 — Sözleşmeli İş Kuyruğu ve Yayın Merkezi Devir Köprüsü

## Eklenen modüller

- `contract_queue_bridge.py`: r350 yürütücüsünü mevcut `OperationQueue` içine **tek bir dondurulmuş sözleşmeyle** kaydeder, yalnızca kayıtlı sözleşme işini güvenilir üretici/doğrulayıcılarla çalıştırır ve sonuç için dosya-temelli devir makbuzu oluşturur.
- `common_operation_queue.py`: sözleşmeli işler için `contract_job` kimliğini kabul eder; kayıtlı uygulama ve işlem türüyle tutarsız sözleşmeyi reddeder. `start_next_if()` başka bir kuyruk işini yanlışlıkla almadan atomik biçimde sadece beklenen işi başlatır.
- `release_center_jobs.py`: tamamlanmış sözleşme işlerinden ancak **iş kimliği, sözleşme, güncel dosya özetleri ve bağımsız imza doğrulaması** uyuyorsa salt okunur yayın adayı listeler.
- `tests/test_r351_contract_queue_handoff.py`: başarılı işten devir, ayar değişikliğine rağmen sözleşme sabitliği, dosya/makbuz oynama, başka kuyruk işlemi, eksik doğrulayıcı, kesinti ve **gerçek Ed25519 imzalı üçüncü taraf delta üreticisi** için 13 test.

## Güvenlik sınırı

- Devir dosyasındaki `publishable` **daima false**. İmza ve güncel SHA-256 doğrulanmadan aday listelenmez.
- Kuyruk **yayın yapmaz, GitHub taslağı açmaz, uygulama kurmaz veya özel anahtar elde etmez**. Üretici ve kriptografik doğrulayıcılar güvenilir çağıran tarafından sağlanmak zorundadır.
- r351, yayın adayı listeleme ve kuyruk çalıştırma için **programatik köprü** sağlar. Otomatik Mod/Uzman Modu GUI düğmelerinin yeni kuyruk yürütücüsünü çağırması ve Yayın Merkezi'nin mevcut taslak/publish işleyicilerinin bu aday türünü alması **henüz uçtan uca bağlanmadı**.
- Tam EXE veya Windows yama EXE üretimi için güvenilir imzalı adaptörler yoksa bu işler yürütücüde fail-closed kalır. Delta-only GitHub yayın sözleşmesi henüz canlı yayına bağlanmadı.
- Kuyruk yeniden açıldığında yarım kalan iş `interrupted` olur; yeni yayın adayına dönüşmez, otomatik yeniden çalıştırılmaz.
- Üretici sonucuna ait makbuz tek başına yetki/ispat değildir; imza güveni/bağımsız yayın ön denetimi ve kullanıcı onayı ayrıca gerekir.

## Seçilmiş test sonuçları

`python -m pytest -q tests/test_r351_contract_queue_handoff.py tests/test_r350_contract_workflow_executor.py tests/test_r349_contract_job_runtime.py tests/test_r348_build_contracts.py tests/test_r347_delta_only_candidate.py tests/test_r346_delivery_output_engine.py tests/test_r345_signed_delivery_delta.py tests/test_r344_delivery_modes.py tests/test_secure_update_1319.py tests/test_update_manifest_recovery.py tests/test_r343_signed_code_architecture.py test_common_operation_queue.py`

**159 passed, 2 skipped** (Linux başsız). Gerçek Windows 11, PySide6 ekran, canlı GitHub yayın ve Windows kurulum/geri alma kabul testleri yapılmadı.

---

## R352_DOGRULANMIS_SOZLESME_YONLENDIRICISI.md

# r352 — Doğrulanmış Sözleşme Yönlendiricisi

## Uygulanan

- `contract_execution_router.py`: tek giriş noktası üzerinden **gerçek imzalı kapasite manifesti, önceki/yeni kurulum görüntüsü ve kurulu güncelleyici** yeniden doğrulanarak AUTO/DELTA/FULL+PATCH sözleşmesi seçilir ve kalıcı kuyruğa kaydedilir.
- Kuyruğun dondurulmuş sözleşmesi yürütülürken yalnızca güvenilir üretici/doğrulayıcı adaptörleri çağrılır; delta için r345'in gerçek Ed25519 üreticisi kullanılır.
- Yayın Merkezi için salt-okunur adaylar, dosya ve kriptografik doğrulama yenilenerek uygulama bazında listelenebilir. Aday `publishable=false` kalır.
- Windows yama EXE üreticisi bulunmadığı için PATCH_EXE_ONLY etkinleştirilmez; FULL_PLUS_PATCH için eksik tam Setup üretici/doğrulayıcısı varsa iş başarısız olur ve eksik paket yayınlanmaz.

## Bilinçli olarak henüz bağlı olmayanlar

- `main.py` Otomatik Mod ve Uzman Modu **gerçek başlatma butonları**, imzalı önceki/yeni kurulum görüntülerini henüz toplayıp bu yönlendiriciye vermiyor. Bu nedenle bu revizyon sadece GUI'nin çağırabileceği doğrulanmış servis API'sini sağlar, düğmelerin uçtan uca çalıştığı iddia edilmez.
- Yayın Merkezi'ndeki GitHub taslak oluşturma/onay/yayımlama işleyicisi bu adayları kabul etmiyor. Genel Windows yama EXE üreticisi yok.
- Canlı Windows/PySide6 GUI, EXE oluşturma, kurulum/geri alma veya GitHub uçtan uca kabul testi yapılmadı.

## Doğrulama

`python -m pytest -q tests/test_r352_contract_execution_router.py tests/test_r351_contract_queue_handoff.py tests/test_r350_contract_workflow_executor.py tests/test_r349_contract_job_runtime.py tests/test_r348_build_contracts.py tests/test_r345_signed_delivery_delta.py tests/test_r346_delivery_consumer.py`

**84 passed** (seçilmiş başsız testler).

---

## R353_GERCEK_DELTA_MASAUSTU_BAGLANTISI.md

# r353 — Otomatik/Uzman Modu imzalı delta üretim bağlantısı

## Gerçek bağlantılar

- Otomatik Mod ve Uzman Modu/generic paketleme akışında **Yalnızca Delta** seçildiğinde eski tam Setup arka ucuna yönlendirme kaldırıldı. Her iki giriş aynı `MainWorkflowActionsMixin._launch_signed_delta_contract` yolunu kullanır.
- `contract_delivery_ui.py`: imzalı güncelleme yeteneği, Ed25519 imza ve güvenilir açık anahtar, eski/yeni **kurulum görüntüleri**, kurulu güncelleyici ve yerel imzalama anahtarını açıkça isteyen pencere. Alanların girilmesi hiçbir şekilde güven kanıtı yerine geçmez.
- `contract_delivery_command.py`: r352 sözleşme çözümleyicisi → r351 kalıcı iş kuyruğu → r350 gerçek Ed25519 delta üreticisi → bağımsız doğrulama → yerel, yayın izni olmayan devir makbuzu. Otomatik çalışma ancak doğrulanmış delta girdileriyle mümkün; bu komut tam Setup veya yama EXE üretemez.
- `frozen_bootstrap.py`: kurulu PyInstaller başlatıcısında `--packpilot-contract-delta` alt komutunu ana Qt arayüzü açılmadan çalıştırır. Kaynak geliştirme ortamında Python komut dosyası çalıştırılır.
- `worker_operation_classification.py`: kurulu ve kaynak modundaki delta alt komutları ayrı `contract_delta` işlemi olarak tanınır; genel Setup olarak sınıflandırılmaz.
- Bütün yöntemlerde mevcut yayın için açık onay sistemi aynen korunur; yeni yürütücü GitHub taslağı bile oluşturmaz.

## Bilinçli sınırlar

- **Akıllı Otomatik** seçimi önceki/yeni güvenilir kurulum kanıtlarıyla önceden eşlenmediğinde mevcut tam Setup yolunu sürdürür. Delta olduğunu yalnızca kaynak kod farkından tahmin etmez.
- `PATCH_EXE_ONLY` ve `FULL_PLUS_PATCH` için gerçek, Windows'ta doğrulanmış yama EXE üreticisi hâlâ yoktur; eski güvenli reddetme korunur.
- Yayın Merkezi devir adayı üretimi servis seviyesinde mevcuttur; gerçek taslak oluşturma ekranına seçilebilir aday işlemi henüz eklenmedi.
- Geçerli kaynak projesi ile yeni kurulum görüntüsünün provenance bağı henüz merkezi kayıt altında otomatik eşlenmedi; açık imzalı yetenek ve kurulum görüntüsü bağımsız kontrol ediliyor. Github kaynak revizyonunun izlenmesi ayrıca tamamlanmalı.
- Windows 11 + PySide6 kurulumu, gerçek PyInstaller EXE çalıştırılması, imzalı GitHub taslağı ve tam regresyon **bu ortamda test edilmedi**. Sadece kaynak düzeyi ve başsız testler doğrulandı.

## Testler

`python -m pytest -q tests/test_r353_*.py tests/test_r352_contract_execution_router.py tests/test_r351_contract_queue_handoff.py tests/test_r350_contract_workflow_executor.py tests/test_r349_contract_job_runtime.py tests/test_r348_build_contracts.py tests/test_r345_signed_delivery_delta.py tests/test_r346_delivery_consumer.py tests/test_worker_operation_classification_phase3.py tests/test_secure_update_1319.py`

Sonuç: **138 passed, 2 skipped**. GUI entegrasyon işaretleri için yalnızca AST/kaynak testleri yürütülmüştür.

---

## R354_SOZLESMELI_DELTA_GITHUB_TASLAGI.md

# r354 — Sözleşmeli DELTA_ONLY GitHub taslağı

## Gerçek yapılan iş

- `contract_delta_draft.py`: r351 kuyruk/devir makbuzunu, r348 etkin `DELTA_ONLY` sözleşmesini ve çağıranın bağımsız Ed25519 doğrulayıcısını tekrar doğrulayan yerel taslak planı. Zorunlu dosyalar **yalnızca** delta ZIP, JSON manifest ve Ed25519 imzasıdır; Setup EXE/makbuzu oluşturulmaz/istenmez.
- Hedef GitHub deposu, kayıtlı değişmez sayısal repo ID üzerinden tekrar çözülür; uygulamanın mevcut `common_release_layout` deposu ve sürüm etiketiyle eşleştirilir.
- GitHub taslağı işlemi, yalnızca hedef uygulama, sürüm, repo ve etiketi içeren **tam onay metni** ile başlatılır. Önceki yayımlanmış/ön sürümler, uyumsuz/yarım taslaklar ve çakışan uzak dosyalar reddedilir; --clobber kullanılmaz.
- Uzak taslak dosyaları yeniden indirilir ve yerel kanıtlarıyla **boyut + SHA-256** doğrulaması yapılır. Kodun hiçbir yerinde GitHub yayınlama (`release edit --draft=false`) komutu bulunmaz. Bu iş **taslak**, resmî yayın değildir.
- `contract_delta_draft_cli.py`: önce `review_only` ön inceleme ve gerekli tam onay metni; yalnızca `--approve-draft` ile ayrı çağrıda taslak oluşturma. Kayıtlı yayın güven profilindeki Ed25519 parmak iziyle açık anahtar tekrar bağlanır.
- `frozen_bootstrap.py`: `--packpilot-delta-draft` sabit alt komutu. `worker_operation_classification.py`: alt komutun genel Setup olarak değerlendirilmesini engeller.

## Bilinçli sınırlar / yapılmamış işler

- Yayın Merkezi'nin mevcut **grafiksel taslak oluşturma düğmesi** henüz sözleşmeli delta taslağına yönlendirilmedi. r354'te güvenli motor ve CLI vardır; GUI akışı ayrı bağlanmalıdır.
- Gerçek GitHub API'ye yazma işlemi yapılmadı. Testlerde taklit GitHub kullanıldı. Deponun yayın onayı, uzaktan sürüm sürekliliği, mevcut kurulu güncelleyicinin delta-only yayınlarını okuyabilmesi ve gerçek Windows kabul testleri **henüz tamamlanmadı**.
- Windows yama EXE üreticisi, FULL_PLUS_PATCH uçtan uca yayın, AUTO önceki sürüm kanıt eşleştirmesi hâlâ eksik.
- Yalnızca kayıtlı uygulama güven profilinin doğrulanmış, mevcut ve güvenilir olarak yönetildiği ortamda taslak CLI kullanılmalıdır. Yalnızca kullanıcı tarafından yeni sağlanan bir PEM dosyası güven kaydı yerine geçmez.
- `gh release create/upload` çağrılarında oluşabilecek ağ kesintileri uzakta kısmi taslak bırakabilir; tekrar işlemde dosyalar uyuşmuyorsa **otomatik üzerine yazılmaz** ve manuel inceleme gerekir.

## Test

`python -m pytest -q tests/test_r354_delta_only_draft.py tests/test_r353_desktop_contract_wiring.py tests/test_r353_contract_delivery_command.py tests/test_r352_contract_execution_router.py tests/test_r351_contract_queue_handoff.py tests/test_r350_contract_workflow_executor.py tests/test_r349_contract_job_runtime.py tests/test_r348_build_contracts.py tests/test_r347_delta_only_candidate.py tests/test_r345_signed_delivery_delta.py tests/test_r346_delivery_consumer.py tests/test_worker_operation_classification_phase3.py tests/test_secure_update_1319.py`

**157 passed, 2 skipped** (Linux/başsız; gerçek Windows/PySide6, canlı GitHub ve tüm kaynak testleri yapılmadı).

---

## R355_YAYIN_MERKEZI_DELTA_TASLAK_ARAYUZU.md

# r355 — Yayın Merkezi'nde DELTA_ONLY taslak girişinin bağlanması

## Gerçek değişiklikler

- `release_center_panel.py`: **Doğrulanmış İşler** sekmesinde mevcut tam Setup taslağı düğmesinden bağımsız **İmzalı Delta İşinden GitHub Taslağı…** düğmesi. Aktif/seçili uygulama kimlikleri uyuşmuyorsa veya işlem çalışıyorsa giriş reddedilir.
- `contract_delta_draft_dialog.py`: mevcut `contract_delta_draft_cli.py` motorunu kullanan GUI kanıt seçimi, `QProcess` ile **arka planda salt okunur** ön inceleme, hedef repo/etiket/üç dosyanın gösterilmesi, ayrıca birebir yazılması gereken onay ve bundan sonra ana GUI worker'ına devretme.
- `contract_delta_draft_cli.py`: GUI'de seçilen uygulamayı kuyruk sözleşmesinin uygulama kimliğine bağlayan, isteğe bağlı `--expected-app` parametresi. Bu kontrol, bağımsız CLI'dan önceki kullanımları bozmaz.
- `tests/test_r355_delta_draft_gui_wiring.py`: GUI yönlendirmesi, uygulama kimliği, ön inceleme ve açık onay bağlantısı testleri.

## Bilinçli sınırlamalar

- Bu arayüz mevcut tam Setup yayın akışının yerine geçmez. Yalnızca önceden tamamlanmış ve imzalı `DELTA_ONLY` işlerini ele alır. Kuyruk, makbuz, depo ID'si, imzalı güncelleyici yetenek belgesi, imza, açık anahtar, kurulu güncelleyici ve yerel güven profili henüz kullanıcı tarafından seçilir; otomatik kanıt bulma/tek tık akış **eklenmedi**.
- Ön inceleme `review_only` dışında başarı kabul etmez. Kullanıcı onay vermeden `gh release create/upload` çağrılmaz. Taslak oluşturma komutu, önceki imzaları ve uzak dosyaları **yeniden** doğrular; taslağı resmen yayımlamaz.
- `PATCH_EXE_ONLY` için genel Windows üreticisi, `FULL_PLUS_PATCH` ve tüm `AUTO` gerçek yayın akışları hâlâ eksik. Gerçek Windows/PySide6 GUI ve canlı GitHub çağrısı denenmedi.
- İş akışı yalnızca geçmişten güvenli olarak alınmış kanıtlar için kullanılmalı; kullanıcıdan alınan yeni PEM dosyası yerel güven profilinin yerine geçmez.

## Test

`python -m pytest -q tests/test_r355_delta_draft_gui_wiring.py tests/test_r354_delta_only_draft.py tests/test_r353_desktop_contract_wiring.py tests/test_r353_contract_delivery_command.py tests/test_r352_contract_execution_router.py tests/test_r351_contract_queue_handoff.py tests/test_r350_contract_workflow_executor.py tests/test_r349_contract_job_runtime.py tests/test_r348_build_contracts.py tests/test_r347_delta_only_candidate.py tests/test_r345_signed_delivery_delta.py tests/test_r346_delivery_consumer.py tests/test_worker_operation_classification_phase3.py tests/test_secure_update_1319.py`

**161 passed, 2 skipped** (Linux/başsız; Windows Qt + canlı GitHub kabul testi yok).

---

## R356_DELTA_IS_KANITI_OTOMATIK_KESFI.md

# r356 — Yayın Merkezi delta iş kanıtı keşfi

## Yapılan değişiklikler

- `contract_delta_job_discovery.py`: Seçili uygulama için yalnızca tamamlanmış `DELTA_ONLY` kuyruğunu ve eşleşen devir makbuzlarını salt okunur denetler. Donmuş iş sözleşmesi, makbuz eşleşmesi, çıktı rolleri, aşama kayıtları ve güncel dosya SHA-256 kontrol edilir. Eksik, değiştirilmiş veya yanlış uygulamaya ait işler listelenmez.
- `contract_delta_draft_dialog.py`: Paylaşılan kuyruğun varsayılan konumu doldurulur. Makbuz klasörü seçildikten sonra **Tamamlanan Delta İşlerini Bul** düğmesi uygun işleri listeler. Çoklu adaylar otomatik seçilmez. Kullanıcı aday seçtiğinde yalnızca `job-id` doldurulur; mevcut kriptografik ön inceleme ve GitHub taslak açık onayı değişmeden kalır.
- `tests/test_r356_delta_job_discovery.py`: Tamamlanmış iş, yanlış uygulama, eksik makbuz, değiştirilmiş makbuz, değiştirilmiş dosya, bozulmuş donmuş sözleşme ve GUI seçim güvenliği testleri.

## Bilinçli güvenlik sınırları

- Bu keşif **kripto imza doğrulaması değildir**; yalnızca yerel kuyruk ve dosya özeti tutarlılığını sağlar. Taslak ön incelemesi hâlâ Ed25519, kayıtlı güven profili, imzalı güncelleyici yeteneği, kurulu güncelleyici ve depo kimliğini bağımsız doğrular.
- Makbuz klasörü ve kriptografik kanıtlar henüz kullanıcı tarafından seçilir; güvenilir anahtar veya kanıt yolunu tahmin edip otomatik güven kaynağı oluşturmaz.
- GitHub taslak oluşturma ayrı açık onayla; gerçek yayın ayrı açık son onayla gerçekleştirilir.
- Genel Windows yama EXE üreticisi, `FULL_PLUS_PATCH` uçtan uca tamamlanması, gerçek Windows/PySide6 ve canlı GitHub kabul testleri hâlâ eksik.

## Testler

Seçilmiş testler: **167 passed, 2 skipped** (Linux başsız; gerçek Windows 11 / Qt kabul testi yürütülmedi).

---

## R357_SOZLESMELI_MAKBUZ_KONUMU_OTOMATIK_ESLESTIRME.md

# r357 — Sözleşmeli makbuz konumunun otomatik eşleştirilmesi

- Yeni `contract_delta` işleri oluşturulurken doğrulanmış **devir makbuzu klasörü** kuyruk kaydına da yazılır (`receipt_directory`). Bu yalnızca sözleşmeli kuyruk işleri için mümkündür.
- Kuyruk yürütücüsü, kayıtlı klasörden farklı bir klasöre makbuz yazmayı reddeder. Böylece üretim ile sonradan keşif aynı konumu kullanır.
- Yayın Merkezi'nin delta taslak ekranı, seçili uygulamanın tamamlanmış işlerini kayıtlı makbuz yolundan otomatik arar. Birden fazla iş varsa kullanıcı açıkça birini seçer; seçim makbuz klasörü ve iş kimliği alanlarını doldurur.
- r356 ve öncesindeki, klasör bilgisi bulunmayan eski işler için kullanıcının makbuz klasörünü belirtmesi gerekir. Kayıtlı yolla çelişen elle giriş sessizce kabul edilmez.
- **Güvenlik:** Klasör yolu güven kaynağı değildir. Keşif hâlâ sabit iş sözleşmesini, makbuzu ve dosya SHA-256 özetlerini doğrular. GitHub taslak ön incelemesi Ed25519, önceden kayıtlı güven profili, kurulu güncelleyici ve repo kimliğini bağımsız doğrulamaya devam eder. Taslak ve son yayın için ayrı açık onay gerekir.
- Gerçek Windows yama EXE üreticisi, `FULL_PLUS_PATCH` uçtan uca akışı, tüm Qt/Windows testleri ve canlı GitHub kabul işlemi bu revizyonda tamamlanmadı.

## Doğrulama

- `214 passed, 2 skipped` — seçilmiş r343–r357 ve güvenli güncelleme regresyonları, Linux başsız ortam.
- Gerçek Windows 11 / PySide6 görsel ve kurulum testleri çalıştırılmadı.

---

## R358_WINDOWS_YAMA_EXE_URETIM_SOZLESMESI.md

# r358 — Windows Yama EXE üretim sözleşmesi

Bu sürüm r357 kaynaklarından devam eder. Genel derleyici için beş sözleşme korunur.

## Eklenenler

- `delivery_patch_exe_builder.py`: imzalı schema-2 delta ZIP/manifest/imzasını ve kayıtlı `installed-transactional-v1` yeteneğini tekrar doğrular; Windows'ta PyInstaller `--onefile` kullanarak yama EXE oluşturmayı tanımlar. Üretici **özel Ed25519 anahtarını EXE içine koymaz**.
- Üretimden sonra yama EXE'sine zorunlu Authenticode imzası atılır ve kayıtlı sertifika parmak izi ile Windows doğrulaması istenir. Ardından EXE'nin SHA-256, sürüm, uygulama kimliği, delta manifest özeti ve kurulu güncelleyici özeti içeren ayrı bir JSON manifesti Ed25519 ile imzalanır. Çıktı rolleri: `patch-exe`, `patch-manifest`, `patch-signature`.
- `delivery_patch_exe_runtime.py`: paketli imzalı delta/kapasite kayıtlarını **salt okunur** doğrulayan çalıştırıcı. Desteklenen tek çalıştırma seçeneği `--self-check`; kurulu uygulamada değişiklik yapmaz.
- `contract_workflow_executor.verified_patch_exe_adapters`: dondurulmuş `PATCH_EXE_ONLY` / `FULL_PLUS_PATCH_EXE` iş sözleşmesinin doğru çıktıları için üretici/yeniden doğrulayıcı bağdaştırıcısı.
- `contract_execution_router.run_verified_delivery`: bağımsız patch üretici girdileri enjekte edilebilir; varsayılan boş olduğu için eski işler değişmez.
- `tools/build_signed_patch_exe.py`: Windows komut satırı giriş noktası; ayrı GitHub veya otomatik yayın yolu oluşturmaz.

## Açık sınırlar (özellikle önemli)

1. **Windows gerçek EXE üretilip çalıştırılmadı**: bu ortam Linux ve PyInstaller/Authenticode zinciri mevcut değil. Testlerde sahte PE ve sahte sertifika doğrulayıcı yalnızca üretim sözleşmesini denetler, üretim başarısı kanıtı değildir.
2. **Yama EXE henüz yükleme yapmaz.** EXE'nin son kullanıcı yükleme komutu fail-closed kapalıdır. Kurulu güncelleyiciyle güvenilir iletişim protokolü, uygulama kapanış/sağlık onayı, Windows yetkileri ve rollback için canlı test yapılmalıdır. Bu sebeple `installation_enabled: false` imzalı patch manifestinde sabittir.
3. **Yama EXE uygunluk kapısı** tüm uygulamalar için otomatik açılmaz; `verified_delivery_capabilities` hâlâ `patch_exe: false` üretir. Yalnızca ilgili güncelleyicinin imzalı, test edilmiş Windows protokolüyle çalıştığı doğrulanınca kapı açılmalıdır.
4. `FULL_PLUS_PATCH` sözleşmesinin gerçek üretimi ve Windows GUI girişleri tamamlanmış değildir. GitHub yayın izni verilmez.
5. Python kodu, DLL/EXE değişiklikleri ve dosya silme/ekleme genel resource delta sözleşmesinde engellenmeye devam eder.

## Test planı

`python -m pytest -q tests/test_r358_signed_patch_exe.py`

Canlı Windows kabulü için ayrı ortamda gerçek Authenticode sertifikası, PyInstaller, uygulama kimliği/pinned trust, önceki/yeni kurulum görüntüsü ve imzalı yetenek belgesi gerekir. Testler: doğru/bozuk imza; yanlış updater; farklı sürüm; çalışan EXE; UAC/Program Files; yarıda kesinti; sağlık onayı, geri alma, temizlik; yayın taslak yüklemesi ve son yayın için iki ayrı onay.

---

## R359_TAM_SETUP_DELTA_BIRLESIK_IS_VE_KABUL_SINIRLARI.md

# r359 — Gerçek imzalı Tam Setup + Delta iş yürütümü

## Kodlananlar

- `verified_full_setup_adapter.py`: Eski gerçek tam Setup üreticisinin ürettiği **üç dosyayı** (Setup EXE, Ed25519 imzalı JSON, .sig) güvenilir ve önceden kaydedilmiş açık anahtarla tekrar doğrular. Uygulama kimliği, hedef sürüm, etiket, EXE adı, dosya boyutu ve SHA-256 eşleşmeden kabul etmez. Yeni bir imza/anahtar üretmez.
- `contract_execution_router.py`: `signed_full_setup` bağlayıcısını ortak kuyruğa ekler. Tek işte `full` + `delta` üreticileri kullanılabilir, ikisinin doğrulayıcısı da zorunludur. İki ayrı full bağlayıcısının çakışması reddedilir.
- `tests/test_r359_full_plus_signed_delta.py`: Gerçek Ed25519 imzalarıyla `FULL_PLUS_PATCH` işinin altı dosya rolünü ve kuyruğa devir makbuzunu doğrular; bozuk imza, değişen EXE, yanlış uygulama ve eksik üretici durumlarında başarısızlığı sınar.

## Doğrulama

- Komut: `python -m pytest -q tests/test_r34*.py tests/test_r35*.py tests/test_secure_update_1319.py tests/test_update_manifest_recovery.py`
- Sonuç: **250 passed, 2 skipped**. Bu seçilmiş Python regresyonudur, Windows kabulü değildir.
- Gerçek GitHub yayını, Windows EXE derlemesi, kurulu uygulamaya yama uygulanması ve PowerShell/Authenticode doğrulaması bu ortamda **çalıştırılmadı**.

## Tamamlanmış sayılmayan işler

1. Mevcut GUI tam Setup üreticisinin gerçek imzalı çıktı makbuzunu `signed_full_setup` bağlayıcısına uçtan uca bağlamak; üçüncü taraf uygulama kimliği ile yayın manifestindeki app alanını aynı güvenilir profilden doğrulamak.
2. `PATCH_EXE_ONLY`: Windows üzerinde gerçek PyInstaller PE derlemesi, Authenticode sertifika zinciri ve sabitlenmiş parmak izi, EXE `--self-check` testi; yüklemeyi etkinleştirmeden önce bağımsız kurulu güncelleyici köprüsü için güvenli yetkilendirme.
3. Windows kurulum geri alma: kapatılmış uygulama, güvenli sahneleme, dosya/versiyon kontrolü, yedek, atomik devretme, sağlık onayı, kesinti sonrası kurtarma, hak/ACL/symlink/junction kontrolü; gerçek Windows 11, hem kullanıcı hem yönetici kurulumları üzerinde test.
4. `FULL_PLUS_PATCH_EXE` için gerçek Windows üreticisi ve tüm sözleşme çıktılarının Yayın Merkezi'nde aynı GitHub taslağına aktarılma işlemi.
5. UI uçtan uca testleri; canlı GitHub taslağı/uzak dosya doğrulaması; son yayın için ayrı açık onay.

## Güvenlik kararı

Kabul testleri olmadığı için EXE yama kurma komutu **kapalı kalır**. `--self-check` dışındaki çağrılar reddedilir. Test maketindeki imzalı `MZ` dosyası gerçek Windows Setup kabulü değildir. Üretilmiş sözleşme makbuzu `publishable=false` taşır; yayınlama yetkisi vermez.

---

## R360_ACILIS_KAPANIS_COKLU_TEKNOLOJI_DUZELTMELERI.md

# PackPilot r360 — Açılış, kapanış ve çok teknolojili kaynak iş akışı

## Kaynak değişiklikleri

1. `output_paths.startup_output_root`: yalnızca masaüstü UI kurulumu için silinmiş veya okunamayan çıktı tercihlerinde güvenli varsayılanı kullanır. **Gerçek paket oluşturma** `configured_output_root` ile katı şekilde doğrulanır; bozuk/symlink tercihi üretim izni oluşturmaz. Klasör açılışta yaratılmaz.
2. `package_customization_panel`, `expert_stage_layout`, `generic_package_page`: başlangıç panelinde silinmiş çıktı klasörünün zorunlu kabul edilmesi kaldırıldı. Eski kayıtlardaki silinmiş yol artık düzenlenebilir. Kullanıcı gerektiğinde yeni dizin seçebilir.
3. `release_center_panel`: pencere kurulurken arka planda GitHub depo envanterini sorgulayan başlangıç QThread'i başlatılmaz. Kullanıcının yenileme ve oturum açma sonrası açık isteği korunur. Çalışan yazma/kurulum işlerinin kapanış engelleri kaldırılmadı.
4. `expert_profile_actions`: yalnızca birden fazla bağımsız uygulama bileşeni gerçekten belirsiz ise Otomatik, Uzman ve Yayın Merkezi'nde küçük seçim listesi görünür. Normal Python + TypeScript vb. teknoloji çeşitliliği otomatik olarak seçim gerektirmez.
5. `main.py`: Otomatik Mod belirsiz birden çok uygulamada Uzman Modu'na yönlendirmez. Eksik yapılandırma yüzünden zorunlu menü geçişleri kaldırıldı. Kaynaktan hedef sürüm bulunamazsa aynı modda sürüm sorar; geçersiz girdiler reddedilir. GitHub kaynak doğrulaması, commit bağlama ve uzman ilerleme kanıt kapıları yerinde durur.

## Doğrulama

- `python -m compileall -q` değişen Python modüllerinde başarılı.
- r360 ilgili regresyon testleri + önceki sözleşme/derleme/Qt-kapanış mantığı seçilmiş testleri: **168 passed, 1 skipped**.
- Bu ortamda PySide6 kurulu değil; gerçek Qt penceresi açılış/kapanış süresi, Windows kurulu EXE ve GitHub'dan Kapcatch canlı depo testi yapılmadı.
- Kapatma gecikmesi başka bir aktif Qt/GitHub worker ile sürerse tanı koymak için `closeEvent` içindeki `_last_close_blockers` izlenmeli; çalışan gerçek yazma işi aniden sonlandırılmamalı.
- Kapcatch'in kendi kaynak yapısında tek ve doğrulanabilir Windows derleme tarifi yoksa Otomatik Mod güvenli biçimde durur, rastgele komut seçmez. Bu paket uygulamanın özel derleme tarifini icat etmez.
- `test_r360_start_close_multitech_regressions.py` altında deleted-output, malformed preference, symlink, startup remote worker, automatic navigation ve component seçimi regresyonları eklendi.

## Windows kabul adımları

1. Kayıtlı derleme çıktı klasörünü silerek kurulu PackPilot EXE'yi yeniden aç; pencerenin ve Ayarlar/Uzman ekranının açıldığını doğrula.
2. İş başlatmadan PackPilot'ı 5 kez kapat ve gecikmeyi ölç. GitHub depo yenilemesi sırasında ayrıca kapatma davranışını incele.
3. Kapcatch GitHub deposunu Otomatik Mod ile incele; teknolojiler çoklu ise aynı modda kalmalı. Birden fazla bağımsız uygulama varsa hedef seçimi görünüp seçim sonrası tekrar inceleme etkin olmalı.
4. GitHub incelemesini Uzman Kaynak Yönetimi'nde elle iste; gerçek commit geldikten sonra İlerle etkinleşmeli. İnceleme hatalı veya commit yoksa buton güvenli biçimde kapalı kalmalı.
5. Gerçek kurulum, kod imzalama ve geri alma end-to-end testleri henüz yapılmadı.

---

## R361_GITHUB_UYGULAMA_LISTESI_OTOMATIK_ESITLEME.md

# PackPilot r361 — GitHub uygulamalarının Otomatik/Uzman Mod'da görünmesi

## Kök neden

r360, uygulama açılışını yavaşlatmamak ve kapanışta Qt işçilerini beklememek için otomatik GitHub listeleme işçisini kaldırdı. Kayıtlı uygulamalar yerel `projects.json` içinden açılışta yüklense de henüz otomatik eklenmemiş, kullanıcıya ait özel GitHub depoları yalnızca **Uygulamalarım → Yenile** çağrısında kayıt altına alınıyordu. Otomatik ve Uzman menülerinin kanonik uygulama modeli bu kayıtlarla güncellenmeden boş görünebiliyordu.

## r361 düzeltmesi

- `main.py` açılışta önce yerel `projects.json` kayıtlarını gösterir; ilk olay döngüsü sonrasında arka planda depo keşfini başlatır.
- Keşif Qt `QThread` yerine **daemon Python thread** kullanır. Qt pencere kapama engelleyicileri arasında değildir; GitHub API gecikmesi boşta pencerenin kapanmasını engellemez. Sorgularda sonlu zaman aşımı kullanılır.
- Sonuçlar sinyalle **ana Qt iş parçacığına** aktarılır. Kapanış başladıysa uygulanmaz.
- Başarılı sonuç `github_application_registry.sync_discovered` ile yalnızca politikanın izin verdiği **sahibi kullanıcı olan özel depoları** otomatik kaydeder. Kullanıcı tarafından kaydedilen diğer uygulamalar korunur. Ağ/auth hatası listeleri temizlemez.
- Kaydedilen uygulama kümesi değişmişse `RecoveryPanel._sync_host_projects()` çağrılır. Otomatik ve Uzman seçicileri **aynı QComboBox modelini** kullandığından ikisinde de yeni uygulamalar görünür; Yayın Merkezi seçim önbelleği geçersiz kılınır.
- Başka uygulamaya sessiz geçiş yapılmaz; seçilmiş uygulama mümkünse korunur.
- `Uygulamalarım → Yenile` elle yenileme seçeneği değişmeden korunur.
- Bu değişiklik **tüm GitHub depolarının otomatik uygulama kabul edilmesi** anlamına gelmez. Herkese açık veya başkasına ait depolar güvenlik/politika gereği açık kayıt işlemi ister.

## Testler

- `pytest` seçilmiş katalog, sözleşmeli kuyruk ve r360 regresyonlarında **84 passed, 1 skipped**.
- `PySide6` bu ortamda kurulu değildir; gerçek Windows başlangıcı, kapanış süresi ve canlı GitHub hesabı üzerinde test yapılmadı.
- Kaynak zip ve SHA-256 indeksi ayrıca doğrulandı.

---

## R361_KAPCATCH_KAYNAK_ILERI_VE_OTOMATIK_BASLATMA_DUZELTMESI.md

# r361 — Kapcatch GitHub kaynak incelemesi / İlerle / Otomatik başlatma

## Düzeltmeler

1. Güncel kaynak bağlamı ve GitHub commit'iyle başarılı olan kaynak incelemesi, bağımsız bir `Kaynağı incele` tıklaması ya da `_expert_source_check_requested` bayrağı aranmadan kaynak aşaması kanıtı olarak kabul edilir. Bu yalnızca **salt okunur kaynak aşaması** yetkisidir; test/derleme/imzalama/yayın yetkisi vermez.
2. Github inceleme hatası, eksik SHA veya gerçekten belirsiz bağımsız uygulama bileşenleri varsa ilerleme kilidi korunur. Daha önce kaydedilmiş görüntüleme bilgisi kanıt olarak kullanılamaz.
3. Otomatik Mod kaynak ve yapılandırma aşaması başarısız olduğunda bekleyen iş planını sıfırlamaz; eksik giriş noktası/derleme tarifi açıklanır, aynı modda yeniden denenebilir.
4. r361 önceki değişiklikleri korunmuştur: yerel uygulamalar anında listelenir, GitHub özel depo keşfi daemon arka planında ortak kataloğu günceller.

## Doğrulama ve sınırlamalar

- Seçilmiş kaynak, arayüz yönlendirme, birleşik üretim ve sözleşme regresyonları: 233 passed, 1 skipped (Linux/headless).
- Gerçek Kapcatch hesabının özel deposunda kaynak kontrolü, Windows/PySide6 arayüz tıklamaları, gerçek derleme ve kapanış süreleri test edilmedi.
- Gerçekten iki bağımsız uygulama belirsizse seçim zorunludur. Derleme reçetesi bulunamıyorsa güvenli şekilde durur; keyfi derleme komutu uydurulmaz.

---

## R362_EKLENTI_KATALOGU_VE_KAPCATCH_HEDEF_SECIMI.md

# PackPilot r362 — Eklenti ve masaüstü uygulaması ayrımı

## Düzeltilen durumlar

- GitHub depo kataloğundaki **açık `browser-extension`, `chrome-extension`, `webextension` vb. topic** işaretleri eklenti olarak sınıflandırılır; varsayılan Windows uygulaması listesine girmez. Depo adına göre tahmin yapılmaz.
- Önceden otomatik kayıt edilmiş, türü elle değiştirilmemiş projelerde açık GitHub kanıtıyla tür `extension` olarak güncellenebilir. Elle seçilmiş türler korunur.
- Kayıt kimliği aynı olsa bile türü değişen proje ortak Otomatik/Uzman/Yayın kataloğunda yeniden görüntülenir.
- Tek kök Windows derleme tarifinin yönettiği masaüstü + servis + tarayıcı eklentisi, yanlışlıkla birden çok bağımsız Windows uygulaması kabul edilmez.
- Yan eklenti kökünde manifest.json ve ayrı package.json bulunması, masaüstü bileşeni seçiminde ek Windows uygulaması sayılmaz. Gerçek iki bağımsız masaüstü hedefi varsa açık seçim zorunludur.
- Gerekli seçimde Otomatik/Uzman Modu ilgili seçim alanına odağı geçirir; başka moda yönlendirme yoktur.

## Sınırlar

- GitHub topic'i bulunmayan depolar yalnızca ada bakılarak eklenti ilan edilmez; bu depoların türü Uygulamalarım bölümünden elle düzenlenebilir. Yanlış sınıflama riskini azaltmak için belirsiz depolara özel otomatik ek ağ isteği yapılmaz.
- Kaynak profili sınıflaması yalnızca görünüm/ön inceleme içindir; yürütme, imzalama ve yayınlama yetkisi vermez.
- Windows/PySide6 arayüz kabul testi ile gerçek özel Kapcatch deposu üzerinden E2E test bu Linux ortamında yapılmadı.
- Kaynak ZIP'i Windows kurulum EXE'si değildir.

## Testler

Seçilmiş test paketi: 114 başarılı, 1 atlandı, 1 uyarı (aynı ada sahip ZIP örneği test uyarısı).

---

## R363_UZMAN_ASAMA_DURUMU_VE_DOGRULANMIS_IMZA_DUZELTMESI.md

# r363 — Uzman Modu aşama göstergeleri ve doğrulanmış paket imzalama

## Düzeltilen sorunlar

1. Üst aşama çubuğunda yalnız ilk dört dairenin kontrol edilmesi giderildi. Sekiz dairenin tamamı `expert_stage_gate.evidence` üzerinden kaynak, sürüm ve GitHub commit bağlamına bağlı doğrulanmış kanıtı kullanır. Sadece bir aşamanın ziyaret edilmiş olması başarı sayılmaz.
2. Gerçek genel derleme tamamlanınca doğrulanan `FINAL_OUTPUT_VERIFIED` makbuzu, seçili kaynak ve sürüme bağlanarak saklanır. Yeni derleme girişimi eski kanıtı geçersiz kılar.
3. Uzman Modu'nun ana `Paketi İmzala` komutu artık rastgele dosya seçtirmek yerine **yalnızca son doğrulanmış derleme çıktısını** bulur ve başlamadan önce receipt+SHA-256 değerlerini yeniden doğrular. Stale kaynak, sürüm veya commit reddedilir.
4. Yeni anahtar yoksa imzalama düğmesi, doğrulanmış paket varsa kapalı kalmaz; açık kullanıcı onayıyla uygulamaya özel anahtar oluşturulabilir. Anahtar oluşturmak kendi başına mevcut kurulumların yeni anahtara güvendiği anlamına gelmez.
5. İmzalama CLI'si paket özetini sabitleyip ayrık imza kanıtı üretir. İş tamamlandığında GUI, kaynak/versiyon, kayıtlı anahtar parmak izi, imza dosyası ve Ed25519 doğrulamasıyla bunu yeniden denetler. Sahte/eksik kanıt veya değişmiş paket başarılı sayılmaz.

## Güven sınırları

Yerel ayrık `.sig` imzası, Windows Authenticode veya güncelleyici tarafından güvenilen imzalı yayın manifesti yerine geçmez. Bu revizyon GitHub taslağı/yayın açmaz. Gerçek Windows PySide6 ve kurulum kabul testleri çalıştırılmadı. Geniş bütün test paketi yerine seçilmiş regresyonlar çalıştırıldı.

## Testler

`115 passed, 1 skipped` — r363 doğrulanmış imza/aşama durumu ve seçilmiş r144/r350–r362 regresyonları.

---

## R364_KAPCATCH_GECIS_VE_EKLENTI_KATALOG_DUZELTMELERI.md

# r364 — Kapcatch kaynak incelemesinden sonra ilerleme ve GitHub eklenti kataloğu

## Kapcatch kaynak inceleme / Uzman Modu
- Kaynakta çoklu `pyproject.toml`, `package.json` veya FastAPI/web/engine/eklenti olması tek başına birden fazla Windows uygulaması sayılmıyor.
- Kök Windows derleme tarifi veya kanıtlı Python masaüstü girişi, proje bileşenlerini tek paketleme hedefi olarak gösteriyor. Bu **yalnızca görüntüleme/kaynak geçiş sınıflandırmasıdır**, doğrulanmış derleme tarifi veya güvenlik onayı değildir.
- Bağımsız `apps/` kardeşleri ya da iki ayrı masaüstü başlatıcısı gerçekten bulunduğunda kullanıcı seçimi hâlâ gerekiyor.
- Gerçek bir belirsizlik varsa kaynak inceleme uyarısı, tarife ilişkin başka bir uyarıyla gizlenmiyor.
- Güncel ve başarılı GitHub incelemesiyle commit kanıtı mevcutsa kaynak aşamasına ilerleme için engel oluşturan yanlış çoklu-bileşen işareti oluşmuyor. Komit hatası, eskimiş kaynak, gerçek belirsizlik durumu güvenle reddediliyor.

## Eklenti kataloğu
- GitHub konularıyla etiketlenmemiş, ancak kökünde geçerli MV2/MV3 `manifest.json` olan ayrı eklenti depoları salt okunur API kontrolüyle keşfediliyor.
- Kapcatch gibi masaüstü depolarının içindeki `extension/manifest.json`, depo türünü eklentiye çevirmiyor.
- Kullanıcının sahip olduğu herkese açık eklenti depoları eklenti listesine eklenebiliyor; normal açık Windows depolarının otomatik eklenme davranışı genişletilmiyor.
- Eski katalogdaki otomatik olarak yanlış Windows türüne alınmış depo kayıtları doğrulanmış kaynak işaretine göre yeniden sınıflandırılıyor. Açıkça özelleştirilmiş tür korunuyor.

## Test ve sınırlar
`115 passed, 1 skipped` — seçilmiş kaynak/aşama, katalog, sözleşme/yayın güvenliği regresyonları.
PySide6 mevcut olmadığı için gerçek Windows grafik arayüzü testi yapılmadı. Gerçek Kapcatch özel GitHub deposu kaynak dosyalarına erişim olmadığından, tam depo envanteri ve gerçek derleme test edilmedi. Sadece sentetik Kapcatch-benzeri kaynak senaryoları ve kaynak düzeyi değişiklikler doğrulandı. Hiçbir GitHub taslağı/yayın oluşturulmadı.

---

## R366_DERIN_BRANDING_SIMGE_KESFI.md

# r366 — Derin kaynak ağacı ve branding simgesi keşfi

- Bilinen birkaç assets/resources klasörüyle sınırlı simge seçimi kaldırıldı. Güvenli kaynak ağacının her derinliğinde `.ico` ve ürün görseli adayları inceleniyor; `branding`, `brand`, `artwork`, `icons` gibi klasörlerde özgün dosya adları da kabul ediliyor.
- Windows EXE/kurulum bildiriminde açıkça tanımlanan simge genel adaylardan öncelikli.
- Tarayıcı eklentileri, bağımlılıklar, test/örnek klasörleri ve faviconlar uygulama simgesi olarak alınmıyor. Eşdeğer farklı adaylarda keyfi seçim yapılmıyor.
- Klasör bağlantıları takip edilmiyor, güvenli yol ve kaynak bileşeni kontrolü korunuyor.
- Kapcatch kaynağında kesin simge konumu çevrim içi doğrulanmadı. `branding/Kapcatch.png` ve daha derin Windows `.ico` senaryoları örnek testlerle kapsandı.
- Seçilmiş 95 Python testi başarılı. Gerçek Windows arayüz/EXE kabul testi yapılmadı.

---

## R367_DINAMIK_ASAMA_GUNLUGU_KOMPAKT_DURUM.md

# r367 — Aşama günlüğü ve kompakt durum düzeltmeleri

- Uzman Modu sekiz aşama için ayrı alt adım başlıkları ve geçici durum kaydı (kaynak/commit/sürüm bağı).
- İlk yayın / güncelleme seçim penceresinde bekleyen seçim ve sonrasında tamamlanan karar günlük kaydına bağlanır.
- İmza anahtarı varsa gereksiz anahtar hazırlama satırı gizlenir; yoksa anahtar tanımlama işlemi beklemede gösterilir.
- Alt durumlar bekliyor, çalışıyor, işlem bekleniyor, tamamlandı, başarısız, durduruldu ve atlandı olarak ayrılır.
- Tek işlem tamamlandığında sonuç rozeti 'Tamamlandı' olarak gösterilir; daha önce uzun olan bölüm adı sonuç rozetinden kaldırıldı, en fazla 160 px genişlik ve 26 px yükseklik uygulanır.
- Açık günlük 118 px görünür alanda kalır; satırlar büyümek yerine kaydırılır.

## Güvenlik ve sınırlar

Günlük olayları kriptografik kanıt yerine geçmez. Başarılı veya yayımlanabilir sürüm için gerçek derleme, test, imza ve GitHub kanıtı gereklidir.

Alt adım gösterimi sürümün bir bölümü için bağlandı; farklı ekranlardaki bütün diyalogların canlı olay akışına dönüştürülmesi, birden fazla işlem için kalıcı devam/atlama makbuzları ve gerçek Windows/Qt kabul testleri henüz tam değildir. Bir aşamanın tekrar çalışmasını engelleyen kalıcı iş önbelleği tamamlanmış olarak değerlendirilmemelidir.

## Testler

Seçilmiş günlük ve aşama testleri: 71 geçti. Windows/PySide6 testi çalıştırılmadı.

---

## R368_DINAMIK_ALT_ISLEM_GUNLUGU_VE_KAYNAK_ANALIZI.md

# r368 — Dinamik alt işlem günlüğü ve Kaynak Analizi yerleşimi

## Yapılan kaynak değişiklikleri

1. `source_intelligence_detail.py`: Kaynak Analizi 12 bilgi kartı ve seçilmiş kanıt açıklaması aynı sınırlı `QScrollArea` içine alındı. Genişleyen açıklama kartları/ana işlem düğmelerini örtmez; seçilen bilgi aynı panel içinde kaydırılarak görünür olur. Ayrı pencere açılmaz.
2. `workflow_substep_journal.py`: sekiz Uzman Modu aşaması ayrı faaliyetleri ve geçerli durumları korur. `Bekliyor`, `Çalışıyor`, `İşlem bekleniyor`, `Tamamlandı`, `Atlandı`, `Başarısız`, `Durduruldu` desteklenir. Kaynakta zorunlu olmayan bileşen seçimi doğrulama sonrası `Atlandı` olur. Başka kaynağa/commit'e/sürüme geçiş önceki yeşil durumları temizler.
3. İmza: güvenilir anahtar önceden mevcutsa key hazırlama adımı görünmez. İmzalama ve doğrulama gerçek backend satırlarına göre ilerler. Sırf `SIGNING_STAGE=verified` satırından imza onayı üretilmez, `UZMAN_IMZA_DOGRULANDI=` kanıtı gerekir.
4. Yayın: İlk yayın/güncelleme seçimi ve nihai yayın onayı ayrı `İşlem bekleniyor` durumlarında kalır, kullanıcı işlemi aynı satırın durumunu günceller. Açık yayın onayı bypass edilmez.
5. `worker_event_handlers.py`: gerçek test, derleme, paket ve imza olayları bellekteki alt adım günlüğüne aktarılır ve Qt olay döngüsü üzerinden durum ekranı güncellenir. Kullanıcı yalnızca aşama sayfasını ziyaret etti diye başarı gösterilmez.
6. `tests/test_r368_dynamic_stage_journal_and_inline_layout.py` yeni 7 regresyon testi; r217 kaynak panel testi yeni yapıya uyarlandı.

## Testler
- 77 selected headless tests PASSED.
- `python -m py_compile` ilgili kaynaklarda başarılı.
- Eski `test_operation_journal_setup_phase12.py` r367 kaynak ZIP'inde de başarısızdır: sabitlenmiş tarihsel AST karması değişmiş, r368 bu modüle dokunmaz. Bu tarihsel test, r368 testlerine dahil edilmemiştir.

## Sınırlar
- Ortamda PySide6/Windows bulunmadığından gerçek ekran hizası, Windows kapanışı ve canlı derleme GUI testi çalıştırılamadı.
- Her Otomatik Mod olayı veya her yayın penceresi henüz sekiz aşamalı günlüğe tam olarak bağlanmış değildir.
- Görsel `Atlandı` kaydı gerçek işleri tekrar koşturmamak için yeterli değildir; kalıcı, şifreli/doğrulanmış iş kanıtı ve yürütücü tarafında yeniden kullanım kontrolü gerekir. Bu sürüm bunları tamamladığını iddia etmez.
- Dosya/durum göstergeleri kriptografik iş kanıtı değildir, mevcut imza/onay kapıları korunur.

---

## R369_KAYNAK_TURUNE_GORE_GUNLUK_VE_TEST_YENIDEN_KULLANIMI.md

# r369 — Kaynak türüne bağlı alt işlem günlüğü ve güvenli test tekrarını önleme

## Uygulanan

- `workflow_substep_journal.py`: GitHub depo+commit, yerel klasör+varsa doğrulanmış kaynak makbuzu, sürüm ve bileşen ayrımı. Günlük kimliği bir sunum anahtarıdır; tek başına test/derleme/yayın yetkisi değildir.
- İşçi mesajları, yalnızca o sırada açık sekmeye değil ilgili **sekiz aşamanın** alt işlemlerine dağıtılır. Gerçek `PROJECT_TESTS_REUSED`, `PROJECT_TESTS_DEFERRED`, `BUILD_WORK_STEP`, `FINAL_OUTPUT_VERIFIED`, `PACKAGE_REVIEW_STAGE`, imza ve taslak olaylarının ilgili alt adımları farklı duruma geçer.
- Kaynak kontrolündeki açıklama GitHub için depo/commit, yerel için klasör/ZIP olarak ayrılır.
- Otomatik Mod, test tekrarını **yalnız açık reuse_test tercihiyle**, doğrulanmış başarılı mevcut test kanıtıyla ve GitHub için aynı commit / yerel kaynak için yeniden ölçülen eşleşen içerik parmak iziyle atlayabilir. Eksik veya değişmiş kanıtta test normal yürütülür. Ertelenmiş Windows testleri atlama hakkı vermez.
- `worker_event_handlers.py`: diğer sekmelerin gerçekleşmiş alt işlem olayları, aktif sekme dışındaki deftere de yazılır. Son yayın onayı verilmez/otomatize edilmez.
- Yeni `tests/test_r369_source_aware_journal.py` testleri eklendi; önceki bir statik entegrasyon testi yeni olay dağıtıcısına uyarlandı.

## Bilerek yapılmayan / eksik kalan

- **Sekiz aşama için kalıcı, doğrulanmış iş makbuzuyla bütün işlem tekrarlarını önleme** tamamlanmadı. Önceki aşamaya girmenin kendisi işlemi tekrar başlatmaz; ancak uygulama yeniden başladığında güvenli yeniden kullanım için gerçek backend kanıtları ayrıca doğrulanmalı.
- Bütün Otomatik Mod ve Github/Yerel kullanıcı kararı pencereleri canlı olay sistemine bağlanmadı. Özellikle kaynak ön inceleme ve nihai GitHub yayını GUI üzerinde kabul testi bekliyor.
- Bu Linux test ortamında PySide6/Windows Installer/Authenticode gerçek kabul testleri yürütülemedi; Github'a taslak veya yayın gönderilmedi.
- Kayıtlı günlük verisi **asla** kriptografik makbuz veya imzalama/yayın onayı yerine kullanılmamalıdır.

## Test

- Seçilmiş headless sözleşme, test tekrar kullanımı, alt işlem günlüğü ve güvenlik regresyonları: **163 passed, 1 skipped**.
- Qt kullanan iki eski test, bu ortamda `PySide6` bulunmadığından çalıştırılamadı; 163 sayısına dahil değiller.
- Kaynak ZIP ve dosya SHA-256 indeksinin bütünlüğü ayrıca doğrulandı.

---

## R370_KALICI_ASAMA_GUNLUGU_VE_KAYNAK_KIMLIGI.md

# r370 — Kalıcı, kaynak kimliğine bağlı aşama günlüğü

## Uygulanan

- `workflow_substep_journal.py`: 1–8 Uzman Modu alt işlem durumları için şemalı, boyutu sınırlı ve atomik JSON sunum geçmişi.
- GitHub geçmişi yalnızca SHA-1/SHA-256 biçiminde sabitlenmiş commit kimliğiyle kaydedilir; yerel geçmiş yalnızca içerik-bağlı yerel kaynak makbuzu kimliğiyle kaydedilir. Kaynak, bileşen veya hedef sürüm değiştiğinde eski günlük yeni işe uygulanmaz.
- Etkin/yarım kalan işlem, yeniden açılışta yanlış şekilde 'Çalışıyor' veya 'Tamamlandı' gösterilmez; eski 'Çalışıyor' durumu 'Durduruldu' olur.
- Bir önceki oturumdan tamamlanmış durumlar geçmiş bilgisi olarak etiketlenir. Günlük JSON kaydı **asla** imzalı çıktı makbuzu, test geçişi, derleme onayı veya GitHub yayın yetkisi değildir.
- `worker_event_handlers.py`: işçiden gelen tanınmış aşama olayları hafızadaki günlük ile beraber diske de yazılır.
- `display_expert_substeps`: kaynağa bağlı günlük ilk kez açıldığında geçmiş görüntüleme durumlarını geri getirir; geçerli aşama kanıtı yine ilgili güvenli kapıdan okunur.
- Yayın türü seçimi değişiklikleri, günlükte bekleme/tamamlanma durumuyla kalıcı kaydedilir; açık son yayın onayı sağlanmaz.
- Eski veya bozuk JSON, kimlik uyuşmazlığı, beklenmeyen alt işlem, sembolik bağ ve boyut sınırı güvensizce kabul edilmez.

## Doğrulama

- `79 passed, 1 skipped` (seçilmiş headless kaynak, alt günlük, test, imza ve katalog regresyonları).
- Gerçek Windows/PySide6 görsel ve son kullanıcı kabul testleri bu ortamda yapılamadı.

## Hâlâ tamamlanmayanlar

- Sekiz aşamanın **tamamında** gerçek backend işini yeniden yürütmeyi önleyen, çıktı ve imzayı yeniden doğrulayan yürütme planlayıcısı henüz tamamlanmadı. Bu sürümde kalıcı **sunum geçmişi** vardır; sunum geçmişi üzerinden işlem atlanmaz.
- Otomatik Mod'un her onay penceresi ve diğer iş giriş yolları henüz aynı kalıcı deftere bütünüyle bağlı değil.
- Gerçek GitHub'a yayın yapılmadı; gerçek Windows setup/yama kurulum ve geri alma kabul testleri çalıştırılmadı.

---

## R371_OTOMATIK_MOD_AKTIF_ASAMA_BES_SATIR_GUNLUK.md

# r371 — Otomatik Mod: aktif aşama ve en fazla beş alt işlem

## Yapılanlar

- Otomatik Mod, Uzman Modu ile aynı sekiz rota ve alt işlem şemasını (`workflow_substep_journal.py`) kullanıyor.
- Genel iş planı listesinin yerine mevcut aşamanın canlı alt işlem görünümü geliyor; başlık `1/8 Kaynak` ... `8/8 Yayın` olarak değişiyor.
- Gösterilen alt işlem sayısı en fazla beş. Yeni ana aşamaya geçildiğinde eski ana aşamanın satırları aktif panelde birikmiyor; ham ve önceki otomatik işlem günlüğü ayrıntılarda korunuyor.
- Başarılı, başarısız, bekleyen ve çalışan durumlar yalnızca gerçek işçi olayından yansıtılıyor. Bu görünüm hiçbir güvenlik makbuzu veya yayın onayı oluşturmaz.
- GitHub taraması için commit/depo, yerel kaynak için klasör/içerik açıklaması farklı gösteriliyor.
- İşçi başlatılırken canlı görünüm sıfırlanıyor; önceki işin geçici başarı durumu yeni işe taşınmıyor.
- Kullanıcı kararını bekleyen yayın alt adımları sırf görünür oldu diye tamamlanmıyor.

## Sınırlar

- Bu, 8 aşamayı aynı anda listeleyen bir kronoloji değil; her an tek aşamanın en fazla 5 işlemini gösteren canlı penceredir.
- Alt işlemler `workflow_substep_journal.py` tarafından tanınan olaylara bağlıdır; tüm işçilerin daha ayrıntılı olay üretmesi henüz garanti değil.
- Tamamlanmış derleme/testleri otomatik atlama ve Windows/PySide6 gerçek görünüm kabul testi bu revizyonda yapılmadı.

## Testler

Seçilmiş günlük, otomatik zincir, önceki yayın ve kaynak kimliği regresyonlarında 61 test geçti.

---

## R372_ORTAK_ASAMA_DEFTERI_VE_ONAY_AKISI.md

# r372 — Otomatik/Uzman ortak aşama defteri, yayın onayı ve canlı olaylar

## Yapılanlar
- Otomatik Mod'un her test/derleme/yayın alt komutunda sıfırladığı `SubstepLedger` yerine kaynak, bileşen, sürüm ve doğrulanmış kimlik bağlamında ortak defter kullanıldı (`automatic_stage_session.py`).
- Sekiz aşamanın işçi olayları artık Otomatik Mod'da tek deftere bir kez işleniyor; son beş görünür satır ilkesi korundu, geçmiş aşamalar sonraki işlemde kaybolmuyor.
- GitHub commit ve yerel kaynak içerik makbuzları farklı kimlikle izleniyor. Kaynak veya sürüm değiştiğinde yeni işin görünümüne eski olaylar taşınmıyor.
- Kayda geçirilen geçmiş SADECE sunum içindir. Hiçbir `Tamamlandı` durumu derleme/test/üretim/imza/yayın atlama yetkisi vermiyor.
- Yayın türü (`mode`) ile nihai yayın onayı (`approval`) ayrı günlük satırlarına bağlandı; onay istenirse `İşlem bekleniyor`, kullanıcı onay verirse yalnızca ilgili alt satır `Tamamlandı` olur.
- Açık onay gerektiren satırlar otomatik görünümde henüz seçim yapılmadıysa `İşlem bekleniyor` gösteriliyor.
- Başarısız, iptal edilmiş veya kanıtsız sona eren işlerde `Çalışıyor` durumu sonsuza kadar açık bırakılmıyor. Kanıtsız başarılı çıkış kendi başına aşama başarısı değildir.
- Tekrarlı worker heartbeat mesajları aynı veriyi yeniden diske yazmıyor veya arayüzü yeniden çizdirmiyor.

## Testler
- Seçilmiş r358–r372 başlatma, Kapcatch, kaynak ayrımı, durum, imza ve sözleşme regresyonları: 108 geçti, 1 atlandı.
- r351–r355 ek sözleşme/yayın testleri önceki turda: 63 geçti.
- Python compileall ilgili modüller için başarılı.
- Linux ortamında gerçek Windows/PySide6 ekran, EXE, Authenticode ve GitHub yayını testi YAPILMADI.

## Açık / sınırlandırılmış işler
- Sekiz aşamanın TÜM dış araçlarının yapılandırılmış canlı event üretmesi henüz doğrulanmadı.
- Doğrulanmış kalıcı iş/çıktı makbuzları kullanılarak tüm aşamaların yürütmede tekrar çalıştırılmaması tamamlanmadı; yalnızca mevcut güvenli test yeniden kullanımı geçerli.
- Windows 11 GUI ve gerçek kurulum/geri alma uçtan uca testleri yapılmadan son kullanıcı kabulü verilemez.
- Gerçek GitHub deposuna taslak/publish yüklenmedi.

---

## R373_DOGRULANMIS_YEREL_MAKBUZ_ILK_ADIM.md

# r373 — Doğrulanmış yerel üretim makbuzu (ilk adım)

## Kaynak
r372 tam kaynak ZIP temel alınmıştır. Bu paket son kullanıcı Windows kabul sürümü değildir.

## Gerçek değişiklik
- Yeni `verified_workflow_reuse.py` yardımcı modülü, yalnızca **sözleşmeli yerel üretim** için opt-in yeniden kullanım sunar.
- Kaynak ağacı/commit için **bağımsız biçimde doğrulanmış** 64 haneli SHA-256 kimliğinin çağıran tarafından geçirilmesini zorunlu tutar. Sıradan kullanıcı metni veya sadece UI durumu bu kanıt yerine geçmez.
- Kayıt donmuş iş sözleşmesine, kaynak kimliğine, gerçek dosyaların yoluna/boyutuna/SHA-256 özetine ve mevcut sözleşme sonuç biçimine bağlıdır.
- Her kullanım öncesi gerçek dosyalar tekrar hash'lenir; her çıktı ailesi güvenilir doğrulayıcıdan **yeniden** geçer ve ardından hash'ler tekrar kontrol edilir.
- Kayıt geçersiz, kaynak farklı veya dosya değişmişse iş tekrar üretilir; asla kontrolsüz şekilde atlanmaz.
- Makbuz atomik yazılır. Sembolik bağlantı, bozuk şema, aşırı büyük kayıt ve değişmiş iş sözleşmesi reddedilir.
- Bu katman yayın onayı, imzalama yetkisi veya uzaktan yayın vermez. `publishable=False` aynen korunur.

## Kapsam ve eksikler
- Bu modül **hazır bir entegrasyon noktasıdır**; Otomatik/Uzman modlarının tüm aşamaları henüz bu katmandan yürütülmüyor.
- Üretim kaynak SHA-256 hesaplama/doğrulama akışı, çağıran uygulama tarafında ayrıca bağlanmalıdır.
- Sekiz aşamanın tüm dış araçlarının canlı alt işlem olayları bu sürümde tamamlanmadı.
- Windows 11 gerçek PySide6, Setup, Authenticode, geri alma ve uzaktan GitHub kabul testleri yapılmadı.

## Test kanıtı
- `tests/test_r373_verified_workflow_reuse.py` — yeni pozitif/negatif testler.
- Seçili r350–r357, r370–r373 sözleşme ve aşama regresyonları: **104 passed** (Linux/Python ortamı).
- Bu bir **kısmi r373 geliştirme kaynağıdır**, nihai/üretime hazır sürüm değildir.

---

## R374_SOZLESMELI_CANLI_OLAY_KOPRUSU.md

# r374 — Sözleşmeli üretimde canlı olay köprüsü

## Kaynak
r373 geliştirme kaynağı üzerine uygulanmıştır. Nihai Windows 11 kabul sürümü **değildir**.

## Kod değişiklikleri
- `contract_workflow_executor.py`: her üretim ailesi için üretici çağrılmadan önce `producing/running`, doğrulayıcıdan önce `verifying/running` geçici olayları iletir. Gerçek sonuçlar `produce/success`, `cryptographic-verification/success` ve hata durumunda `failed/failed` olarak aynen korunur. Geçici olaylar güvenlik makbuzuna eklenmez.
- `contract_queue_bridge.py`: isteğe bağlı `on_stage` işlevi donmuş sözleşmenin gerçek yürütmesine aktarılır.
- `contract_execution_router.py`: yüksek seviyeli `run_verified_delivery` çağrısına aynı isteğe bağlı olay aktarımı eklenir.
- `workflow_substep_journal.py`: `observe_contract_stage_event` yalnızca doğrulanmış sözleşmeli üretim yürütücüsünden gelen olayları gösterim amaçlı derleme alt adımlarına aktarır; imzalama/yayın için yetki veya başarı üretmez.
- `verified_workflow_reuse.py`: makbuz yolundaki bütün atalar için bağlantı / Windows junction kontrolü `no_links` ile uygulanır.

## Testler
- Yeni `tests/test_r374_contract_live_events.py` (başarı sıralaması, başarısız doğrulayıcı, sahte olay).
- Yeni bağlantılı üst klasör reddi testi.
- Linux/Python üzerinde seçili r350–r357 ve r370–r374 regresyonları: **108 passed**.

## Açık işler
- Yeni olay köprüsü çağırana açıktır ama bütün UI işleyicileri, sekiz aşamanın tüm dış araçları ve tüm yürütme yolları henüz bağlanmamıştır.
- Güvenli makbuz yeniden kullanımı bütün aşamalara entegre edilmemiştir; kaynağın bağımsız hash/commit doğrulaması çağıran tarafından sağlanmalıdır.
- Windows 11 PySide6, Setup EXE, Authenticode, kurulum, geri alma ve GitHub uzaktan kabul testleri **yapılmadı**.
- Tam regresyon paketi çalıştırılmadı. `publishable=False` ve açık yayın onayı politikası korunur.

---

## R375_KUYRUK_MAKBUZU_SONRASI_CANLI_TAMAMLANMA.md

# r375 — Kuyruk makbuzu sonrası canlı tamamlanma

## Gerçek değişiklik
- `workflow_substep_journal.py`: `cryptographic-verification` tek çıktı ailesini doğrulasa bile `Tamamlandı` üretmez. `output-receipt` ve `local-handoff` sırasında işlem çalışıyor kalır. Ancak `queue-committed` olayında derleme, çıktılar ve makbuz alanları tamamlanır.
- `contract_queue_bridge.py`: kuyruk devri makbuzu diske yazılıp `queue.advance(..., True)` döndükten **sonra** `queue-committed` canlı olayını gönderir. Görünüm amaçlı geri çağırım istisnası başarılı üretimi geriye dönük başarısız yapamaz.
- `tests/test_r375_atomic_contract_journal.py`: birden fazla çıktı ailesi, ikinci aile doğrulama hatası, sahte aileye bağlı devir, tamamlama ve makbuz yazma başarısızlığı senaryoları.
- `tests/test_r374_contract_live_events.py`: gerçek kuyruk son olayı için beklenti güncellendi.

## Test kanıtı
Seçili Linux/Python regresyonu: 123 passed (r350–r357 ve r369–r375 dosyaları, yazma hatası testi eklenmeden önce). Son kısa test: 8 passed. Windows 11 veya tam regresyon çalıştırılmadı.

## Kesin sınırlar
- Bu r375 yalnızca sözleşmeli kuyruk/yürütücü görüntüleme durumunun tutarlılığını güçlendirir. Sekiz aşamanın tamamı için gerçek dış araç telemetrisi değildir.
- Üretim makbuzlarının sekiz aşamada güvenle atlanması tamamlanmamıştır; değiştirilebilir günlük geçmişi yetki sayılmaz.
- GitHub taslağı, son yayın, imzalama izni, gerçek Windows kurulumu/geri alma **doğrulanmadı**.
- `queue-committed` bir görüntüleme olayıdır; dışarıdan enjekte edilirse güvenlik veya yayın izni üretemez.

---

## R376_GERCEK_ISLEYICI_CANLI_GUNLUK.md

# r376 — Gerçek işleyici durumlarının ortak canlı günlüğe aktarılması

## Yapılan değişiklikler
- `generic_exe.py`: yönetilen ön-derleme ve genel proje test tariflerinin gerçek çalıştırılmasından hemen önce `PROJECT_TESTS_STARTED` olayı yayımlanır. Başarılı yönetilen test çalışmasından sonra `PROJECT_TESTS_PASSED` olayı yayımlanır.
- `next_electron_adapter.py`: Next.js/Electron kaynak test tarifini çalıştırmadan önce gerçek başlangıç olayı yayımlar; doğrulanmış yeniden kullanım yoluna sahte başlangıç eklenmez.
- `workflow_substep_journal.py`: test zaman aşımı, imzalama doğrulama/bitiş/hata ve paket bulma/imza kontrolü olaylarını ayrıştırır. Başarısız işlem yeni bir açık başlangıç olayıyla tekrar çalıştırıldığında önceki terminal görünüm durumlarını temizler. Sadece çalışma tekrarı (heartbeat) başarısızlığı temizlemez.
- `tests/test_r376_real_worker_stage_events.py`: test başarısızlığı, yeniden deneme, imzalama, paket incelemesi ve gerçek üretici olay noktaları için regresyon testleri.

## Kanıt
Seçili Linux/Python regresyonları: **76 passed**. PySide6 Windows GUI, MSI/EXE kurulum, Authenticode, imza anahtar zinciri, geri alma ve GitHub yayın işlemleri çalıştırılmamıştır. Tam test takımı çalıştırılmamıştır.

## Sınırlar
1. Çalışan işleyicilerin tümü (sekiz aşama boyunca her dış komut) halen ayrı ayrı bağlanmış değildir; buradaki olaylar `generic_exe`, `next_electron_adapter` ve mevcut paket/imza işleyicilerinin bazı olgularını kapsar.
2. Günlük verisi gösterim amaçlıdır. Üretimi atlamak veya yayın onayı vermek için kullanılmaz.
3. Mevcut makbuz yeniden kullanımı yalnızca daha önce uygulanmış sözleşmeli yerel üretim kapsamındadır; diğer aşamalara güvenli işlem atlama yetkisi eklenmemiştir.
4. Windows 11 gerçek kabulü tamamlanmadan üretime hazır değildir.

---

## R377_GECERSIZ_MAKBUZ_GUVENLI_YENIDEN_URETIM.md

# r377 — Geçersiz kalıcı makbuzda güvenli yeniden üretim

## Gerçek kod değişikliği
- `verified_workflow_reuse.py`: kaynak kimliği, sözleşme, çıktı rolleri, çıktı yolu, dosya özeti veya güvenilir doğrulayıcı kontrolü başarısız bir önceki makbuz, `ContractExecutionError` ürettiğinde de artık yeniden kullanım yapılmaz. Varsayılan yol yeni üretimin baştan çalıştırılmasıdır.
- Makbuzun **kendi** yolu güvenli değilse (`no_links` kontrolü; symlink/junction), işlem hala erken durdurulur; güvensiz klasöre üretim sonucu yazılmaz.
- `tests/test_r373_verified_workflow_reuse.py`: bozuk şema, güvenilir doğrulayıcı reddi ve makbuzun sembolik bağlantı üzerinden kayıtlı çıktı göstermesi için üç regresyon testi eklendi.

## Kontrol sonucu
Linux/Python seçili sözleşme, yürütücü, kuyruk, günlük ve yeniden kullanım regresyonları: **140 passed**. Kaynağın tüm test takımı ve gerçek Windows 11 GUI/Setup/Authenticode/geri alma kabulü çalıştırılmadı.

## Bilinen sınırlar
- Düzeltme yalnızca isteğe bağlı `execute_or_reuse` sözleşmeli üretim yolundadır. Sekiz aşamanın her dış aracına gerçek zamanlı olay aktarımı ve tüm aşamalarda güvenli atlama henüz bitmiş değildir.
- `source_sha256` çağıran katman tarafından içerik doğrulanmış kaynak kimliğinden sağlanmalıdır. Bu modül tek başına GitHub commit veya yerel ağaç içeriğini hesaplayıp güven kanıtı üretmez.
- Görünüm günlüğü yayın/kurulum/imza izni değildir. Kullanıcı onayı olmadan yayın yetkisi oluşturulmaz.
- Bu paket geliştirme kaynağıdır; Windows üzerinde üretime hazır sürüm olarak kabul edilemez.

---

## R378_KUYRUKTA_DOGRULANMIS_YENIDEN_KULLANIM.md

# r378 — Sözleşmeli kuyrukta isteğe bağlı doğrulanmış yeniden kullanım

## Gerçek kod değişiklikleri
- `contract_queue_bridge.py`: `execute_queued_contract` artık `allow_verified_reuse=False` varsayılanıyla eski yolu korur. Açık izin ve `verified_source_sha256` (64 küçük harfli hex) verilirse `execute_or_reuse` güvenlik kontrolüne geçer.
- Önbellek makbuzu, **donmuş sözleşme özeti + kaynak SHA-256** ile adlandırılır. Yeni kuyruk işi için benzersiz devir makbuzu yine ayrıca oluşturulur; eski devir makbuzu kopyalanmaz.
- İkinci iş, yalnızca eski çıktı SHA-256 doğrulaması, sözleşme eşleşmesi ve güvenilir doğrulayıcılar tekrar geçtiğinde üretimi atlar. Çıktı değiştirilirse yeniden üretir.
- `workflow_substep_journal.py` güvenlik davranışı korunmuştur: tek başına `verified-reuse` bildirimi arayüzde başarı oluşturmaz; yalnızca diske yazılmış kuyruk devrinden sonraki `queue-committed` son başarıdır.
- `tests/test_r378_queue_verified_reuse.py`: kaynak kimliği yokken kuyruk tüketmeme, geçerli makbuz yeniden kullanımı, çıktı değişikliği ve varsayılan eski davranış testleri.

## Çalıştırılan testler
138 seçili sözleşme, makbuz, canlı olay, kuyruk regresyonu başarılı. Linux/Python ortamı. Windows 11 GUI, kurulum, imzalama, geri alma ve tam uygulama kabulü çalıştırılmadı.

## Güvenlik ve kapsam sınırları
- `verified_source_sha256` girdi değeri **bu köprü tarafından hesaplanmaz**. Çağıran taraf gerçek yerel kaynak ağacından veya güvenilir sabitlenmiş GitHub kaynağından bağımsız doğrulayarak sağlamalıdır; yalnızca kullanıcı tarafından girilmiş SHA-256 güvenilir kaynak kanıtı sayılmaz.
- İsteğe bağlı API eklendi, tüm UI akışları otomatik olarak cache kullanmaya geçirilmedi. Gerçek yeniden kullanım yalnızca bu API'yi güvenilir kaynak kanıtıyla çağıran sözleşmeli kuyruk işlerinde geçerlidir.
- İmzalama, kurulum, uzak PR/yayın ve onaylar atlanmaz; bir günlük satırı bu işlemleri yetkilendirmez.
- Sekiz aşamanın bütün dış araçlarının canlı olay kapsamı ve gerçek Windows kabulü hâlâ açıktır.

---

## R379_YEREL_KAYNAK_KIMLIGI_KUYRUK.md

# r379 — Yerel klasör / ZIP kaynağının kuyruk makbuzuna bağlanması

## Değişiklikler
- `verified_source_snapshot.py`: içerik ve göreli dosya yollarına dayalı sınırlı SHA-256; symlink/junction ve özel dosya reddi; tarama sırasında değişiklik, 10.000 dosya ve 1 GB sınırı.
- `contract_queue_bridge.enqueue_contract(..., verified_local_source_root=...)`: yalnızca açıkça talep edilen yerel klasör veya ZIP kaynağı için kaynak özetini **gerçek dosyalardan** hesaplar ve kuyruk işine bağlar. Seçilen `source` yolu farklıysa reddeder. GitHub kaynakları bu yolla yerel kanıt olarak sunulamaz.
- `execute_queued_contract(..., allow_verified_reuse=True)`: kayıtlı kanıt varsa ön kontrolde ve üretim sonrası kaynak tekrar hash'lenir; değişmiş kaynak yürütmeyi ve kalıcı başarı kaydını engeller. İsteğe bağlı; eski doğrudan SHA API'si geriye uyumluluk için duruyor ve çağıranın bağımsız doğrulamasını gerektiriyor.
- `tests/test_r379_queue_local_source_identity.py`: güvenli tekrar kullanım, değişiklikten önce bekleyen işi tüketmeme, yürütme sırasında kaynak değişimi, link reddi, GitHub engeli, ZIP değişikliği ve kaynak yolu uyuşmazlığı.

## Kanıt
237 seçili regresyon geçti; 1 test atlandı. Linux/Python ortamı; tüm uygulama regresyonu ve Windows 11 fiziksel kabul testleri değildir.

## Açık sınırlar
- Kaynaklar anlık olarak dosya sistemi üzerinden ölçülür. Tam güvenli production akışı için, bağımsız hazırlanan değişmez kaynak kopyası ve test/derleme entegrasyonu ayrıca gereklidir. Her aşamaya genel otomatik atlama hakkı verilmemiştir.
- GitHub için yalnızca dal adı / kullanıcıdan gelen commit ya da hash güvenilir kimlik sayılmaz. Doğrulanmış checkout ve sabitlenmiş commit kanıtının uyarlanması açık.
- Sekiz aşamanın tamamında gerçek dış araç canlı olayları ve Windows 11 üzerinde PySide6, kurulum, imzalama, güncelleme/rollback uçtan uca kabul testleri açık. İmzalama/yayın/onay işlemleri asla otomatik atlanmaz.

---

## R380_GITHUB_CHECKOUT_VE_KAYNAK_KIMLIGI.md

# r380 — GitHub checkout için sabit commit + temiz ağaç kimliği

## Tamamlananlar
- `verified_github_checkout.py`: GitHub için yerelde hazırlanmış Git checkout içindeki gerçek izlenen dosyaları, HEAD commit'ini, temiz çalışma ağacını ve SHA-256 içeriği doğrular. Symlink, junction, submodule, çatışmalı indeks, izlenmeyen ve Git tarafından yok sayılan dosyaları reddeder. Sınırlı dosya/süre/boyut kontrolü bulunur.
- `contract_queue_bridge.py`: `verified_git_checkout_root` + `trusted_git_commit` açıkça sağlanırsa Git checkout kanıtını kuyruğa yazar. İş tüketilmeden önce, yürütme sırasında ve üretim tamamlandıktan sonra kanıt tekrar ölçülür. Varsayılan otomatik yeniden kullanım kapalıdır. GitHub kaynağı yerel kaynak kanıtı gibi işaretlenemez.
- `common_operation_queue.py`: Sözleşmeli iş ve `github` kaynak türü dışındaki işlerin Git checkout kanıtı taşıması engellenir.
- `verified_source_snapshot.py`: Yerel dosya/ZIP kimliği v2'de dosya adları ve içerik boyutları uzunlukla çerçevelenir; eski akışta dosya içeriğine sahte bir sonraki dosya başlığı eklenmesinden kaynaklanabilecek kimlik belirsizliği giderilir. Önceki önbellek makbuzları yeni içerik özetiyle doğal olarak yeniden üretime düşer.
- Yeni testler: `tests/test_r380_verified_git_checkout.py` ve `tests/test_r380_source_digest_framing.py`.

## Kanıt
- 159 seçili regresyon testi başarılı (Linux/Python). Bu kapsam tüm projeyi veya Windows 11 kabulünü temsil etmez.
- Kaynak ZIP'in bütünlük testi ve paket dosyalarının SHA-256 denetimi uygulandı.

## Güven sınırı / tamamlanmamış işler
- **Commit'in gerçekten GitHub'dan ve doğru depodan geldiği bu modülde doğrulanmaz.** `trusted_git_commit`, güvenilir uzaktan kaynak doğrulama katmanının sağlamak zorunda olduğu girdidir. Kullanıcının elle yazdığı commit kimliği güven kanıtı değildir. Mevcut kod otomatik uzak PR veya yayın izni vermez.
- İşleyicinin değişmez kaynak kopyasını gerçekten kullandığı garanti edilmez. Kaynak çalışma sırasında değiştirilirse çıkış doğrulaması reddedilir; ancak tam izole build ortamı hâlâ açık.
- Sekiz aşamanın tüm dış araçlarından gerçek anlık olay toplanması ve Windows 11 üzerinde PySide6/Setup/imza/rollback fiziksel kabulü **yapılmadı**.
- İmzalama, kurulum, yayımlama ve kullanıcı onayı adımları makbuzla atlanmaz.

---

## R381_SOZLESMELI_YENIDEN_DENEME_VE_KUYRUK_HATA_GUNLUGU.md

# r381 — Sözleşmeli yeniden deneme ve kuyruk hata günlüğü

## Değişiklikler
- `workflow_substep_journal.py`: Sözleşmeli gerçek `producing/running` olayında önceki başarısız/durdurulmuş/tamamlanmış derleme satırları yeni deneme için sıfırlanır; `verifying` kalp atışı veya gecikmiş `queue-committed` başarısız bir denemeyi başarıya çeviremez.
- `contract_queue_bridge.py`: İş kuyruğundaki işlem/devir makbuzu aşaması başarısız olduğunda, asıl hatayı maskelemeden `queue-failed` olayı bildirilir. Günlükte son işlem başarısız görünür; yayın onayı verilmez.
- `tests/test_r381_contract_retry_failure_journal.py`: gerçek yeniden başlatma, gecikmiş olay, makbuz yazma arızası testleri.

## Test kanıtı
- Seçili r350–r381 Python regresyon testleri: **247 passed, 1 skipped**.
- Tüm test paketi `PySide6` modülü bu Linux ortamında kurulu olmadığı için **koleksiyon aşamasında durdu**. Tüm regresyon başarıyla tamamlanmış değildir.
- Windows 11 PySide6 arayüzü, gerçek Setup EXE, Authenticode imzalama, geri alma/yeniden açılış kabul testleri çalıştırılmadı.

## Güven sınırları
- Günlük olayları yalnızca görüntüleme amaçlıdır, doğrulanmış üretim makbuzunun yerine geçmez.
- Sekiz aşamadaki her dış aracın gerçek alt işlem telemetrisi henüz eksiksiz değildir.
- GitHub güvenilir uzak kaynak kökeni ve değişmez izolasyonlu derleme ortamı doğrulanmadı.
- Bu paket geliştirme kaynağıdır; otomatik yayın veya nihai üretim onayı vermez.

---

## R382_KUYRUK_OLAY_KORELASYONU_VE_KABUL_DURUMU.md

# r382 — İş kimliğiyle ilişkilendirilmiş canlı olaylar

## Uygulanan
- `contract_queue_bridge.py`: kuyruk işi başladıktan sonra olaylara kuyruk `job_id` alanı eklenir. Üretim/bağımsız doğrulama/yeni deneme ve kalıcı kuyruk makbuzu olayları aynı işe aittir.
- `workflow_substep_journal.py`: 32 karakterlik doğrulanmış kuyruk iş kimliğiyle olay eşleşmesi. Yeni iş başlamışsa önceki işten gecikmiş başarı/hata olayları günlüğü değiştiremez. İş başlangıcında yeni deneme görünür olur. Üç alanlı eski olayları kullanan tekil çağrılarda geriye dönük davranış korunur; ancak aynı defter üzerinde ilişkili akış başladıktan sonra kimliksiz olaylar kabul edilmez.
- Yeni regresyonlar: eski işin gecikmiş başarı bildirimi, hatalı/kimliksiz bildirim, yalnızca yeniden kullanılan çıktıyla kuyruk devir bildirimi.

## Test kanıtı
- Seçilmiş `tests/test_r350*` – `tests/test_r382*`: **250 passed, 1 skipped** (Linux/Python).
- Tam `tests/` koleksiyonu: **BLOKE**: ortamda `PySide6` yok (`tests/test_active_journal_geometry_r62.py` koleksiyonunda `ModuleNotFoundError`).
- Windows 11 gerçek GUI/Setup EXE/Authenticode imzalama/rollback testleri bu Linux ortamında **ÇALIŞTIRILMADI**.

## Kalan sınırlar
- Sekiz aşamanın bütün dış araçlarının gerçek zamanlı ayrıntılı olay kapsamı henüz uçtan uca doğrulanmadı.
- GitHub yerel checkout kontrolü uzak kökeni tek başına kanıtlamaz.
- Kaynak depoları için değişmez, izole üretim ortamı kabul testi yapılmadı.
- Makbuzla güvenli atlama sözleşmeli üretim yoluyla sınırlıdır; yayın/kriptografik imza adımları atlanmaz.
- r382 yalnızca geliştirme kaynağıdır. Windows kabulü tamamlanmadan üretim yayınına izin verilmemelidir.

---

## R383_GUNCELLEME_WINDOWS_KABUL_KAPISI.md

# r383 — Güncelleme kabul kapısı (tam Setup + delta + yama EXE)

## Bu sürümde yapılan çalışma

- `Test-Guncelleme-Kabul-r383.ps1` eklendi. Windows 11 üzerinde proje sanal ortamında, imzalı manifest, delta bütünlüğü, Windows devri/geri alma, yeniden açılış/sağlık ve yama EXE sözleşmesi testlerini **sırayla** çalıştırır; her gruba JUnit raporu yazar.
- İsteğe bağlı gerçek Setup/Yama EXE dosyaları için Windows `Get-AuthenticodeSignature` ve dosya SHA-256 denetimi yapar. Belirtilirse imzalayan sertifikanın beklenen parmak izini de zorunlu tutar.
- Tam regresyon `-RunFullRegression` ile seçilebilir. `-InstallDependencies` ile proje `requirements-test.txt` bağımlılıkları kurulur.
- **Bilinçli kilit:** test aracı EXE imzalamaz, Setup çalıştırmaz, güncelleme uygulamaz, GitHub yayını yapmaz, kurulum izni vermez. Yama EXE'deki `--self-check` dışında yükleme kapısı r383'te açılmadı.
- Testlerde yalnızca başarı/başarısızlık değil, yapılmamış kontroller `NOT_RUN` ve pinlenmemiş imza `PARTIAL` olarak JSON raporuna kaydedilir; tamamlanmamış kabul `exit 2` ile sonuçlanır.

## Bu ortamda çalıştırılan test

`python -m pytest -q tests/test_r332_delta_update_foundation.py tests/test_r333_delta_transaction.py tests/test_r334_delta_windows_bridge.py tests/test_r338_delta_recovery.py tests/test_r339_persistent_delta_stage.py tests/test_r340_delta_restart_watchdog.py tests/test_r341_delta_startup_status.py tests/test_r342_delta_health_handshake.py tests/test_r345_signed_delivery_delta.py tests/test_r358_signed_patch_exe.py tests/test_r359_full_plus_signed_delta.py tests/test_secure_update_1319.py tests/test_update_manifest_recovery.py`

**132 geçti, 2 atlandı, 0 başarısız.** Bu testler Linux/Python üzerinde yürütüldü; Windows 11 kurulum kabulü değildir.

## Windows 11'de çalıştırma

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Test-Guncelleme-Kabul-r383.ps1 -InstallDependencies -RunFullRegression -SetupExe 'C:\Guvenli-Test\App-Setup.exe' -PatchExe 'C:\Guvenli-Test\App-Patch.exe' -ExpectedSignerThumbprint 'IMZALAYAN_SERTIFIKANIN_GERCEK_PARMak_IZI'
```

Parmak izini gerçekten doğrulamadan örnek metni kullanmayın. EXE yoksa `-SetupExe`, `-PatchExe` parametrelerini çıkartın; denetimler `NOT_RUN` görünür. Gerçek kurulum / rollback ve canlı GitHub testleri **ayrı**, geri döndürülebilir Windows test VM ortamında, açık onay ve gerçek imza anahtarları ile yürütülmeli.

## Üretim kabul durumu

- İmzalı tam Setup ve delta sözleşmeleri: ilgili Python regresyonları geçiyor.
- Yama EXE: yalnızca doğrulama/self-check altyapısı; kurulum **kapalı**.
- Gerçek Windows 11 kullanıcı/yönetici kurulum, Authenticode zinciri, kesinti/geri alma ve yeni açılış sağlık onayı: **gerçek test sonucu henüz yok**.
- Dolayısıyla bu ZIP `development_candidate` ve **yayın yetkisiz** kalır.

---

## R384_WINDOWS_STANDART_REGRESYON_DUZELTMELERI.md

# r384 — Windows standart regresyonda görülen altı hatanın düzeltilmesi

Kaynak: `regresyon-20261122-172031-272.log` (r382, Windows 11, Python 3.14.7, PySide6 6.12.0).

## Başlangıç

275 testin 269'u başarılı, 6'sı başarısızdı. İlgili hatalar:

- `test_application_context_sync_r153.py::test_expert_inspection_remains_fail_closed_after_cache`: eski kod dizesine bağlı kırılgan test.
- `test_automatic_signing.py`: beş testte kullanıcıya özgü `release-center.json` seçimi testin sabit yayın deposundan farklıydı; doğrulama, diğer iddialar test edilemeden güvenli biçimde kesiliyordu.

## Değişiklik

1. Kaynak inceleme testi, artık var olmayan `if not inspection_error and detected.get` dizesi yerine gerçek `fresh_inspection_verified` davranışını sınar: hata, belirsiz bileşen ve eksik GitHub commit'i yetki vermez; başarılı ve sabit commit'li inceleme geçer.
2. `test_automatic_signing.py` testlerine **yalnızca test kapsamındaki** deterministik yayın hedefi yapılandırması eklendi. Üretim kodundaki imzalama deposu kontrolü, sabit açık anahtar, kayıtlı özel anahtar ve paket makbuzu güvenlik kapıları **değiştirilmedi**.
3. İlave negatif test: yapılandırılmış yayın deposu manifestteki depodan farklıysa imzalama hâlâ reddedilir.

## Doğrulama

- Hedefli: `18 passed`.
- Windows logunun 38 standart test modülünden PySide6 bağımlılığı olmayan 37 modül: `273 passed, 1 skipped` (Linux/Python 3.13 ortamında).
- `test_approved_setup.py` PySide6 gerektirdiği için bu ortamda koleksiyon aşamasında doğrulanamadı.
- Windows 11/PySide6 gerçek standart ve tam regresyonu yeniden çalıştırılmadı: **açık**.

Windows'ta ilgili tekrar komutu (kaynak klasöründen):

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_application_context_sync_r153.py tests/test_automatic_signing.py tests/test_approved_setup.py
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Test-Tam-Regresyon.ps1 -Suite Standard
```

Bu değişiklikler herhangi bir GitHub yayını veya imzalama yetkisi vermez.

---

## R385_AKILLI_YAMA_KARAR_MOTORU.md

# r385 — PackPilot Akıllı Yama EXE karar motoru (ilk uygulama)

Kaynak: r384. **Geliştirme/önizleme; kurulum ve yayın yetkisi yoktur.**

## Uygulanan

- `self_update_planner.py`: iki bağımsız kurulum anlık görüntüsünün içerik-SHA-256 ve göreli dosya yollarına göre fark analizi
- `tools/plan_self_update.py`: salt okunur komut satırı karar raporu
- Değişmeyen sürümde `no-change`; yalnızca mevcut ve izinli `resources`, `translations`, `themes` dosyalarında değişiklik varsa `resource-delta-candidate`; EXE, DLL, Python kodu, ekleme, silme veya belirsiz değişiklikte `full-setup-required`
- Sembolik bağlantı, Windows reparse noktası, Windows büyük/küçük harf yol çakışmaları ve güvenli olmayan dosya adları reddedilir
- Karar raporu **imzalı güncelleme kanıtı, yayın izni veya kurulum yetkisi değildir**; gerçek uygulanacak delta halen imzalı manifest + kurulu sürüm doğrulamasına tabidir

## Örnek Windows komutu

```powershell
py -3 tools/plan_self_update.py --installed "C:\\PackPilot-Test\\eski" --target "C:\\PackPilot-Test\\yeni" --output "plan.json"
```

## Açık kabul kapıları

1. İmzalı modüler/binary-delta sözleşmesi; EXE/DLL dosyalarının atomik değiştirilmesi ve işletim sistemi kilitleri
2. Kurulu, güvenilir yükseltilmiş güncelleyiciyle güvenli yetki devri; Authenticode ve Ed25519 doğrulamaları
3. Güncellemeden sonra sağlık kontrolü, zaman aşımı ve geri alma; güç kesintisi ve kilitli dosya senaryoları
4. Gerçek Windows 11/PySide6/Setup/EXE kabulü ve canlı GitHub yayın testleri

**Bu kapılar tamamlanmadan EXE/DLL yamalama yetkisi kapalıdır; tam Setup gerekir.**

---

## R386_IMZALI_IKILI_YAMA_ADAYI.md

# r386 — PackPilot imzalı ikili yama adayı

Temel: r385. **Geliştirme kaynağı; kurulum ve yayın yetkisi yoktur.**

## Yapılanlar

- `self_binary_patch_bundle.py`: iki bağımsız, açılmış kurulum görüntüsünden yalnızca **mevcut dosyalardaki değişiklikleri** içeren ZIP + kanonik JSON + Ed25519 imza üretir.
- `tools/build_self_binary_patch_candidate.py`: bu işlemi açık girdilerle salt paketleme olarak başlatır; yama EXE değildir ve kurulu PackPilot'u değiştirmez.
- `.exe`, `.dll`, `.pyd`, `.py` gibi çalışma dosyalarının **tam dosya baytları** aday pakete alınabilir; bu, binary diff veya atomik kurulum desteği değildir.
- İmza, dışarıda sabitlenmiş açık anahtarla doğrulanır. Eski dosyanın SHA-256 değeri ve yenisinin boyutu/özet değeri yeniden denetlenir.
- Korunan güncelleyici ve kaldırıcı dosyalarının yama kapsamına girmesi, dosya ekleme/silme, sembolik bağlantı/junction ve çıkış dosyalarının üzerine yazma reddedilir.
- Manifestte `installation_enabled=false` ve `publication_authorized=false` zorunludur. Mevcut `delivery_patch_exe_runtime.py` kurulum kilidi aynen korunur.

## Windows'ta **yalnızca aday paket** oluşturma örneği

```powershell
py -3 tools/build_self_binary_patch_candidate.py `
  --old 'C:\\PackPilot-Test\\eski' --new 'C:\\PackPilot-Test\\yeni' `
  --base-version 1.3.24 --target-version 1.3.25 `
  --private-key 'C:\\Gizli\\publisher-private.pem' `
  --public-key 'C:\\Guven\\publisher-public.pem' `
  --output 'C:\\PackPilot-Test\\cikti'
```

Bu örnekteki anahtar yolları **örnektir**; anahtarları uygulama/ZIP/depo içine koymayın. Bu komut üretimde doğrudan kullanılacak yama EXE oluşturmaz.

## Testler

- Yeni r386 testleri: **8/8 başarılı**.
- Güncelleme odaklı r33x–r35x + r358/r359 + r385/r386 kümesi: **318/318 başarılı** (bu Linux/Python ortamında).
- Gerçek Windows 11, PySide6, Authenticode, kurulu EXE/DLL atomik değişim, yeniden açılış ve rollback: **çalıştırılmadı**.

## Kalan güvenlik kapıları

1. Kurulu bağımsız güncelleyicinin dışarıda sabitlenmiş anahtar/kaynak/sürüm üzerinden EXE/DLL kurulum yetkisini alması; imzalanmış kurulum sözleşmesi.
2. Uygulamanın kapanması, dosya kilitleri, yükseltilmiş izin, her dosya için işlem günlüğü ve güç kesintisine dayanıklı geri alma.
3. Kurulumdan sonra PackPilot'un yeniden açılması ve zaman aşımı ile sağlık onayı.
4. Windows 11 gerçek kurulum ve geri alma kabulü; ardından ayrıca kullanıcı onaylı yayın.

**r386 henüz çalıştırılabilir yama EXE ile PackPilot'u güncelleme özelliğini sağlamaz.**

---

## R387_CEVRIMDISI_IKILI_YAMA_PROVASI.md

# r387 — İmzalı EXE/DLL yamasının yalıtılmış işlem ve geri alma provası

Temel: r386. Geliştirme kaynağı; **PackPilot kurulumunu değiştirmez.**

## Uygulanan

- `self_binary_patch_rehearsal.py`: Ed25519 imzalı r386 adayını **sabitlenmiş dış güven anahtarıyla** ve eski kurulum görüntüsünün dosya SHA-256 değerleriyle yeniden doğrular.
- Eski görüntünün bağımsız, geçici kopyasını oluşturur. Yama ZIP içeriğini ayrı geçici klasöre çıkarır ve dosyaları tekrar doğrular.
- Her değişen dosyanın yedeğini geçici prova klasöründe alır; yeni dosyaları geçici adla kopyalar, SHA-256 karşılaştırır, `os.replace` ile yalnızca **prova kopyasında** değiştirir.
- Dosya değiştirme sırasında simüle edilmiş hata ve simüle edilmiş sağlık kontrolü hatasında yedekleri geri yükler; deneme sonunda geçici kopya ve işlem günlüğünü kaldırır.
- `tools/rehearse_self_binary_patch.py`: komut satırı salt-prova aracı. Gerçek kurulu uygulamayı durdurma, Windows hak yükseltme, gerçek sağlık kontrolü, yama EXE üretme veya yayınlama yetkisi **yoktur**.

## Örnek (yalnızca bağımsız test kopyaları)

```powershell
py -3 tools/rehearse_self_binary_patch.py `
  --archive 'C:\Test\PackPilot-1.3.25-binary-candidate.zip' `
  --manifest 'C:\Test\PackPilot-1.3.25-binary-candidate.json' `
  --signature 'C:\Test\PackPilot-1.3.25-binary-candidate.json.sig' `
  --pinned-public-key 'C:\Guven\publisher-public.pem' `
  --old-snapshot 'C:\Test\eski-paket-acilmis' `
  --workspace 'C:\Test\bos-prova-klasoru'
```

`--simulate-failure-at 1` ile ilk dosya geçişi öncesi hata, `--simulate-health-failure` ile geri alma senaryosu denenebilir.

## Doğrulama

- r386/r387 hedefli testler: 16 başarılı.
- İlgili r33x–r38x güncelleme regresyonu: 326 başarılı (Linux/Python).
- Gerçek Windows 11 dosya kilitleri, Authenticode, çalışan PackPilot kapatma, yükseltilmiş kurulum, gerçek EXE ile açılış sağlığı ve kesinti sonrası kalıcı işlem kurtarma **test edilmedi**.

## Üretime açılmadan önce

1. Kurulu, PackPilot'a özel ve ayrı imzalı güncelleyici kimliğinin doğrulanması; kullanıcı onayının ayrı yetki tokenıyla bağlanması.
2. Process-stop kanıtı ve Windows dosya kilidi/hak yükseltme/yedek işlem günlüğünün çökme ve elektrik kesintisi senaryolarında dayanıklılığı.
3. Gerçek yeniden başlatma ve sürüm/sağlık kanıtı; başarısızlıkta otomatik rollback.
4. Windows 11 tam Setup + Yama EXE gerçek kabul testleri ve onaylı GitHub taslak yayın hattı.

Yalnızca simüle edilmiş bir provanın geçmesi **gerçek güncelleme yetkisi vermez**.

---

## R388_KALICI_PROVA_GUNLUGU_VE_KURTARMA.md

# r388 — Kalıcı çevrimdışı ikili yama günlüğü ve kurtarma

## Tamamlanan

- `self_binary_patch_recovery.py`: imzalı yama adayını yalnızca bağımsız bir çalışma alanında oluşturulan **kalıcı kopyada** uygular.
- SHA-256 ile eski görüntü, imzalı ZIP, imzalı manifest ve değiştirilen dosyalar kontrol edilir. Yalnızca `offline-only` modunda çalışır.
- `journal.json` dosyası dosya değişiminden önce ve her adım sonrasında atomik biçimde yenilenir. Durumlar `prepared`, `applying`, `awaiting-simulated-health`, `rolling-back`, `simulated-rollback`, `simulated-success`.
- İşlem yarıda kesildiğinde günlük ve dosyalar silinmez; ayrı bir işlemde yeniden açılan oturum eski dosyaları doğrulayarak geri alabilir.
- Simüle sağlık onayı verilmezse otomatik karar geri almadır. Kesintili işlem sağlık-onayı parametresiyle başarıya yükseltilemez.
- Haricen değiştirilmiş kaynak/yedek, bozuk manifest veya beklenmedik çalışma alanı kurtarma işlemini durdurur; değişmiş verinin üzerine sessizce yazılmaz.
- `tools/offline_patch_transaction.py` komutu ile `begin` ve `recover` işlemleri erişilebilir. Hiçbir komut kurulu PackPilot'a yazma yetkisi vermez.

## Test kanıtı

- 26 test: r386/r387/r388 modülleri başarılı.
- r330–r389 glob kapsamındaki seçili testlerde 497 başarılı, 1 atlanan, 0 başarısız.
- Linux Python testleri; Windows 11 Qt/installer/Authenticode ve kurulu uygulama kabulü **çalıştırılmadı**.

## Eksikler / güvenlik sınırı

Bu **gerçek güncelleyici değildir**. Kurulu Windows uygulamasını kapatmaz, Program Files'a yazmaz, yönetici yetkisi istemez, gerçek süreç sağlığı kanıtlamaz ve gerçek çökme/elektrik kesintisinde Windows dosya kilitlerini yönetmez. Oturumda sağlık sonucu **simülasyondur**. `installation_enabled` her zaman `false`.

Üretim yetkisi için güvenilir dış güncelleme yürütücüsü, Authenticode kontrolü, güvenilir kurulum kimliği/versiyon bilgisi, durdurma-kilit eşgüdümü, kalıcı kurtarma ve gerçek Windows 11 kesinti/geri alma testleri zorunludur. GitHub yayını ayrıca kullanıcının açık onayına bağlıdır.

---

## R389_GERCEK_SUREC_KESINTISI_VE_CEVRIMDISI_KURTARMA.md

# r389 — Ayrı Windows sürecinde gerçek kesinti ve çevrimdışı kurtarma

## Uygulama

- `self_binary_patch_recovery.py`: izole, kurulu uygulamadan bağımsız kopyada her dosyanın atomik değiştirilmesinden ve `journal.json` yazımından sonra **sadece açık test isteğinde** özel bir kesinti kancası çalıştırılabilir. Normal akışta devre dışıdır.
- `tools/offline_patch_transaction.py`: yalnızca `begin --interrupt-after N --simulate-hard-exit` ile test sürecini `os._exit(86)` kullanarak gerçekten öldürür. `--interrupt-after` olmadan zorla çıkış reddedilir. `recover` başka bir süreçte kalıcı günlükle geri alma yapar.
- `tests/test_r389_actual_process_crash_recovery.py`: 1. ve 2. dosya sonrasında gerçek subprocess sonlandırılması; bağımsız süreçte geri alma; imzalı temel sürüm uyuşmazlığı; sonradan değiştirilmiş kopyanın reddedilmesi; yanlış CLI parametresi.
- `Test-Ikili-Yama-Kesinti-r389.ps1`: Windows test komutu. Rapor ve JUnit dosyaları üretir; 0 çıkış kodunu **üretim kabulü** olarak vermez. 2 = prova başarılı, gerçek kurulum kabulü eksik.

## Test

- r386–r389: **57 passed**.
- r330–r389 seçili Python testleri: **502 passed, 1 skipped, 0 failed**.
- Linux Python testleri gerçekleştirilmiştir. Gerçek Windows 11 PySide6 kurulum, EXE imzası/Authenticode, Windows dosya kilidi, süreç kapatma, yönetici yükseltme ve gerçek kurulu PackPilot güncelleme kabulü **YAPILMADI**.

## Bilinçli üretim güvenlik sınırı

Prova, geçici/izole kopyada çalışır; kurulu program dizinini güncellemez, gerçek uygulamayı sonlandırmaz, imza anahtarını değiştirmez ve otomatik GitHub yayını başlatmaz. Bu aşamada `installation_enabled` **false** kalır. Bir test sürecini sert biçimde kapatmak gerçek elektrik kesintisi/kilit yönetimi veya Windows kurtarmasının başarı kanıtı değildir.

## Windows'ta çalıştırma

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Test-Ikili-Yama-Kesinti-r389.ps1 -InstallDependencies -RunRelatedRegression
```

Beklenen çıkış kodu `2` (güvenli prova geçse bile üretim kabulü eksik). Sonraki geliştirme: güvenilir harici yürütücü, canlı süreç kilitleri, Authenticode + kurulu sürüm kimliği, gerçek sağlık onayı ve Windows VM kabulü.

---

## R390_WINDOWS_ISLEM_KAPANIS_VE_DOSYA_KILIDI_ON_KONTROL.md

# r390 — Windows süreç kimliği, kapanış ve dosya kilidi ön kontrolü

## Eklenen kod

- `windows_binary_patch_preflight.py`: Windows'ta gerçek PackPilot.exe PID'sini güvenilir bir süreç HANDLE'ı ile açar; QueryFullProcessImageNameW ile yürütülebilir dosya yolunu kurulumla karşılaştırır; kapanışı WaitForSingleObject ile bekler (0–120 sn); PIN'li Ed25519 anahtarını ve **mevcut** kurulum dosyalarının SHA-256 değerlerini tekrar doğrular; yamadaki her dosyayı Windows Restart Manager üzerinden salt okunur olarak sorgular. PID'nin yeniden kullanımı durumunda yanlış işleme geçmemek için süreç HANDLE'ı bekleme boyunca korunur.
- `classify_observations`: işlem kimliği doğrulanamıyorsa, işlem açık/kararsızsa veya Restart Manager kilit gözlemi bilinmiyorsa `ready=False` döndürür. `ready=True` **sadece salt okunur ön kontrolün** geçmesidir; kurulum/yayın yetkisi değildir.
- `tools/check_windows_binary_patch_r390.py` ve `Test-Windows-Yama-OnKontrol-r390.ps1`: Windows'ta açıkça sağlanan imzalı yama adayını ve kurulu PackPilot'u salt okunur kontrol eder. PowerShell kabul komutu, gözlem başarılı bile olsa üretim kabulü olmadığını bildirmek için `exit 2` döndürür.
- `tests/test_r390_windows_binary_patch_preflight.py`: başarılı gözlem, on ayrı engelleme koşulu, Windows dışı ret ve CLI kurulum parametresi reddi (13 test).

## Test

- r386–r390 odaklı: **44 passed**.
- r330–r390 seçili Python testleri: **515 passed, 1 skipped, 0 failed**.
- Gerçek Windows 11 süreç kimliği, canlı kilit kontrolü, UAC/Authenticode, çalışan uygulamanın güvenli kapanması, kurulum, gerçek yeniden açılış ve sağlık onayı **HENÜZ TEST EDİLMEDİ**.

## Güvenlik ve kapsam

Bu sürüm kurulu dosyalara yazmaz, uygulamayı kapatmaz/öldürmez, hizmet başlatmaz, yükseltme istemez, GitHub yayını yapmaz. İmzalı yama adayının `installation_enabled=false` sözleşmesi değişmedi. Başarılı ön kontrol, dosyaların sonradan kilitlenmeyeceğini garanti etmez; gerçek yükleyicide yeniden kontrol ve transaksiyonel geri alma zorunludur.

## Windows örnek komutu

Uygulama hâlen açıkken PID'sini tespit edip (doğrulayıcı kapanmasını bekler):

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Test-Windows-Yama-OnKontrol-r390.ps1 `
  -Archive 'C:\Patch\candidate.zip' -Manifest 'C:\Patch\candidate.json' `
  -Signature 'C:\Patch\candidate.json.sig' -PinnedPublicKey 'C:\Keys\trusted.pub' `
  -InstalledRoot 'C:\Program Files\PackPilot' -ExpectedExe 'C:\Program Files\PackPilot\PackPilot.exe' `
  -AppPid 12345 -WaitSeconds 30
```

Bunlar **örnek yollardır**, gerçek sistem yol ve PID'si kullanılmalıdır. Dosyalara dokunulmaz; sonuç 2 üretim kabulü eksik demektir.

---

## R391_ESZAMANLI_KURTARMA_ISLEM_KILIDI.md

# r391 — Bağımsız yama kurtarmasında tek işlem kilidi

## Uygulama

`self_binary_patch_recovery.py` içindeki çevrimdışı prova kurtarması artık oturum başına yalnızca **bir kurtarma işlemini** kabul eder. Windows üzerinde `msvcrt.locking`, POSIX üzerinde `fcntl.flock` kullanılır. İşletim sistemi kilidi işlemin öldürülmesinden sonra serbest bırakır; kalıcı bir `recovery.lock` dosyasının varlığı tek başına kurtarmayı engellemez. Oturum dışı konumlar ve sembolik kilit bağlantıları reddedilir.

Bu kilit, birden fazla kurtarma işleminin aynı `journal.json`, `sandbox` ve `original` dosyalarını eşzamanlı değiştirmesini önler. Uygulamaya kurulum yetkisi vermez.

## Kanıt

- Yeni 4 test: aynı süreçte ve ayrı süreçler arasında rekabet, süreç ölümü sonrası kilidin bırakılması ve sembolik kilit bağlantısının reddi.
- İlgili r388-r391 testleri: 19 geçti.
- r350-r391 seçili regresyon: 309 geçti, 1 atlandı, 0 başarısız.
- Windows test giriş noktası: `Test-Ikili-Yama-Kurtarma-Kilidi-r391.ps1 -InstallDependencies -RunRelatedRegression`.

## Açık üretim kapıları

Gerçek kurulu PackPilot uygulamasına dosya yazma, güvenilir işletim sistemi kapatma, yükseltilmiş yetkiler, gerçek sağlık onayı, Authenticode ve Windows 11 kurulum/geri alma kabulü **yapılmadı**. İmzalı yama adayı ve test yürütücüsü otomatik yayın veya kurulum yetkisi kazanmaz.

---

## R392_TAM_REGRESYON_ILK_DUZELTME.md

# r392 — Windows tam regresyonu: ilk düzeltme paketi

## Referans koşu

2026-11-22 Windows 11/Python 3.14.7/PySide6 6.12.0 üzerinde `Test-Tam-Regresyon.ps1 -Suite Full`: 4059 test toplandı; 1063 PASSED, 10 FAILED, ardından `NO_PROGRESS_300_SECONDS` nedeniyle yaklaşık %26'da kesildi. Tam regresyon geçmiş sayılmaz.

## Üretim kodu

- `main.py::_automatic_source_ready`: Kaynaktan sürüm çıkmayınca Qt kaynak inceleme sonuç callback'i içinde bloklayan `QInputDialog.getText` yerine Otomatik Mod sürüm alanında odak ve açıklama sağlanır. Hiçbir test, derleme veya yayın izinsiz başlatılmaz; kullanıcı sürümü belirleyip yeniden denemelidir.
- `main.py::_set_stage_percentage`: başarısızlık metni `Tamamlanamadı` olarak gösterilir, `progressState=failed` korunur.

## Test sözleşmelerinin güncellenmesi

- `test_gui_acceptance_1319.py`: yayın taslakları sekmesinde gerçekten ekrana çıkan filtreli tabloyu kontrol eder; gizli tüm sürümler tablosunun görünür olmasını beklemez.
- `test_current_dashboard_and_expert_contract.py`: eski 2x grid buton konumu yerine güncel yatay/iki eşit buton yapısını kontrol eder.
- `test_main_workflow_actions_phase11.py`: değişen AST hash sabitleri yerine dört işlevin varlığı ve güvenlik/başlatma sözleşmelerini denetler. Canlı davranış testlerinin yerini almaz.
- `test_automatic_mode.py`: GitHub güncelleme uygunluk ve Windows kanıt yardımcıları test içinde taklit edilir; üretimdeki güvenlik kontrolleri değiştirilmez.
- `test_active_journal_geometry_r62.py`: sahne koordinatlarını Qt iç içe parent koordinatlarıyla yanlış karşılaştırmak yerine scroll viewport ve görünür düğme alanlarını kontrol eder. Windows'ta yeniden doğrulanmalıdır.
- `test_navigation_responsive_qt_132.py`: eski modal isteği yerine otomatik modda sürüm girişi gerektiren ve test başlatmayan akışı sınar.

## Sınırlar

Bu çalışma ortamında PySide6/pytest-qt kurulu değildir ve ağdan kurulamaz. Kaynak/test sözleşmeleri ve güncelleme testleri burada sınanmış olsa da Windows arayüz testleri **yeniden koşulmadı**. Özellikle `test_worker_runs_off_ui_thread_and_event_loop_keeps_ticking` kök nedeni gerçek traceback olmadan kesinleştirilemedi. Bu paket tüm 4059 testin geçtiğini iddia etmez.

Windows'ta hedefli koşu:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\Test-r392-Hedefli-Regresyon.ps1"
```

Hedefli testler geçtiğinde tam koşu:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\Test-Tam-Regresyon.ps1" -Suite Full
```

Her iki logda başarısızlık varsa yayın, canlı EXE/DLL yama ve imzalı sürüm terfisi kapalı kalır.

---

## R393_WINDOWS_HEDEFLI_REGRESYON_DUZELTMELERI.md

# r393 — Windows hedefli regresyonda kalan 3 arıza

## Kaynak

`r392-hedefli-20261122-190141-226.log`: Windows 11, Python 3.14.7 ve PySide6 6.12 ortamında 11 senaryodan 8 geçti, 3 başarısız oldu. Bu, r391 tam koşusundan ayrı bir sonuçtur.

## Üretim düzeltmeleri

1. `main.py::_open_release_center`: Gecikmeli ilk yenileme, kullanıcı arada `publish-drafts` gibi bir alt sayfa seçmişse `panel.show_home()` çağırmıyor. Ayrıca açık Yayın Merkezi'ne iç rota üzerinden geçiş de `publish-home` hedefine zorlanmıyor. Gerçek işleyiş hatası giderildi; sekme indeksini teste uydurmak için değiştirmedik.
2. `main.py::_automatic_source_ready`: Sürüm bilgisi eksikse bekleyen plan korunurken kullanıcı doğrudan Otomatik Mod sayfasına yönlendiriliyor. Sürüm girişi açıklanıyor; test/derleme/yayın otomatik tetiklenmiyor.

## Test ve sınırlar

`tests/test_r392_full_regression_repairs.py` içine iki yeni statik regresyon testi eklendi. Seçili kaynak, güncelleme ön kontrol ve önceki kilit regresyonlarında **34 passed, 0 failed** (Linux; PySide6 yüklü değil). Windows için hedefli 11 test bu ortamda koşturulamadı. Windows tam 4059 testin geçtiği iddia edilmez.

Windows'ta önce `Test-r393-Hedefli-Regresyon.ps1`, hedefli testler geçerse `Test-Tam-Regresyon.ps1 -Suite Full` çalıştırılmalıdır. Canlı yama ve yayımlama güvenlik kilitleri değişmedi.

---

## R394_BEKLEYEN_OTOMATIK_PLAN_DUZELTMESI.md

# r394 — Eksik sürümde bekleyen otomatik işin korunması

Kaynak: Windows r393 hedefli test günlüğü (11 senaryo: 10 geçti, 1 kaldı).

`main.py::_automatic_source_ready` sürüm alanına ulaşmadan `_automatic_stages` değerini sıfırlıyordu. Sürüm eksikse artık kaynak-bağlı bekleyen plan korunur. `main.py::_automatic_build`, aynı kaynak için kaynak aşamasında kalan planı yalnızca kullanıcının yeniden başlatma eylemiyle, girilmiş sürümle sürdürür. Bu durum test, derleme, imzalama veya yayın yetkisi sağlamaz; mevcut doğrulamalar yeniden uygulanır.

Windows hedefli Qt testleri bu Linux ortamında çalıştırılamadı. Kullanıcı önce `Test-r394-Hedefli-Regresyon.ps1`, ardından tümü geçerse `Test-Tam-Regresyon.ps1 -Suite Full` çalıştırmalıdır.

---

## R395_ONCEKI_IMZALI_YAYIN_KESFI.md

# r395 — Önceki imzalı PackPilot yayınını bulma

## Eklenen işlev

- `previous_packpilot_release.py`: yalnızca GitHub Releases yayın deposundan en yeni önceki **yayımlanmış** `PackPilot-vX.Y.Z` sürümünü arar. Taslak, ön-sürüm, yanlış uygulama, hedefle aynı/yeni sürüm ve bozuk kayıtlar elenir.
- Daha sonra ilgili yayının durumunu tekrar sorgular; eski `PackPilot-{version}-64bit.exe`, `PackPilot-{version}-manifest.json` ve `.sig` dosyalarını geçici alana indirir.
- Mevcut `update_manifest.verify` doğrulamasını kullanarak Ed25519 manifest imzasını, uygulama/sürüm/etiket/EXE dosya adını, boyutu ve SHA-256 özetini doğrular. Güvenilir anahtar yerel `package-pilotage-update.pub` dosyasından gelir; GitHub'dan anahtar indirilmez.
- Başarılıysa **yalnızca salt okunur karşılaştırma temel bilgisi** döner: sürüm, etiket, yayın deposu, kurulum dosyasının adı, boyutu ve SHA-256 değeri. Kaynak kod, özel depo, kurulu uygulama dosyaları veya kurulum işlemi kullanılmaz.
- En yeni uygun yayın doğrulanamazsa daha eski bir sürüme sessiz geçiş yapılmaz. Yama üretimi için temel bulunamamış kabul edilir; sonraki aşamada Tam Setup seçilmelidir.

## Komut satırı (gerçek ağ erişimi gerekli)

```powershell
.\.venv\Scripts\python.exe .\tools\discover_previous_packpilot_release.py --repository mburakharput/uygulama-guncellemeleri --target-version 1.3.25
```

GitHub CLI (`gh`) ile erişilebilen bir yayın deposu gerekir. Bu Linux değerlendirme ortamında gerçek GitHub yayını indirilmedi; ağ/doğrulama senaryoları sahte GitHub yanıtlarıyla test edildi.

## Sınırlar

Bu revizyonda eski Setup'tan dosyaları çıkarma, dosya envanteri oluşturma, karşılaştırma, Yama EXE üretme/kurma veya yayınlama **yoktur**. Bilinen imzalı Setup'ın kimliğini bulmak, dosya envanteri elde etmekten farklıdır. Yeni altyapı, mevcut gerçek kurulum ve yayın yetkilerini değiştirmez.

## Test

Seçili 83 Python testi: başarılı. Windows/PySide6 tam regresyonu ve gerçek GitHub/Setup kabulü ertelendi (kullanıcı isteği). `tests/test_r395_previous_release_discovery.py` 12 yeni çevrimdışı vaka içerir.

---

## R396_IMZALI_KURULUM_DOSYA_ENVANTERI.md

# r396 — İmzalı kurulum dosya envanteri

## İşlev

- `packpilot_file_inventory.py` derlenmiş kurulum ağacındaki gerçek dosya yollarını, boyutları ve SHA-256 özetlerini okur; bağlantı/reparse ve tehlikeli yolları reddeder.
- Oluşan `PackPilot-{version}-files.json`, `PackPilot-{version}-64bit.exe` Setup dosyasının adını, boyutunu ve SHA-256 özetini de içerir. Ed25519 imzalı `PackPilot-{version}-files.json.sig` eşlik eder.
- `tools/build_packpilot_signed_inventory.py` operatörün **mevcut** Ed25519 özel anahtarı ve PackPilot'un yerel sabit güvenilir açık anahtarı eşleşirse dosyaları üretir. Özel anahtar yayın dosyalarına veya günlük çıktısına kopyalanmaz. Çıkış dosyalarının üzerine yazılmaz.
- `verify_inventory` imzayı, Setup dosyasını ve isteğe bağlı kurulum dosyaları klasörünü tekrar kontrol eder; işlemler salt okunurdur.
- Bu yan dosyalar mevcut schema-1 güncelleyici manifestini değiştirmez. İleride GitHub Releases'e ek **opsiyonel varlık** olarak konması amaçlanır; güncel yayın hattına veya UI'ye otomatik bağlanmadı.

## Örnek yerel komut

```powershell
.\.venv\Scripts\python.exe .\tools\build_packpilot_signed_inventory.py `
  --snapshot "C:\Build\PackPilot\dist\PackPilot" `
  --setup "C:\Build\PackPilot\PackPilot-1.3.25-64bit.exe" `
  --version 1.3.25 `
  --private-key "C:\Guvenli\packpilot-ed25519.key" `
  --output-dir "C:\Build\PackPilot\Yayin"
```

Örnek yolları gerçek güvenilir geliştirme ortamına göre değiştirin. Özel anahtar yalnızca onaylanmış kayıtlı anahtar olmalıdır.

## Sınırlar

Envanter tek başına eski Setup içindeki dosyaları çıkarmaz; eski manifest ve Setup eşlemesi ayrıca doğrulanacaktır. İmzalı envanter, kurulum dosyasının gerçekten aynı dondurulmuş klasörden derlendiğini tek başına ispatlayamaz: üretim hattında ayrıca deterministik/bağımsız kurulum kabulü gerekir. Şimdilik **kurulum, yama üretme, GitHub'a yazma veya yayın yetkisi vermez**.

## Test

83 seçili Python testi başarılı; Windows 11 gerçek Setup/GUI ve tam regresyon kullanıcı isteğiyle ertelendi. `tests/test_r396_signed_file_inventory.py` sekiz yeni test içerir.

---

## R397_IMZALI_ENVANTERDEN_IKILI_YAMA_URETIMI.md

# r397 — İmzalı eski kurulum envanterinden ikili yama adayı

## Eklenenler

- `signed_inventory_patch_plan.py`: r396 biçimindeki eski sürüm dosya envanterini **yerel sabit güvenilir Ed25519 anahtarıyla** ve eski Setup EXE'nin SHA-256/uzunluğuyla yeniden doğrular; eski kaynak deposunu veya eski kurulumu açmayı gerektirmeden yeni dondurulmuş derleme dosyalarıyla kıyaslar.
- Yeni/yeni çıkarılan dosyalar, sürüm/kimlik uyumsuzlukları, bozuk imza, farklı imzacı, korunan güncelleyici ve mevcut çıktıların üzerine yazma reddedilir. Değişen EXE, DLL, PYD gibi izinli dosyalar **tam baytlarıyla** imzalı adaya alınır.
- `tools/build_patch_from_signed_inventory.py`: bu işlem için elle çağrılabilir, sadece paket üreten komut satırı aracı.
- `self_binary_patch_bundle.verify_binary_patch_candidate`: eski fiziksel snapshot yerine **önceden bağımsız doğrulanmış eski dosya envanteri** alabilen (salt okunur) ek yöntem. Eski mevcut snapshot doğrulama yöntemi de korunur.
- `tests/test_r397_signed_inventory_patch.py`: 9 yeni test.

## Örnek (yerel)

```powershell
py -3 tools/build_patch_from_signed_inventory.py `
  --baseline-manifest "C:\Yayin\PackPilot-1.3.24-files.json" `
  --baseline-signature "C:\Yayin\PackPilot-1.3.24-files.json.sig" `
  --baseline-setup "C:\Yayin\PackPilot-1.3.24-64bit.exe" `
  --base-version 1.3.24 --new-root "C:\Derleme\PackPilot" `
  --target-version 1.3.25 --private-key "C:\Guvenli\packpilot-ed25519.key" `
  --public-key "C:\Guven\packpilot-trusted.pub" `
  --output "C:\YamaAdayi"
```

Anahtar yolları örnektir; özel anahtarı kaynak ZIP'e veya GitHub'a koymayın.

## Kısıtlar / gerçek yayın gereksinimleri

1. **Bu kurulum yapan EXE değildir.** `installation_enabled=false`, `publication_authorized=false` kalır. Kurulu PackPilot'a dokunmaz.
2. Yayınlanan eski Setup ve yan envanterin aynı güvenilir yayın deposuna ait oluşu mevcut r395 imzalı yayın doğrulamasıyla ayrıca bağlanmalıdır; sadece imzalı envanterin imzası herkese açık yayın kimliği kanıtı sayılmaz.
3. Envanterin Setup içinde gerçekten bulunan dosyalardan üretildiği ayrıca Windows kurulum kabulüyle ispatlanmalıdır; bir arşivi imzalamak tek başına bunu ispatlamaz.
4. Eski yayınlar imzalı `files.json` ve `.sig` içermiyorsa otomatik yama üretilemez; güvenli Tam Setup geri dönüşü kullanılmalıdır.
5. Windows 11, PySide6 GUI, gerçek Setup kurulumu, Authenticode, harici bağımsız yükleme, sağlık onayı, canlı rollback, tüm regresyon **çalıştırılmadı**.

## Testler

`tests/test_r397_signed_inventory_patch.py`, `test_r396_signed_file_inventory.py`, `test_r386_binary_patch_candidate.py`: **25 başarılı**.

r38x/r39x odaklı regresyon kümesi: **111 başarılı**, 0 başarısız (bu Linux/Python ortamında).

---

## R398_HARICI_IKILI_YAMA_IS_SURECI.md

# r398 — Harici ikili yama iş süreci (yalnızca izole kabul provası)

## Kaynak değişiklikleri
- `external_binary_patch_worker.py`: imzalı PackPilot ikili yama adayını `subprocess.run` ile **ayrı bir işletim sistemi sürecinde** işleyen çalışma köprüsü.
- `run_external_offline_patch`: eski sürüm snapshot'ını bağımsız çalışma alanına kopyalayarak işlemi başlatır; eski kurulu dosyaları değiştirmez.
- `recover_external_offline_patch`: kalıcı oturum üzerinden yeni bir süreçte yalnızca **simüle edilmiş** sağlık onayı veya geri alma yapar.
- `tests/test_r398_external_binary_worker.py`: gerçek alt süreç, iki kesinti adımı, sağlık onayı eksikliği, SHA-256 değişimi, geçersiz çalışma alanı / oturum / işlem / zaman sınırı testleri.

## Güvenlik sınırları
1. Çalışan alt süreç `tools/offline_patch_transaction.py` olarak sabittir; kullanıcı komutundan kabuk oluşturulmaz, yetki yükseltme yoktur.
2. Alt süreçten gelen yanıtta `installation_enabled=false` zorunludur.
3. Yazılan dosyalar yalnızca bağımsız prova oturumunda bulunur. Üretim / `Program Files` kurulumuna yazan API **eklenmedi**.
4. Kurtarma, önceki sürümün imzalı SHA-256 durumuyla tutarlı kopyalar üzerinde yürütülür. Beklenmedik değişiklikler güvenli biçimde reddedilir.
5. Tamamlanan alt süreç ya da simüle sağlık, Windows kurulum kabulü veya gerçek uygulama sağlığı değildir.
6. Yeni canlı yürütücü, ayrı Windows testleri, dosya kilidi/ACL, UAC, Authenticode, gerçek sağlık gözlemi ve elektrik kesintisi kabulü tamamlanmadan açılmayacaktır.

## Testler
- r398, r397, r391, r388: **32 başarılı**.
- r38x/r39x test dizisi: **120 başarılı, 0 başarısız** (Linux/Python; PySide6 GUI ve Windows kurulum testi değil).
- Kullanıcının isteği doğrultusunda tam regresyon ve gerçek Windows kabulü sonraki aşamaya bırakıldı.

## r399 için sıradaki iş
Gerçek uygulama açılışından gelen sağlık onayının işlem oturumu, sürüm ve imzalı artefakt kimliğiyle bağlanması; süre aşımında geri alma. Bu aşama önce izole/Windows kabul ortamında doğrulanmalıdır.

---

## R399_HARICI_SUREC_SAGLIK_KANITI_VE_GERI_ALMA.md

# r399 — Ayrı süreç sağlık kanıtı ve çevrimdışı geri alma

## Yapılanlar
- `offline_patch_health.py`: bağımsız, yalnızca salt okunur sağlık gözlemi; 256 bitlik rastgele oturum meydan okuması, ayrı PID ve imzalı yama kimliğine bağlı sağlık sonucu.
- `tools/offline_patch_health_probe.py`: sabit yol üzerinden, kabuk kullanmadan başlatılan ayrı Python süreci. İmzalı manifest/Ed25519 doğrulaması yapar, `original` temel sürümünü kontrol eder ve izole `sandbox` içindeki her yeni dosyanın SHA-256 değerini doğrular.
- `decide_external_offline_health`: yalnızca tamamlanmış çevrimdışı yama oturumunda doğrulama başarılıysa **simüle edilmiş** başarıya izin verir. Kontrol hatası veya zaman aşımında geri alma talep eder; beklenmeyen harici dosya değişikliği varsa korumalı şekilde reddeder.
- `tests/test_r399_offline_process_health.py`: 9 yeni test; başarı, kesinti, bozulmuş dosya/manifest, imza, zaman aşımı, hatalı oturum ve meydan okuma.

## Önemli güvenlik sınırları
- **Bu sağlık kanıtı gerçek PackPilot EXE'sinin açıldığının kanıtı DEĞİLDİR.** Çalışan gerçek işletim sistemi süreci, yalnızca güvenilen test/prova betiğidir. Yeni PackPilot EXE test verilerinde yürütülebilir olmak zorunda değildir.
- Tüm işlemler bağımsız, izole dosya kopyalarında yapılır. `Program Files` veya canlı PackPilot kurulumuna yazma izni yoktur.
- Mevcut `simulated_health_ok=True` eski API'si geriye dönük test uyumluluğu için korunmuştur; gerçek sağlık kontrolüyle karıştırılmamalıdır.
- Probe hatasında otomatik geri alma mümkün değilse başarı bildirilmez; veri bozulduysa doğrulanmadan üzerine yazılmaz.
- Gerçek uygulama açılışı/IPC, canlı Windows kurulum, UAC, Authenticode ve elektrik kesintisi kabulü **yapılmadı**. Tam regresyon kullanıcı isteği üzerine sonraya bırakıldı.

## Test
- `python -m pytest -q tests/test_r398_external_binary_worker.py tests/test_r399_offline_process_health.py` → **18 passed** (Linux/Python).

## r400 hedefi
Çift tıklanabilir Yama EXE için **kurulum yetkisi kapalı** güvenli paketleme ve Windows üretim/smoke test sözleşmesi. Gerçek yama kurulumunu ancak Windows kabulü ve güvenilir uygulama-açılış el sıkışması tamamlandıktan sonra aç.

---

## R400_CIFT_TIKLANABILIR_IMZALI_YAMA_EXE.md

# r400 — Çift tıklanabilir, imzalı ikili Yama EXE

## Eklenen üretim katmanı
- `binary_patch_exe_runtime.py`: r397/r399 ikili yama adayını, Ed25519 imzasını ve arşivdeki her dosyanın SHA-256 bütünlüğünü doğrular. Çift tıklamada Windows MessageBox ile doğrulama sonucunu gösterir. `--self-check` çıktı verir.
- `binary_patch_exe_builder.py`: adayı PyInstaller `--onefile --windowed` ile EXE içerisine gömer; Authenticode imzalama ve imza sertifikasının SHA-1 thumbprint eşleşmesini zorunlu kılar. Kurulan gerçek Windows EXE'de `--self-check` çalışmadan çıktı teslim edilmez.
- `tools/build_binary_patch_exe.py`: CLI üretim aracı; yalnızca yerel çıktı, GitHub yayını yok.
- `tests/test_r400_binary_patch_exe.py`: doğrulama, içerik bozulması, yanlış anahtar, kurulum bayrağının reddi, EXE sözleşmesi ve Authenticode başarısızlığı.

## Windows üzerinde kullanım
```
py -3 tools/build_binary_patch_exe.py --candidate-zip <eski-zip> --candidate-manifest <eski-json> --candidate-signature <eski-json.sig> --pinned-public-key <güvenilir-pem> --signing-private-key <özel-anahtar-pem> --output-dir <ayrı-bos-klasör> --publisher-thumbprint <40-hex>
```
`PyInstaller`, `signtool.exe`, gerçek kod imzalama sertifikası ve uygun anahtar eşleşmesi gerekir. EXE ve ayrık JSON + JSON.sig oluşur. Üretilen EXE çift tıklama ile **yalnızca paket doğrulaması** yapar.

## Korunan güvenlik sınırları
- Kurulu PackPilot'a yazma / yönetici izni isteme / uygulamayı kapatma / yayınlama **yok**.
- EXE'nin gömülü yayıncı açık anahtarı, yeni kurulum öncesinde güvenilir **kurulu** PackPilot anahtarıyla bağımsız olarak eşleştirilmiş sayılmaz. Çıktının Authenticode imzası ve ayrı yayın sözleşmesi kuruluma geçilmeden tekrar doğrulanmalı.
- `baseline_disk_verified=false`; EXE'nin paketi doğrulaması, eski kurulu dosyalarla eşleştiğini göstermez.
- Gerçek Windows EXE üretimi ve Windows GUI smoke bu Linux çalışma ortamında gerçekleştirilemedi.
- Kaynakla teslim edilen testlerde sahte PE/sertifika taklitleri sadece birim testidir, Windows kabulü değildir.
- Tam regresyon, kullanıcının isteğiyle r402 kabul aşamasına bırakılmıştır.

## Seçili regresyon
`python -m pytest -q tests/test_r400_binary_patch_exe.py tests/test_r386_binary_patch_candidate.py tests/test_r397_signed_inventory_patch.py tests/test_r358_signed_patch_exe.py` → **33 passed** (Linux/Python)

## r401 hedefi
Bu kurulum-kapalı EXE üreticisini Otomatik Mod, Uzman Modu ve Yayın Merkezi'ndeki aynı güvenilir üretim planına **yayın izni vermeden** bağlamak. Canlı kurulum için Windows kabul ve gerçek sağlık el sıkışması ayrıca gereklidir.

---

## R401_YEREL_YAMA_EXE_URETIM_KOPRUSU.md

# r401 — Ortak yerel Yama EXE üretim köprüsü

## Yapılanlar
- `binary_patch_release_bridge.py`: r400 üreticisine giden, tüm modlar için kullanılabilir tek bir yerel plan doğrulama/üretim API'si.
- `tools/binary_patch_release_bridge.py`: `inspect` ve **açık `--confirm-local-build` gerektiren** `build` komutları. Yayın ve kurulum komutları yok.
- `release_center_panel.py` > Doğrulanmış İşler: **İmzalı Yama EXE Üret…** düğmesi. Aktif ve seçili uygulama PackPilot değilse engeller; kullanıcı yerel planı seçer, imza doğrulanır, ayrıca onay sorulur; iş mevcut `_launch` altyapısında çalışır.
- `tests/test_r401_binary_patch_release_bridge.py`: imzalı plan, yanlış uygulama, bozuk imza, açık üretim onayı ve ekran bağlantısı testleri.

## Güvenli ortak plan sözleşmesi
Bir JSON dosyasında aşağıdaki alanlar gereklidir; kaynak kodu veya özel GitHub deposu erişimi gerekmez:

```json
{
  "schema": 1,
  "kind": "packpilot-local-binary-exe-build",
  "app_id": "packpilot",
  "candidate_zip": "C:/.../PackPilot-...-binary-candidate.zip",
  "candidate_manifest": "C:/.../PackPilot-...-binary-candidate.json",
  "candidate_signature": "C:/.../PackPilot-...-binary-candidate.json.sig",
  "pinned_public_key": "C:/.../trusted-public.pem",
  "signing_private_key": "C:/.../signing-private.pem",
  "output_dir": "C:/.../empty-output-dir",
  "publisher_thumbprint": "40_HEX_CHARACTER_CERTIFICATE_THUMBPRINT"
}
```

Windows'ta önce `py -3 tools/binary_patch_release_bridge.py inspect --plan PATH.json` ve ardından açık onayla `py -3 tools/binary_patch_release_bridge.py build --plan PATH.json --confirm-local-build` çalıştırılabilir. Çıktı **yalnızca `--self-check` destekleyen ve kurulum yapmayan** Authenticode imzalı Windows EXE'dir. Çıktının imzalanabilmesi için kurulu `PyInstaller`, `signtool.exe` ve gerçek sertifika gerekir.

## Kalan işler / kabul sınırları
- Bu sürümde Yayın Merkezi'nin **tek bir ekranındaki** düğme bağlandı. Otomatik ve Uzman Modu aynı API/CLI'yi kullanabilecek, ancak henüz bu modlarda yeni buton veya otomatik tetikleme **eklenmedi**; Otomatik Mod'un tek ana işlem butonu düzeni korunuyor.
- EXE'nin kurulu PackPilot'u güncelleme yetkisi halen **yok**. İşlem/rollback ve gerçek uygulama açılışı Windows kabulünde ayrıca çalıştırılmalı.
- Yayın Merkezi'ndeki yerel çıktı, mevcut GitHub taslak/yayın zincirine **eklenmez**; otomatik yayın iddiası yok.
- Eski Setup'ın kurulmuş dosyalarla bağımsız eşleşmesi burada kanıtlanmış sayılmaz.
- `r402` tam regresyon ve Windows kabulü ertelendi.

## Test
`python -m pytest -q tests/test_r401_binary_patch_release_bridge.py tests/test_r400_binary_patch_exe.py tests/test_r397_signed_inventory_patch.py tests/test_r386_binary_patch_candidate.py tests/test_r358_signed_patch_exe.py` → **38 passed** (Linux/Python). Önceki daha geniş alt süreç grubu ortamda zaman aşımına uğradı; başarılı sayılmadı.

---

## R402_ORTAK_YAMA_EXE_ARAYUZ_BAGLANTISI.md

# r402 — Otomatik, Uzman ve Yayın Merkezi için ortak Yama EXE yolu

## Gerçekleştirilen değişiklikler

- `local_binary_patch_ui.py`: PackPilot uygulama kimliği, etkin işlem denetimi, yerel JSON planı seçimi, mevcut `read_build_plan` ile imzalı aday doğrulaması ve açık kullanıcı onayını tek noktaya toplar.
- Otomatik Mod: `Yalnızca Yama EXE` seçeneği, doğrulanmayan genel paket üretimine veya Tam Setup'a geçmeden ortak yerel Yama EXE yolunu açar. Sadece operatörün açıkça seçtiği planla çalışır; otomatik eski sürüm keşfi ve tek tuşla yama üretimi henüz bağlanmamıştır.
- Uzman Modu: Yayın aşamasındaki ileri araçlarda `İmzalı Yama EXE Üret…` düğmesi ortak yolu çağırır.
- Yayın Merkezi: Daha önce kendi içinde kopyaladığı plan ve onay işlemleri ortak kodu çağıracak biçimde sadeleştirildi; ayrıca Yayın Merkezi uygulama seçimi aktif uygulamayla aynı olmak zorundadır.
- r401 kaynak testi, güvenlik kapısını koruyan ortak mimariye uygun olarak güncellendi. r402'ye ait kaynak ve fail-closed testler eklendi.

## Sınırlar ve kalan işler

- Üretilen EXE hâlâ imzalı **doğrulama EXE'sidir**, kurulu PackPilot dosyalarını değiştirmez.
- Kaynak kodu özel depoda kalır. Kurulum, gerçek PackPilot açılış onayı, otomatik eski yayın keşfinden doğrudan üretim, Windows Authenticode/EXE kabulü ve tam regresyon tamamlanmadı.
- Hiçbir yeni GitHub taslağı, resmî yayın veya kurulum izni eklenmedi.
- Önceden doğrulanmış imzalı yerel üretim planının açıkça seçilmesi gerekir.

## Testler

- r395, r396, r397, r400, r401 ve r402 ile ilgili **45 seçili Python testi geçti**.
- Geniş r395–r402 toplu test denemesi alt süreç beklemesi nedeniyle tamamlanmadı; sonuç başarılı olarak raporlanmadı.
- Windows 11 / PySide6 arayüzü ve gerçek EXE derlemesi burada test edilmedi.

## Windows hedefli test

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests\test_r401_binary_patch_release_bridge.py tests\test_r402_shared_binary_patch_ui.py tests\test_r400_binary_patch_exe.py
```

Bu testler canlı Windows güncelleme kabulü yerine geçmez.

---

## R403_R407_BIRLESIK_GELISTIRME_DURUMU.md

# PackPilot r403–r407 birleştirilmiş geliştirme teslimi

## Bu pakette **gerçekten uygulanan** işler

- `packpilot_auto_patch_pipeline.py`: Yayın listesinden önceki yayımlanmış PackPilot sürümünü seçer. Etiket, yayın durumu, doğru yayın deposu, eski Setup EXE, mevcut Ed25519 güncelleme manifesti ve Setup'a bağlı ikinci Ed25519 dosya envanterini denetler. Doğrulamaları geçen eski sürümün dosya hashlerini yeni derlemeyle karşılaştırıp `build_from_signed_baseline` üzerinden **kurulum yapmayan** imzalı EXE/DLL/PYD yama adayı üretir. İsteğe bağlı olarak Windows üzerinde, mevcut r400 üreticisiyle **doğrulama amaçlı** Yama EXE oluşturur. Özel kaynak deposunu okumaz, uzaktan yayın yapmaz.
- `tools/create_auto_binary_patch.py`: `--confirm-local-build` gerektiren yerel komut satırı bağlantısı. GitHub kimlik bilgileri CLI tarafından yönetilir; araç token kaydetmez.
- `packpilot_combined_release_preflight.py`: İmzalı Setup ve yan envanteri doğrular; isteğe bağlı Yama EXE için Ed25519, SHA-256, sürüm, imzacı ve Windows Authenticode doğrulamasını şart koşar. Mevcut `installation_enabled=false` sözleşmesini sürdürür. `publication_authorized=false` döndürür.
- `tests/test_r403_auto_patch_pipeline.py` ve `tests/test_r406_combined_release_preflight.py`: geçerli ve sahte imzalar, eksik yan envanter, değiştirilmiş Setup, eski sürüme dönmeme, yeni dosya eklenmesi ve imzacı kontrolü senaryoları.

## Tamamlanmamış ve üretime geçişi engelleyen noktalar

1. **Gerçek kurulu PackPilot'a yama uygulama YOK.** r400 EXE yalnızca `--self-check` ve doğrulama penceresi sunuyor. Önce ayrı, imzalı *kuruluma yetki veren* sözleşme, kilitli dosya/izin yönetimi ve Windows kabulü gereklidir. r386–r403 imzalı yama adaylarının `installation_enabled=false` alanı **asla** sessizce değiştirilmemelidir.
2. **Gerçek PackPilot açılışı ve otomatik rollback kabulü YOK.** r399 yalnızca ayrı sağlık kontrol sürecini/izole kopyayı doğrular.
3. **GitHub'a birleşik taslak yükleme/yayın YOK.** r406 katmanı yalnızca yerel ön kontrol yapar; gerçek kurulabilir Yama EXE hazır olmadan onu güncelleme varlığı olarak yayımlamaz.
4. **Windows 11 kabulü ve 4.059+ tam regresyon YOK.** Mevcut yürütme ortamı Linux, Windows EXE/Authenticode ve PySide6 kullanıcı arayüzünün gerçek kabulü burada doğrulanamaz. Kapsamlı alt süreç testi bu ortamda zaman aşımına uğradı.
5. Eski Setup'ın içindeki dosyaların imzalı envanteri birebir temsil ettiğine dair Windows üzerinde **bağımsız kurulum içeriği** kanıtı ayrıca zorunludur. İmzalı yan envanter tek başına bu kanıtın yerine geçmez.

## Seçili test kanıtı

`python -m pytest -q tests/test_r395* tests/test_r396* tests/test_r397* tests/test_r400* tests/test_r401* tests/test_r402* tests/test_r403* tests/test_r406*` → **53 passed** (Linux/Python). Bu sonuç tam regresyon veya Windows kabulü değildir.

## Windows'ta kullanılabilecek yerel üretim komutu

Önceki yayın dosya envanteri varsa ve yeni sürümün **gerçek derlenmiş kurulum dosyaları** `new_root` içinde hazırsa:

```powershell
.\.venv\Scripts\python.exe tools\create_auto_binary_patch.py `
  --repo OWNER/RELEASES --version 1.3.25 `
  --new-root "C:\...\new-frozen-files" `
  --private-key "C:\...\publisher-private.pem" `
  --public-key "C:\...\trusted-public.pem" `
  --output "C:\...\patch-output" --confirm-local-build
```

EXE üretimi ayrıca `--build-exe --publisher-thumbprint ABCD...` (40 haneli gerçek Authenticode sertifika parmak izi) ile istenebilir. Bu EXE **yalnızca doğrulama yapar, kurulum yapmaz**. Özel anahtarı ZIP veya GitHub deposuna eklemeyin.

## Kabul kararı

**DEVELOPMENT / NOT RELEASE-READY.** İmzalı yama hazırlama otomatikleşti, birleşik yayın varlıklarının doğrulanması eklendi. Fakat kullanıcının istediği kendi kendini güvenle güncelleyen, çift tıklanabilir **kurulum yapan** Yama EXE henüz teslim edilmedi. Bu belge veya test sonuçları böyle bir iddia üretmez.

---

## R408_IMZALI_KURULUM_IZNI_VE_WINDOWS_KABUL_KAPISI.md

# PackPilot r408 — İmzalı kurulum izin belgesi ve Windows kabul kapısı

## Gerçekten eklenenler

- `binary_patch_install_permit.py`: r386/r397 tipindeki Ed25519 imzalı ikili yama adayının değiştirilmemiş arşiv, manifest ve imza SHA-256 değerlerini, uygulama kimliği ve taban/hedef sürümlerini aynı yayıncı Ed25519 anahtarına bağlı ikinci bir **imzalı izin belgesi** olarak hazırlar ve doğrular. Bu belge `authorization=windows-install-candidate-only` taşır, tek başına kurulum yetkisi vermez.
- `windows_binary_patch_install_gate.py`: Windows canlı kurulumunun hâlâ karşılaması gereken süreç kimliği, kapanış, dosya kilidi, kurulu uygulama kimliği, kurulu sürüm, Authenticode, gerçek sağlık onayı, kurtarma ve açık operatör onayı kanıtlarını raporlayan **salt okunur kabul kapısı**. Mevcut `installation_enabled:false` adayını kurulum yetkisine dönüştürmez.
- İki yeni test dosyası: imza/değişiklik/yanlış aday reddi ve eksik Windows kabul koşulları.

## Gerçek durum ve kesin sınırlar

**Bu r408 teslimi henüz canlı kurulum yapan Yama EXE değildir.** r400 ikili Yama EXE hâlâ salt okunur doğrulama penceresidir. Orijinal yama adayı `installation_enabled:false` kalmıştır. Yeni izin belgesi kuruluma hazırlanmış imzalı adaydır; kurulum yürütücüsünün güvenle devreye alınması için tek başına yeterli değildir.

Kalan zorunlu işler: bağımsız Windows kurulum/rollback işleminin gerçek kurulu uygulama üzerinde kabulü, imzalı yetki belgesinin Windows Authenticode ve gerçek uygulama/versiyon kanıtlarıyla ilişkilendirilmesi, dosya kilidi / yükseltme / yeniden açılış / sağlık onayı / kesinti geri alma uygulaması, birleşik yayın akışına bağlanması ve Windows tam regresyonu. Anahtarları kullanıcı kaynak ZIP'i içine eklenmez. Kurulu PackPilot dosyalarına yazılmadı, GitHub'a yayın yapılmadı.

## Testler

Hedefli testler: `python -m pytest -q tests/test_r408_binary_install_permit.py tests/test_r408_windows_binary_install_gate.py tests/test_r386_binary_patch_candidate.py` => **26 passed**.

Ek kontrol: `python -m pytest -q tests/test_r408_windows_binary_install_gate.py tests/test_r390_windows_binary_patch_preflight.py tests/test_r386_binary_patch_candidate.py` => **32 passed**.

Geniş eski r386–r408 test grubu bu Linux ortamında zaman aşımına uğradı; başarı kabul edilmedi. Gerçek Windows 11 kabul testi yapılmadı.

## Öncelikli devam adımı

İmzalı izin sözleşmesi ile ayrı yürütücüyü bağlayıp gerçek Windows kurulumuna ilişkin kapalı devre kabul senaryosunu uygulamak. Windows'ta eski ve yeni PackPilot derlemeleri, Authenticode ile imzalı yürütücü ve gerçek uygulama sağlık sinyali olmadan canlı kurulum açılmamalıdır.

---

## R409_IMZALI_IZIN_HARICI_PROVA_KOPRUSU.md

# PackPilot r409 — İmzalı izin ve harici yama provası

## Uygulanan değişiklikler

- `permit_bound_patch_acceptance.py`: r408 Ed25519 imzalı izin belgesi ve r386 imzalı yama adayını **aynı arşiv/manifest/imzaya** bağlayarak doğrular. Önce eski sürümün gerçek dosya SHA-256'larını karşılaştırır; ardından r398 harici süreç aracıyla **yalnızca bağımsız kopyada** değişiklik ve ikinci harici süreçle sağlık provası/geri alma yapar.
- `tools/test_permit_bound_patch_r409.py`: aynı akışın parametreli komut satırı denetleyicisi. Kurulu PackPilot'a yazan `--install` seçeneği bulunmaz.
- `Test-Imzali-Yama-Izin-Kabul-r409.ps1`: Windows'ta hedefli doğrulama betiği.
- `tests/test_r409_permit_bound_acceptance.py`: imza değiştirme, yanlış temel sürüm, kesinti ve geri alma dahil sekiz test.

## Sınırlar

- Bu teslim **kurulu uygulamanın canlı güncellenmesini yapmaz**. `installation_enabled=False`, `windows_live_install_accepted=False` ve `publication_authorized=False` sonuçları korunur.
- Sağlık onayı simülasyondur. Gerçek PackPilot EXE açılış protokolü ve Windows Authenticode kurulumu kabul edilmeden canlı dosya değiştirme açılmaz.
- Windows yerel uygulama/kurulum kabulü burada yapılmadı. Kaynak kodu kullanıcı tarafından Windows üzerinde ayrıca test edilmelidir.

## Windows'ta test

`powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Test-Imzali-Yama-Izin-Kabul-r409.ps1 -RunRelatedRegression`

## Sonraki gerçek kritik geliştirme

Bu imzalı kabul kanıtını Windows'a özel dış kurulum yürütücüsünün kalıcı journal/backup/rollback işlemine bağlamak; Windows gerçek EXE açılış sağlık onayını ve Authenticode doğrulamasını uygulamak; sonrasında temiz sanal makine üzerinde end-to-end kabul ve tam regresyon.

---

## R410_TUM_UYGULAMALAR_CANLI_TEST_AYRINTI_GUNLUGU.md

# r410 — Tüm uygulamalarda canlı test ve derleme ayrıntıları

## Sorun
MediaSist testinde `Test komutu 1/1: python.exe` ve nokta tabanlı pytest ilerlemesi (`..... [8%]`) görünüyordu. `profile_test_cli.execute()` test alt sürecini `capture_output=True` ile çalıştırdığı için gerçek çıktı komut bitene kadar bekliyordu. Python test reçeteleri `-q` seçeneğiyle tekil test adlarını gizliyordu.

## Değişiklikler
- `profile_test_cli.py`: Gerçek test alt süreçleri birleşik stdout/stderr üzerinden satır satır canlı aktarılır. Test hatası ve çıkış kodu aynen korunur. Testin komut/aşama adı açıklayıcı ve hassas argümanları göstermeyen biçimde yazılır. CLI çıktısı `flush=True` ile üst işçi sürecine anında iletilir. Testlerde kullanılan sahte `runner` sözleşmesi değiştirilmedi.
- `test_recipes.py`: Python/pytest test tarifi `-q` yerine `-v` kullanır. Böylece `tests/test_x.py::test_y PASSED/FAILED` gibi gerçek test adları görünür.
- `packpilot_package.py`: PackPilot'un kendi paketleme testi de `-v` kullanır.
- `tests/test_profile_test_cli.py`: Canlı çıktı, komut bitmeden görüntüleme, hata çıktısı ve pytest komut tercihi için regresyon testleri.

Node/npm, .NET, Maven, Gradle, Rust, Go ve CMake test komutlarının mevcut gerçek stdout/stderr mesajları da artık canlı aktarılır. **Alt araç yalnızca nokta/özet basıyorsa onun üretmediği test adları uydurulmaz.**

## Güvenlik ve sınırlar
- Test başarısını gösteren kanıt/çıkış kodu değiştirilmedi, güvenlik ve yayın onayı kontrolleri gevşetilmedi.
- Gerçek Windows PySide6 arayüzü bu Linux ortamında çalıştırılmadı.
- 51 seçili test geçti; tam regresyon değildir.
- Ek bir test grubu içindeki GUI smoke testi PySide6 eksikliği, CMake/Windows PE testi ise Windows'a özgü örnek yüzünden bu ortamda başarısız oldu; r410 işlevinin başarısı olarak sayılmadı.

## Windows doğrulaması
Kaynak klasöründe:

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_profile_test_cli.py tests/test_journal_diagnostics_133.py tests/test_build_recipes.py
```

MediaSist'i yeniden derleyip **Ayrıntılı Günlük** açıldığında komutun ve varsa tekil test isimlerinin canlı göründüğünü doğrulayın. Tam regresyon ve gerçek Windows kabulü ayrıca yapılmalıdır.

---

## R411_KAYNAK_TURUNE_OZEL_GUNLUK_VE_TEK_NUMARA.md

# r411 — Kaynak türüne özel işlem günlüğü ve tek sıra numarası

## Davranış
- Uzman Modu > Kaynak Yönetimi ekranına girildiğinde işlem günlüğü otomatik açılmaz; geçmiş test aşamalarının olayları Kaynak Yönetimi için sahte alt işlemler oluşturamaz.
- Gerçek işlemin başladığı kaynak türüne göre başlıklar farklıdır:
  - GitHub: GitHub deposu ve uygulama seçimi; commit/depo bütünlük doğrulaması; depo içindeki uygulama hedefi.
  - Yerel kaynak: yerel dosya veya klasör seçimi; kaynak kopyası / SHA-256 doğrulaması; yerel giriş dosyası veya uygulama hedefi.
- Kaynak türü bilinmiyorsa kaynak alt işlemi planı üretilmez.
- Başlıklar işlem durumu uydurmaz. Başarı/başarısızlık yalnızca gerçek iş olayları ve doğrulanmış aşama kanıtlarından gelir.
- Aşama satırında sıra numarası yalnızca soldaki `StageStatusLabel` tarafından boyanır; başlık aynı numarayla tekrar başlamaz.
- Eski işlemler kayıt olarak korunur; yeni kaynak kimliğinin altına başka işin başarılı kayıtları aktarılmaz.

## Test ve kabul sınırı
- 55 ilgili Python testi başarıyla çalıştı, 0 başarısız.
- Bu ortamda PySide6 bulunmadığı için Windows GUI kabulü ve tam regresyon çalıştırılmadı.
- Windows'ta GitHub ve yerel kaynak seçimini ayrı ayrı, önce boş günlük; sonra gerçek iş başladığında ayrı başlıklarla kontrol edin.
- Canlı Yama EXE kurulumu ve GitHub yayınlama yetkisi bu değişiklik kapsamında açılmadı.

---

## R412_OLCULEN_ASAMA_YUZDE_VE_DUYARLI_GUNLUK.md

# r412 — Ölçülen alt işlem yüzdesi ve duyarlı günlük yerleşimi

## Hedef

Tüm uygulamalar ve modlar için ortak İşlem Günlüğü'nde aktif satırın yalnızca doğrulanmış tamamlanan/toplam sayacıyla yüzdelendirilmesi; 1–5 alt işlemin iç kaydırma gerektirmeden görünmesi; Ayrıntılı Günlük alanının mevcut yüksekliği kullanması.

## Yapılanlar

- `journal_responsive_metrics.py`: Qt'dan bağımsız, test edilebilir satır yüksekliği, ayrıntı alanı yüksekliği ve ölçülen ilerleme hesapları.
- `main.py`: aşama sayısına göre yükseklik; ayrıntı görünümünün sabit 52px yerine kullanılabilir alanı kullanması; ölçümlerin yalnızca eşleşen aktif alt işleme yansıtılması.
- `operation_journal_setup.py`: teknik günlükte 180px maksimum sınırı kaldırıldı; 5 aşamanın sığabileceği panel başlangıcı.
- `workflow_substep_journal.py`: aşama satırlarına gerçek `stageRoute`/`stageKey` kimlikleri bağlandı; iç yükseklik aşama sayısına göre hesaplandı.
- `main_workflow_actions.py`: doğrulanmış `PACKAGING_PROGRESS` sayaçlarının kaynak kopyalama, test ve derleme adımlarına bağlanması. Bilinmeyen aşama veya toplam yoksa yüzde üretilmez.
- `worker_operation_start.py`: her yeni işte ekran yüzdeleri sıfırlanır; önceki işin yüzdesi taşınmaz.
- Yeni r412 testleri; eski 118px sabit yükseklik beklentisi içeren üç test yeni dinamik sözleşmeyi kontrol edecek şekilde güncellendi.

## Sınırlar

- Dosyaların tamamının kopyalanması, o alt işlemin tüm imza/son doğrulamalarının bittiğini kanıtlamaz; aktif adım için %99 tavanı kullanılır. Gerçek doğrulanmış başarı tamamlandığında %100 olur.
- Harici test motoru veya derleyici tamamlanan/toplam ölçümü üretmiyorsa tahmini yüzde yazılmaz. Genel süre ile yüzdelik türetilmez.
- Kaynak, test ve derleme dışındaki alt işlemlere kanıtsız yüzdelik aktarılmaz. Daha fazla motorun gerçek ölçüm üretebilmesi ayrı entegrasyon gerektirir.
- Windows 11/PySide6 kabulü bu Linux ortamında çalıştırılmadı. Windows kaynak klasöründe `Test-r412-Gunluk-Kabul.ps1` ile doğrulanmalı.
- Canlı Yama EXE kurulumu / yayın yetkisi açılmadı; tam regresyon çalıştırılmadı.

## Test

78 seçili Qt dışı Python testi geçti, 0 başarısız. `python -m compileall` başarılı.

---

## R413_CANLI_GUNLUK_PERFORMANS.md

# r413 — Canlı test günlüğü aktarım performansı

## Değişiklik

- `main.py`: `PackageWorker` gerçek GUI işleri için çıktıları en fazla 64 satırlık veya yaklaşık 75 ms'lik gruplarla yeni `lines` Qt sinyali üzerinden aktarır. Doğrulama/teslim/iptal davranışı aynı kalır; her satır sırayla `_worker_line()` üzerinden geçirilir. Doğrudan `PackageWorker` kullanımında geriye uyumlu `line` sinyali korunur.
- `worker_operation_start.py`: sadece gerçek GUI işlerinde toplu aktarımı açar; olayları GUI işleyicisine sıralı verir.
- `worker_output_batch.py`: Qt'dan bağımsız kayıpsız satır gruplama; son grup tamamlanmadan önce boşaltılır.
- `tools/benchmark_log_batching.py`: 100.000 örnek satır için olay sayısını ve gruplama ek yükünü ölçen **mikrobenchmark**. Bu araç MediaSist test çalışma süresini ölçmez.
- `Test-r413-Gunluk-Performans.ps1`: Windows'ta hedefli testleri ve taşıma mikrobenchmarkını çalıştırır.

## Sınırlar ve sonraki ölçüm

- Alt süreç pytest komutu, çalışma ortamı, test keşfi, kaynak kanıtı ve bütünlük kontrolleri değiştirilmedi; test atlanmadı.
- Qt olay sayısının azalması, gerçek testlerin mutlaka hızlanacağı anlamına gelmez. Testlerin kendi süresi, disk I/O veya satır başına arayüz işleme maliyeti baskın olabilir.
- Windows/PySide6 gerçek karşılaştırması için **aynı commit, aynı sanal ortam, aynı test komutu ve aynı çalışma dizini** kullanılarak doğrudan komut süresi ile PackPilot içi test süresi ölçülmeli. Önceden başarılı test kanıtının yeniden kullanılması bu değişiklikte etkinleştirilmedi.
- Tam regresyon ve Windows kabulü ertelendi. Canlı Yama EXE kurulum/yayın kilitleri değişmedi.

## Hedefli test

38 ilgili test geçti, başarısız yok (Linux, PySide6 olmadan). Windows 11 GUI kabulü yapılmadı.

---

## R414_DOSYA_VE_TEST_BAZLI_OLCULEN_ILIERLEME.md

# r414 — Dosya ve test bazlı gerçek ilerleme

## Amaç
MediaSist'in kendi test çalıştırıcısında görülen `[20/163] %12 test_x.py`, `GEÇTİ: test_x.py | test=2 | sure=... | kod=0 | son_test=...` biçimini tanıyıp gerçek tamamlanan iş sayısından ilerleme hesaplamak; aynı zamanda standart pytest'in tek süreçli hızlı test çalıştırmasını bozmadan dosya/test sayısını göstermek.

## Uygulama
- `native_test_progress.py`: kaynak uygulamanın dosya bazlı test çıktısını salt okunur ayrıştırır. Başlangıç satırı (`[n/N]`) tamamlanma sayılmaz; yalnızca eşleşen başarı/hata sonucu gelince tamamlanan dosya sayısı artar. `test=`, `son_test`, dosya adı ve gerçek başarısızlık sonuçları korunur. Yanlış dosya, tekrar sonuç ve geçersiz sayaçlar ilerleme üretmez.
- `profile_test_cli.py`: mevcut seçilen test komutunu değiştirmeden gerçek çıktı satırlarını korur; tanınan yerel format için ayrıca `PACKAGING_PROGRESS` olayı oluşturur. Yeni komut, ek test süreci veya erken başarılı sayma yok.
- `packaging_test_progress.py`: standart pytest'te toplama aşamasından alınan **gerçek test ve dosya sayısını** izler; dosya yalnızca o dosyadaki tüm testlerin bitmesiyle tamamlanır. `PACKAGING_PROGRESS` aynı kalır, `files_completed`, `files_total`, `last_test` alanları eklenir.
- `main_workflow_actions.py` ve `main.py`: `tests` ve `files` sayaçlarını arayüzde gösterir, pytest için `Dosya x/y` bilgisini ekler; son test adı ipucunda tutulur.
- `tests/test_r414_native_file_progress.py`: örnek MediaSist çıktıları, başarılı/başarısız sonuç, sahte tamamlanmayı reddetme ve pytest dosya sayacı testleri.

## Performans kararı
Ekrandaki test çalıştırıcısının dosya başına ayrı Python süreçleri açmasının **daha hızlı olduğu kanıtlanmış değildir**. r414 bu yüzden pytest'in tek süreçte çalışma yöntemini dosya başına işleme çevirmiyor. Gerçek süre karşılaştırması aynı kaynak, Python, bağımlılık, komut, çalışma dizini ve önbellek koşullarıyla Windows'ta yapılmalı. MediaSist'in özel test çalıştırıcısı **zaten seçili komutsa** çıktısı ayrıştırılır; PackPilot bu özel komutu kendiliğinden keşfedip çalıştırmaya başlamaz.

## Testler
- Hedefli ilişkili Python testleri: **78 geçti, 0 başarısız**.
- Daha geniş Linux grubunda: **85 geçti, 2 atlandı, 1 platforma bağlı CMake Windows PE örnek testi başarısız** (`Windows MZ başlığı eksik`). Bu başarısızlık giderilmiş sayılmadı.
- Windows/PySide6 görsel kabulü ve tam regresyon bu ortamda yapılmadı.
- Yama EXE canlı kurulum / yayın kilitleri değişmedi.

---

## R415_WINDOWS_TAM_REGRESYON_19_HATA_DUZELTME.md

# r415 — Windows tam regresyondaki 19 hata için düzeltme adayı

## Kaynak: Windows r413 tam regresyonu
`regresyon-20261122-204746-028.log`: 4.181 toplanan, 4.159 geçti, 19 başarısız, 3 atlandı, 4 uyarı, 8 alt test; 1059.72 saniye. Test sürümü r413'tür. r415 r414'ün üzerine kurulmuştur ve r414 canlı dosya/test bazlı yüzde ile r413 toplu günlük aktarımını korur.

## Değişiklikler

### Uygulama davranışı
- `release_center_panel.py`: kullanıcının Yayın Merkezi iç sayfaya açık geçişi, girişte bekleyen gecikmiş ana sayfa yenilemesi tarafından bozulmaz. Gecikmiş yenileme token'ı sadece açık iç sayfa geçişinde iptal edilir; açık yayın onayları değiştirilmez.
- `expert_profile_actions.py` ve `main.py`: tamamlanmış işin tanılama günlüğü açıkken sonradan ulaşan salt-okunur kaynak önizleme olayları kayıtların sahipliğini devralmaz.

### Test izolasyonu ve gerçek güvenlik denetimleri
- `test_output_paths_ui.py`: mevcut Windows kullanıcısının kayıtlı global çıktı hedefi yalnızca bağımsız testte yalıtılır; global çıktı tercihinin üretim önceliği değişmedi.
- `test_r385_self_update_planner.py` ve `test_r345_verified_delivery_evidence.py`: Windows NTFS'de iki farklı büyük/küçük harfli dosya fiziksel olarak oluşturulamadığı için çakışma envanteri testte simüle edilir. **Üretim yol çakışması reddi kaldırılmadı.**
- `test_r334_delta_windows_bridge.py`, `test_r340_delta_restart_watchdog.py`: Windows'ta gerçek işletim sistemi işlemi denetlenemiyorsa OSError ile güvenli reddetme; POSIX'te RuntimeError ile reddetme denetlenir. Canlı delta kurulumu açılmaz.
- `test_r343_signed_code_architecture.py`: kod katmanı başlangıç testi, tüm GUI regresyonunda daha önce yüklenmiş `main` modülünü güvenli biçimde geçici olarak testin kapsamı dışına alıp sonunda geri koyar. Üretimde erken yükleme şartı korunur.

### Eskimiş kaynak sözleşmeleri
- Uzman aşamaları, işlem günlüğü, yenilenen kompakt günlük boyutları, Yayın Merkezi sürüm filtreleri ve yayıncı ayarları için eski mutlak AST/hash/sabit piksel beklentileri mevcut modüler mimarideki işlevsel kontrollerle değiştirildi. Kaynak, imza ve yayın yetki sınırları kaldırılmadı.
- Ayrıntılı günlük açıldığında panelin r412 itibarıyla büyümesi beklenir; arayüz testi 2px sabit büyüklük yerine yüksekliğin pencereyi aşmamasını ve ayrıntı alanının gerçekten genişlemesini kontrol eder.

## Doğrulama
- Linux/Python ortamında 98 hedefli test geçti, 0 hata. Aynı kapsamda `compileall` başarılı.
- PySide6 yüklü olmadığından Windows GUI davranışı bu ortamda çalıştırılamadı. `Test-r415-Windows-Hedefli-Regresyon.ps1` Windows'ta 19 başarısız testin her birini yeniden çalıştırmak için eklendi.
- **Tam Windows regresyonu ve Windows Qt kabulü r415 için henüz geçmedi.** Kaynak geliştirme adayıdır; kurulum/yayın otomasyonu ve canlı Yama EXE güvenlik kapıları kapalıdır.

---

## R416_PROJE_TESTI_900_SANIYE_SINIRI_KALDIRILDI.md

# r416 — Proje testi 900 saniye varsayılan zaman aşımı kaldırıldı

- Python dahil ortak proje test tariflerinde 15 dakikalık varsayılan sınır kaldırıldı.
- `PILOTAGE_PROJECT_TEST_TIMEOUT` açıkça verilirse isteğe bağlı üst süre uygulanır (1–86400 saniye).
- `process_tree` zaman aşımı olmayan çağrıları destekler; kullanıcı iptali ve süreç ağacı temizliği devam eder.
- 120 saniye çıktı yok uyarısı bir sessizlik gözlemidir; otomatik test başarısızlığı değildir.
- Bağımsız derleme, imzalama ve yayın için güvenlik sınırları değiştirilmedi.
- Hedefli Linux/Python testleri: 30 geçti, 0 başarısız. Windows GUI ve tam regresyon yapılmadı.
- Bu geliştirme test komutu/ortam eşdeğerliği sorununu tek başına çözmez.

---

## R417_ORTAK_TEST_VE_CANLI_ISLEM_GUNLUGU.md

# r417 — Ortak test yürütücüsü, son Windows regresyonu ve canlı işlem bilgisi

## Ortak test sistemi
- Python/pytest, projede açıkça bildirilmiş test betikleri ve diğer teknoloji test tarifleri aynı `shared_test_execution.run_project_test` üzerinden, süreç ağacı sahipliği, canlı stdout/stderr, çıkış kodu, iptal ve isteğe bağlı süre sınırıyla çalışır.
- Önce `packpilot-tests.json` gibi açıkça tanımlanmış, SHA-256 ile kaynak girdilerine bağlanan test tarifi seçilir; bu yoksa mevcut teknoloji tarifleri kullanılır. Rastgele betik otomatik çalıştırılmaz.
- Çalışma klasörü, kullanılan yorumlayıcı ve süre sınırı `PROJECT_TEST_RUNTIME=` teşhis olayıyla görünür. Kaynak kopyasında `.venv` yoksa yanlış bir yorumlayıcı varmış gibi gösterilmez.
- Varsayılan 900 saniyelik proje testi sınırı kaldırılmıştır. Kullanıcı iptali ve alt süreç kapatma kuralları korunur. 120 saniyelik çıktı sessizliği uyarıdır, test başarısızlığı değildir.
- Önceden doğrulanmış, aynı kaynağa bağlı test kanıtının yeniden kullanımı mekanizması korunmuştur.

## Canlı İşlem Günlüğü
- Kaynak dosya kopyalama, SHA-256 kontrolü, test komut numarası, pytest test adı, özel test yürütücüsünün test dosyası ve temizlik aşaması için gerçek worker satırlarından kısa aktif durum gösterilir.
- `operation_phase`, kompakt günlük başlığı ve ilerleme alt satırı aynı son gözlenen işi gösterir. Önceki işlemden kalan durum yeni işlemde sıfırlanır.
- Toplam yüzde yalnızca ölçülmüş iş verisinden gelir; zaman geçişi veya günlük satırı sayısı ile yüzde üretilmez.

## Windows tam regresyonundaki tek hata
- `tests/test_r174_dynamic_git_repositories.py::test_source_has_no_preloaded_project_files` artık `PACKAGE_FILES_SHA256.json` dağıtım envanterini inceler. Kullanıcının sonradan oluşan `local-state/projects.json` dosyasını silmez veya başarısızlık gerekçesi yapmaz.

## Doğrulama ve kalan kapılar
- Yeni ortak yürütücü, son hata, canlı durum ve profil test grubu: 34 PASS.
- Ek proje/journal gruplarında PySide6 gerektirmeyen 58 PASS; iki GUI odaklı test bu Linux ortamında `PySide6` kurulu olmadığı için doğrulanamadı.
- Windows PySide6 kabulü ve 4184 öğelik tam regresyon ayrıca çalıştırılmalıdır. Bu kaynak yayın yetkisi sağlamaz.

---

## R418_AKTIF_TEST_DURUMU_VE_SABIT_GUNLUK.md

# r418 — Aktif test aşaması ve aynı boyutta işlem günlüğü

## Düzeltilen sorunlar
- Proje testi başladığında `source_test` iki aşamalı iş akışı açıkça ikinci aşamaya geçer: başlık `Proje testleri çalıştırılıyor`, sayaç `Aşama 2 / 2` olur. Önceki kaynak kopyalama bayt sayacı silinir.
- Gerçek test satırları (`pytest`, proje test bağlamı, dosya bazlı test yürütücüsü) geldiğinde mevcut test adı alt durum satırına yansır. Tahmini veya zamana bağlı sahte yüzde üretilmez.
- Ayrıntılı günlük açılıp kapandığında dış jurnal yüksekliği değişmez. Dış panelin yüksekliği yalnızca aynı iş akışındaki aşama sayısına göre belirlenir; ayrıntılı kayıtlar içeride kaydırılır. Böylece 800×600 gibi küçük ekranlarda sayfa zıplamaz.
- Test başlamadan önceki SHA-256/source-copy görünümleri yeni aktif işe taşınmaz. İptal, test komutu, SHA-256 ve yayın güvenliği politikaları değiştirilmedi.

## Doğrulama
- `tests/test_r418_active_stage_and_fixed_geometry.py` eklendi.
- `tests/test_r412_measured_journal_and_layout.py` içindeki eski “ayrıntıda daha büyük olmalı” beklentisi kullanıcı tarafından istenen sabit boyut sözleşmesine uyarlandı.
- İlgili 60 pytest testi başarılı. Python modülleri derlendi.
- Linux ortamında PySide6 bulunmadığından Windows grafik arayüzü ve tam regresyon burada çalıştırılamadı. Windows kabulü gerekir.

## Windows kabul beklentisi
- `source_test` ikinci aşamada aktif test adı ve `Aşama 2 / 2` görünmeli; `5322728/5322728 bytes` gibi kaynak kopyalama bilgisi kalmamalı.
- Ayrıntılı günlük düğmesine basıldığında panelin dış genişliği ve yüksekliği değişmemeli; uzun kayıtlar panel içinde kaydırılmalı.

---

## R419_GUI_TEST_SUREC_IZOLASYONU.md

# r419 — Qt test süreç izolasyonu ve çıktı yönlendirme onarımı

## Kanıta dayalı teşhis

MediaSist r416 işlem günlüğü standart `python -m pytest -v tests update_tests` ile 440 testin tek Python sürecinde toplandığını ve `test_dual_studio_1.py` sırasında defalarca 120 saniyelik sessizlik yaşandığını gösteriyor. Windows'ta normal çalıştırıcının dosya bazında test yaptığı daha önce görülmüştü. Birden fazla testin aynı GUI süreç bağlamında çalıştırılması testler arası Qt durumu taşınmasına neden olabilir; gerçek Windows takılma nedeni bağımsız olarak henüz kanıtlanmış değildir.

## Düzeltilenler

- `test_recipes.py`: PySide6/PyQt/pytest-qt konfigürasyonu bulunan, en az iki test dosyalı Python kaynaklarında varsayılan pytest tarifini **dosya bazında izole** komutlara dönüştürür. Aynı test dosyaları çalıştırılır; her dosya için yeni Python/Qt süreci açılır. Kullanıcının açık, güvenli ve dosya özetiyle bağlı `packpilot-tests.json` tarifi her durumda önceliklidir. Normal Python ve diğer teknoloji tarifleri değişmez.
- `profile_test_cli.py`: aktif dosya adı, gerçek tamamlanan/toplam dosya sayısı, kesintisiz ilerleme ve başarısız dosyada durma. Yeniden deneme veya bir dosyayı sessizce atlama yoktur.
- `process_tree.py`, `shared_test_execution.py`: tüketici callback'i aynı satırı zaten üst günlüğe yazarken ikinci `print` yapılmaz. `echo` varsayılanı mevcut kod çağıranları için korunmuştur. `stdout/stderr` birleşik canlı akış ve alt süreç ağacının iptali korunur.

## Denetimler

- 79 ilgili Python testinin tamamı geçti. Ayrıca son kalan `test_r174_dynamic_git_repositories.py` ve aktif günlük testleriyle birlikte 14 test geçti.
- Kasıtlı başarısız test dosyası sonrasında sonraki dosyanın çalışmadığı, ilerlemenin yanlışlıkla artmadığı, sıradan Python projesinin tek pytest komutu ile kaldığı ve çift stdout oluşmadığı otomasyonla doğrulandı.
- Gerçek MediaSist uygulamasının Windows 11 üzerinde PySide6 ile çalıştırılması ve bütün PackPilot regresyonu **bu ortamda doğrulanmadı**. Bu sürüm geliştirme adayıdır; imzalama/yayın yetkisi vermez.

## Windows kabulü

`powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Test-r419-GUI-Test-Izolasyonu.ps1`

Sonrasında MediaSist aynı kaynakta önce normal test çalıştırıcısıyla, sonra PackPilot içinden denenmeli; test toplamı, test kapsamı, süreç başına süre ve sonuç kodları karşılaştırılmalı. Beklenmeyen fark ya da tekrar kilitlenme olursa tam günlük ve `PROJECT_TEST_CONTEXT/PROJECT_TEST_RUNTIME` satırları incelemeye alınmalı.

---

## R420_IZOLE_TEST_YARDIMCI_MODUL_IMPORT_DUZELTMESI.md

# r420 — Dosya bazlı pytest izolasyonunda yardımcı modül import düzeltmesi

## Windows günlüğündeki doğrulanmış hata

r419 MediaSist test günlüğünde 1–3/192 dosya tamamlanıyor. Dördüncü `tests/test_ass_preview_1.py` dosyasının pytest collection aşamasında `ModuleNotFoundError: No module named '_ass_preview_cases'` hatası oluşuyor (çıkış kodu 2). Test sonucu değil, izolasyonun modül arama bağlamını korumaması söz konusu.

## Düzeltme

- `shared_test_execution.py` içine `pytest_file_environment()` eklendi. Proje kökü ile mevcut, bağlantı olmayan `tests` ve `update_tests` dizinleri yalnızca alt test sürecinin `PYTHONPATH` ortamına ekleniyor. Önceden gelen `PYTHONPATH` korunuyor.
- `profile_test_cli.py`, yalnızca `pytest-file-isolated` modunda aynı güvenli ortamı bütün dosya komutlarına aktarıyor. Diğer test tariflerinin seçimi, dosya izolasyonu, testlerin sırayla çalışması, 900 saniye sınırının kaldırılmış olması ve iptal mekanizması değiştirilmedi.
- `tests/test_r419_gui_test_process_isolation.py` içine yardımcı modül importunu gerçekte yeni süreçte sınayan entegrasyon testi ve ortam izolasyonu testi eklendi.

## Doğrulama

`python -m pytest -q tests/test_r419_gui_test_process_isolation.py tests/test_r417_shared_test_execution.py tests/test_profile_test_cli.py tests/test_r174_dynamic_git_repositories.py tests/test_r417_active_operation_status.py` → **31 passed** (Linux/Python). Daha geniş bir test kombinasyonu çalıştırıldı ancak yürütme süresi sınırına takıldı, tam başarılı olarak raporlanmadı.

Gerçek MediaSist Windows 11 uçtan uca testi, 192 dosyanın tamamı ve PackPilot tam regresyonu henüz doğrulanmadı. Bu sürüm geliştirme adayıdır; imzalama ve yayın yetkisi vermez.

## Kabul

Windows'ta yeniden MediaSist proje testlerini başlatıp `test_ass_preview_1.py` dosyasının toplanmasını ve sonraki dosyalara geçilmesini doğrulayın. Farklı yardımcı modül veya fixture import hatası çıkarsa ilgili günlük üzerinden araştırılmalıdır.

---

## R421_PYTEST_KESFI_VE_KAPSAM_KORUMASI.md

# r421 — Tek seferlik pytest keşfi ve dosya bazlı kapsam koruması

## Windows MediaSist r420 günlüğü

192 ayrı dosyanın dördüncüsü olan `tests/test_ass_preview_1.py` import hatası olmadan yüklendi ancak pytest 0 test toplayarak çıkış kodu 5 verdi. `test_*.py` dosya adları test içerdiğini kanıtlamaz.

## Çözüm

- `pytest_collection.py`: Her izolasyon çalışmasının başında proje kökündeki tüm `tests` / `update_tests` dizinlerini pytest ile **bir kez** (`--collect-only -q`) toplar. Gerçek toplanan test node-id'lerini ve sayısını karşılaştırır; hatalı veya sıfır test keşfi başarısızdır.
- `profile_test_cli.py`: Yalnızca toplanmış test bulunan dosyaları ayrı pytest süreçlerine verir. 0 test içeren yardımcı dosyalar çalıştırma listesinde bulunmaz ama kaynak parmak izi ve değiştirme koruması kapsamındadır. Her başarılı alt süreçte beklenen test sayısı ile gerçek sonuç satırı sayısını doğrular; kayıp test başarı kabul edilmez.
- Keşif ve çalıştırma aynı güvenli alt süreç, izole çalışma kopyası ve Python import ortamını kullanır. İptal ve 900 saniyelik varsayılan sınırın kaldırılması korunur.
- GUI olmayan projelerin açık test tarifleri, npm, dotnet ve diğer araçlar değiştirilmedi.

## Doğrulama

Linux üzerinde `tests/test_r421_pytest_collection_coverage.py` ve `tests/test_r419_gui_test_process_isolation.py` toplam **11 test geçti**. Bazı çok geniş gruplarda bu çalışma ortamının süre sınırı nedeniyle tam sonuç alınamadı. MediaSist Windows 11, gerçek 192 dosya ve PackPilot 4.184 testlik tam regresyon burada çalıştırılmadı.

## Kabul koşulu

Windows'ta test günlüğünün `TEST_COLLECTION_COVERAGE` satırını, test dosyası sayısını, `test_ass_preview_1.py` yardımcı dosyasının gerekliyse atlandığını, geri kalan tüm keşfedilmiş testlerin eksiksiz yürütüldüğünü ve toplam süreyi doğrulayın. Keşif hatası varsa testler hiç çalıştırılmaz; hiçbir hata otomatik başarı sayılmaz.

---

## R422_GERCEK_WINDOWS_RUNNER_TEST_KESFI_DUZELTMESI.md

# r422 — Gerçek Windows test yürütücüsünde koleksiyon zorunluluğu

## Kanıtlanan kök neden

`profile_test_cli.execute()` r421'de `discover_isolated_commands()` çağrısını yalnızca `runner is None` iken yapıyordu. Oysa gerçek Windows `generic_exe.planned_project_checks()` her zaman özel `runner` enjekte ediyor. Bu nedenle MediaSist'de 192 dosya doğrudan koşuyor, sıfır test toplayan `tests/test_ass_preview_1.py` pytest kod 5 ile kesiyordu. Gerçek logda `TEST_COLLECTION_COVERAGE` yokluğu bu yolu doğruladı.

## Çözüm

- `profile_test_cli.py`: `pytest-file-isolated` modundaki bütün çağrı yollarında, özel runner olsa bile önce tüm test süiti tek kez toplanıyor; yalnızca gerçek test barındıran dosyalar çalıştırılıyor.
- `generic_exe.py`: Gerçek Windows ortak iş zincirindeki `planned_project_checks` ve `_managed_prebuild_tests` runner'ları, pytest koleksiyon ve test çıktılarını güvenli, iptal edilebilir alt süreç üzerinden `on_line` callback'ine aktarıyor. Canlı çıktı ikinci kez yazılmıyor.
- Gerçek yönetilen runner üzerinden toplanan vaka sayısı her dosyadaki tamamlanan pytest sonuç sayısıyla karşılaştırılıyor; kayıp test, boş koleksiyon, hata ve iptal başarı sayılmıyor.
- `tests/test_r422_injected_managed_pytest_collection.py`: Üç gerçek alt süreç regresyonu: yardımcı dosyayı atlama; başarısız testte durma; keşifte import hatasında tüm çalışmayı durdurma.

## Kanıt ve sınırlar

Linux Python 3.13.5/pytest 9 üzerinde yeni üç gerçek alt süreç testi **3 geçti**. Eski 11 testlik hedefli grubu çalıştırma girişimi ortamda tamamlanamadı; tam Windows MediaSist testi yapılmadı. Bunun üzerine varsayımsal 192/192 veya zaman kazancı raporlanmadı.

## Windows kabul kontrolü

Gerçek r422 çalışmasında önce `Test keşfi başlatıldı` ve `TEST_COLLECTION_COVERAGE` satırları gelmeli, `test_ass_preview_1.py` gerçekten test içermiyorsa bağımsız komut olarak geçmemeli. Keşfedilmiş testlerin toplamı ile icra edilen test sonuçları eşit olmalı. Toplam süre ve Windows iptal davranışı ayrıca doğrulanmalı.

---

## R423_GERCEK_TEST_YUZDESI_VE_SURE.md

# r423 — Gerçek test ilerlemesi ve süre

- Pytest keşfinde doğrulanan toplam test sayısı ilerleme paydasıdır.
- Her kesin PASSED/FAILED/SKIPPED/XFAIL/XPASS/ERROR satırı tamamlanan test sayısını artırır; dosya bazında yüzde sıfırlanmaz.
- Genel iş çubuğunun kaynak hazırlama ve diğer aşamalar için ağırlıkları korunur.
- Dosya bazlı süreç izolasyonu, kapsam karşılaştırması ve iptal korunur.
- `PROJECT_TEST_DURATION` gerçek monotonic süreyi dakika ve saniye olarak başarı/başarısızlık/iptal sırasında bildirir. Kaynak hazırlama süresi dahil değildir.
- Gerçek Windows MediaSist süresi burada doğrulanmamıştır.

---

## R424_1_TANILAMA_BASLATICI_ONARIMI.md

# r424.1 Tanılama başlatma düzeltmesi

- `Performans-Tanilamayi-Baslat.cmd`: ZIP çıkarıldıktan sonra çift tıklamayla başlatır, Windows PowerShell ile betiği çalıştırır, çıkışta pencereyi açık tutar. Yönetici izni gerekmez.
- `Test-Performans-Tanilama.ps1`: UTF-8 BOM; eksik Python tanılama dosyası ve klasör için görünür hata/çıkış.
- Asıl `performans_tanilama.py` ve PackPilot yürütücü modülleri değiştirilmedi.
- Windows'ta gerçek MediaSist kaynağı üzerinde çalıştırma doğrulanmadı; hata görülürse CMD penceresinin son satırları gerekli.

---

## R424_DUAL_STUDIO_PERFORMANS_TANILAMA.md

# r424 — MediaSist Dual Studio performans tanılama

## Amaç

`tests/test_dual_studio_1.py` dosyasındaki 10 testin doğrudan Windows'ta yaklaşık 55–60 saniyede, PackPilot içinde 573,68 saniyede tamamlanması bildirilmiştir. Nedeni doğrulanmamıştır.

## Deney tasarımı

- **A**: MediaSist'in özgün kaynağında seçili Python ve pytest ile çalıştırma.
- **B**: Aynı kaynağın güvenli kopyasında aynı yorumlayıcı, pytest parametreleri, PYTHONPATH düzeni ve ortamla doğrudan çalıştırma.
- **C**: B'nin kopyasında PackPilot `shared_test_execution.run_project_test()` ve `process_tree.run_owned_command_streaming()` üzerinden çalıştırma.
- Her denemede `-v --maxfail=1 --durations=0 --junitxml=<rapor>` kullanılır; test süresi wall clock (monotonic) ve JUnit test süreleri ayrı tutulur.
- Testler sırayla çalıştırılır. İlk başarısızlıkta veya 10 test yerine farklı sayıda test bulunursa ölçüm durdurulur.
- İzleme için `RAPOR.md`, yapılandırılmış `sonuc.json` ve her denemenin log/XML kayıtları sunulur.
- Kaynak kopyası geçici klasördedir; testin kendi kaynak üzerinde yaratabileceği olası yan etkiler önlenmez. Symlink'ler hata ile reddedilir.
- **Önemli sınır:** C, PackPilot'un gerçek süreç/çıktı taşıma yolunu kullanır, ancak tam masaüstü UI çizim döngüsünü ve bütün proje test tarifi keşfini çalıştırmaz. A/B/C benzerse tam uygulamanın GUI günlük çizimi ve eşzamanlı işlemler sonraki ölçüm için adaydır.
- Normal projeyi test etme, paketleme ve yayın yollarına dokunulmadı.

## Yerel doğrulama

Sentetik 10 pytest testinden oluşan MediaSist benzeri küçük bir proje üzerinde A, B ve C denemeleri 10/10 geçti; üç JUnit dosyası, rapor ve JSON üretildi. Gerçek Windows MediaSist performansı henüz ölçülmedi.

---

## R425_PROJEYE_OZGUN_TEST_MOTORU_VE_ORTAMI.md

# r425 — Projeye özgün test motoru ve ortamı (geliştirme adayı)

## Doğrulanan problem
MediaSist `tests/test_dual_studio_1.py`: Windows kullanıcısında proje `unittest` komutu 12 saniyede; aynı 10 test `pytest` ile yaklaşık 9 dakika 43 saniyede geçmiştir. Bu nedenle sırf `tests/` dizini bulunmasına dayanarak pytest dayatılması doğru değildir.

## Seçim
* Açık `packpilot-tests.json` mevcutsa önce o kullanılır (mevcut kontrol).
* MediaSist benzeri doğrulanmış Python `Test-Tam-Regresyon.py`/`test_full_regression.py` giriş noktaları için proje `unittest` regresyon motoru kullanılır. **Genel olarak her rastgele test betiği çalıştırılmaz.**
* Node proje tanımı ve tek, tutarlı lockfile için npm / pnpm / yarn / bun seçilir. Kurulu olmayan araç fail-closed; varsayım veya global kurulum yoktur.
* .NET `dotnet test`, Java Maven/Gradle test, Rust Cargo test, Go `go test ./...`, CMake configure/build/ctest preset üçlüsü proje yapılandırmasından seçilir; belirsiz seçim reddedilir.

## Ortam hazırlama
* Python requirements dosyaları güvenli biçimde okunur; testlerin interpreter'ı, bağımlılıklar ve manifest özetleri içerik anahtarlı, **kaynak dışında** `venv` önbelleğine bağlanır. Sistemin Python paketleri değiştirilmez.
* Paketin kurulum adımı varsa PackPilot yönetimindeki süreçte çalışır; kurulamazsa test geçirilmez. `pip --only-binary=:all:` doğrudan VCS/yerel script kurulumunu engeller.
* Node, .NET, Java, Rust, Go ve CMake kendi standart bağımlılık yönetimi, kurulum ve derleme önbelleklerini kullanır. **Tüm teknoloji ortamları için tek tip, değişmeden yeniden kullanılabilir ayrı sanal ortam henüz uygulanmış değildir.**
* Tanınmayan scriptler, güvenilir olmayan bağımlılık tanımları veya araç eksikliği otomatik olarak başka test motoruna geçirilmez; hata verir.

## Sınırlar ve kabul
17 seçilmiş Python regresyon testi geçti (`tests/test_r425_native_test_selection.py` ve `tests/test_r419_gui_test_process_isolation.py`); tam regresyon ve gerçek Windows/Node/Java/.NET/Cargo/Go/CMake entegrasyon çalışmaları yapılmadı. Mediasist'in kaynak komple testleri bu Linux ortamında çalıştırılamadı.

Bu sürüm test motoru seçimindeki belirgin sorunu gideren **aday kaynak** niteliğindedir; bütün teknolojilerde eksiksiz ortam provizyonu veya genel performans garantisi değildir.

---

## R426_ALT_KLASOR_TEST_KESFI.md

# r426 — Alt klasörlerde güvenli proje test keşfi

PackPilot artık yalnızca kaynak kökünde değil, aşağıdaki sınırlı konumlarda da proje sahibinin açık test tanımını arar:

- `installer/`, `scripts/`, `tools/`, `dev/`, `ci/`, `test/`, `tests/`, `testing/`, `qa/`, `build/`
- `installer/scripts/`, `installer/tools/`, `installer/tests/`, `scripts/tests/`, `tools/tests/`, `dev/tests/`, `.github/scripts/` (test sözleşmesi için sözleşme modülünde tanımlanan alt küme)

**Açık sözleşme:** `packpilot-tests.json` tanınan alt dizinlerden birinde bulunabilir. Tek geçerli sözleşme zorunludur; app/şema/komut/izlenen dosyalar/kaynak dışına çıkış kontrolleri eskisi gibi sürer. Komutların çalışma klasörü proje köküdür; `inputs` yolları köke göredir.

**Python unittest çalıştırıcısı:** `Test-Tam-Regresyon.py`, `test_full_regression.py`, `run_tests.py`, `run_regression.py`, `test_regression.py`, `full_regression.py`, `test_runner.py` yalnızca tanınan dizinlerde adaydır. İçerikte `unittest`, `discover`, `subprocess` ve test dosyası keşfine ilişkin izler bulunması zorunludur. Seçilen çalıştırıcı kaynağa göre göreli yoluyla kaydedilir ve SHA-256 kanıtına eklenir.

**Güvenli başarısızlık:** Sembolik bağlantı/junction adaylar reddedilir. İki doğrulanmış çalıştırıcı veya iki açık sözleşme varsa otomatik tahmin yapılmaz; açıklayıcı hata verilir. `.bat`, `.cmd`, `.ps1` dosyaları adlarından dolayı asla otomatik yürütülmez; böyle bir giriş noktası kullanılacaksa açık ve desteklenen test sözleşmesi veya ayrıca güvenli yürütücü desteği gereklidir. Rastgele sınırsız recursive dosya taraması ve otomatik script çalıştırma yoktur.

**Kapsam sınırı:** Proje kökündeki diğer teknoloji test tarifleri r425'teki şekilde korunmuştur. Node/.NET/Java/CMake vb. için bütün alt projeleri otomatik ayırma ve onlar adına sistem bağımlılığı kurma henüz uygulanmadı; bu kaynakla tam çapraz teknoloji keşfi iddia edilmez.

**Doğrulama:** `tests/test_r426_nested_project_test_discovery.py`, `tests/test_r425_native_test_selection.py`, `tests/test_r419_gui_test_process_isolation.py`: 30 passed, Linux/Python. Windows/MediaSist uçtan uca ve tam regresyon çalıştırılmadı.

---

## R427_KARMA_TEKNOLOJI_TAM_DOGRULAMA.md

# r427 — Karma Python + Node tam doğrulama (geliştirme adayı)

## Davranış

- Kaynak kökünde hem Python `tests/` / `update_tests/` testleri hem `package.json` varsa, **birini seçip diğerini atlamak yerine** `python-node-full-validation` zinciri oluşturulur.
- Python aşaması, r426'dan gelen doğrulanmış unittest regresyon girişini (kök veya tanınan alt klasörde) kullanır; yoksa Qt'ye göre dosya-izole pytest ya da pytest uygular.
- Node aşaması kilit dosyasındaki paket yöneticisine göre `npm ci`, `pnpm install --frozen-lockfile` vb. ortam kurulumunu çalıştırır. `package.json` içindeki gerçek `test`, `typecheck`/`type-check`/`check-types`/`lint:types`, ve açıkça `vite build` içeren `build` betiklerini doğrulama zincirine ekler. Salt Node projelerinde de çoklu kontroller korunur.
- Bir `test` betiği açıkça `tsc --noEmit` veya `vite build` içeriyorsa bu kontrolü açıkça ikinci kez çalıştırmaz; yine de karmaşık dolaylı betik zincirleri için tam semantik eşdeğerlik analizi yapılmaz.
- Python test ortamı kaynak dışında içerik anahtarlı `venv` ile hazırlanır; Node tarafı mevcut kilit dosyasına göre yerel paket kurulumu yapar. Sistem düzeyinde toolchain yüklenmez.
- Her komutun başarısızlığı tüm planı durdurur; tamamlanan komutlar için ilerleme kaydı üretilir. Kapsam ve dosya karmaları kaynak değişikliğine karşı kontrol edilir.

## Sınırlar / sonraki kabul

- Karma otomatik keşif **kaynak kökündeki** `package.json` ve Python test dizinlerini kapsar. Birden çok bağımsız iç içe Node workspace, başka dillere ait karma alt projeler ve proje sahibinin özel yaşam döngüsü kancaları için ayrı sözleşme gerekir; desteklenmeyen düzenlerde eksiksiz keşif iddiası yoktur.
- `tsc --noEmit` ve Vite denetimleri yalnızca proje tarafından `package.json` üzerinden tanımlanmışsa seçilir. Rastgele betikler yürütülmez.
- Python proje regresyonunun zaten Node betiklerini de çağırdığı dolaylı durumlar otomatik olarak çözümlenemez.
- Node `install` süreci projenin paket yöneticisinin davranışına uyar; Node paketleri için tamamen dışarı taşınmış, izolasyon garantili ayrı ortam ve yeniden kullanım henüz sağlanmaz.
- Gerçek Kapcatch üzerinde Windows uçtan uca, tam PackPilot regresyonu ve GUI kabulü çalıştırılmadı; yayımlanma izni yok.

## Testler

`tests/test_r427_mixed_validation.py` ve ilgili seçim/regresyon testleri: **68 passed (Linux/Python)**.

---

## R428_COKLU_ALT_PROJE_TEST_KESFI.md

# r428 — Birden fazla alt projede test ve kalite kapısı keşfi

## Uygulanan

- Köke ek olarak `installer/`, `extension/`, `desktop/`, `web/`, `frontend/`, `client/`, `app/`, `ui/`, `scripts/`, `tools/`, `apps/{desktop,web,client}` ve `packages/{extension,web,ui}` içindeki ayrı `package.json` tanımları incelenir.
- Her doğrulama betiği barındıran Node alt projesi ayrı olarak plana eklenir: proje yöneticisi/lockfile, `test`, `typecheck` ve açık Vite build kalite kapıları; Python testleri de varsa aynı sıraya eklenir.
- İç içe npm projeleri için `npm --prefix <alt-klasör> ci`, `npm --prefix <alt-klasör> run ...` komutları çalışma dizinini değiştirmeden doğru projeyi hedefler.
- Alt projede pnpm/yarn/bun varsa, doğru alt proje çalışma dizini sağlanamadığı için rastgele test başlatılmaz; açık test sözleşmesi talep edilir.
- Sembolik klasörler ve junction bağlantıları otomatik keşfe alınmaz. Bağımlılıklar, test kaynakları ve yapılandırma dosyaları parmak izine dahil edilir.
- Önceki kök Python+Node ve salt Node tek-proje regresyonları korunur.

## Test sonuçları

- 66 seçili test başarılı (Linux / Python), r428 hedefli yeni 5 test dahil.
- Gerçek Windows GUI ve Kapcatch kaynak tam regresyonu yapılmadı. Yayına hazır değildir.

## Henüz karşılanmayan genel hedef

- Herhangi bir `.ps1`, `.bat`, `.cmd`, `.py` dosyasını güvenli biçimde anlayıp gerekli ortamı otomatik üretmek mümkün değildir; özel giriş noktaları için sözleşme veya açık yetki gereklidir.
- Birden fazla bağımsız Python ortamı, Node workspace bağımlılık topolojileri, bütün dillerin iç içe kombinasyonları, özel Docker/CI hizmetleri ve Node'un tamamen izole dış ortamı henüz genel biçimde çözümlenmez.
- Bu sürüm genel hedefi tamamlamaz; çoklu Node alt proje desteğini ekleyen aşamalı geliştirmedir.

---

## R429_IC_ICE_PYTHON_VE_OZEL_TEST_BASLATICILARI.md

# r429 — İç içe Python testleri ve özel Windows test başlatıcıları

## Eklenenler

- Kaynak köküne ek olarak `installer/`, `desktop/`, `extension/`, `backend/`, `server/`, `api/`, `tools/`, `scripts/`, `apps/backend/`, `packages/backend/` ve `services/api/` altındaki `tests/` ve `update_tests/` klasörlerinde gerçek Python test dosyaları aranır.
- Karma Python+Node projelerinde bu testler, bağımsız Node test/typecheck/build aşamalarıyla birlikte tarife eklenir.
- Alt projelerdeki `requirements.txt`, `requirements-test.txt` ve `requirements-dev.txt` aynı kontrollü, kaynak dışı Python sanal ortamı planına dâhil edilir; hash değişirse önbellek anahtarı değişir. Birbiriyle uyumsuz gereksinimler yüklenemediğinde test başarısı üretilmez.
- Tanınan özel regresyon betiği varken iç içe bağımsız Python test klasörleri varsa bu klasörler ayrıca sınanır; bağımsız test olmayan yardımcı klasörler gereksiz yere çalıştırılmaz.
- `run-tests.cmd`, `run_tests.ps1`, `test-all.bat` ve benzer isimli özel Windows başlatıcıları sınırlı konumlarda envantere alınır. İçeriği güvenli biçimde çözümlenemiyorsa ve doğrulanmış bir Python regresyon betiği yoksa sessizce pytest'e geçmek yerine durdurulur; `packpilot-tests.json` sözleşmesi istenir.
- Doğrulanmış Python regresyon betiğiyle birlikte bulunan Windows başlatıcılarının değişiklikleri tarif parmak izine katılır.

## Bilinen sınırlar

- Rastgele `.bat`, `.cmd`, `.ps1` betikleri **otomatik çalıştırılmaz**. Bunların her türlü dallanma/komut/koşulunu analiz edip tamamını çalıştırdığını doğrulama henüz genel olarak desteklenmez.
- İç içe Python bağımlılıkları şimdilik aynı izole Python ortamına yüklenir; sürüm çatışmaları için otomatik ayrı ortam ayrıştırma yapılmaz.
- İç içe pnpm/yarn/bun workspace yapılarını otomatik çözme ve bütün projelere özgü test araçlarını otomatik kurma tamamlanmadı.
- Uygulamaya özgü gerçek Windows/Qt entegrasyon kabul testi yürütülmedi.

## Doğrulama

- 39 hedefli regresyon testi geçti (`tests/test_r429_nested_python_and_launchers.py` + r425–r428 seçim testleri).
- Daha geniş regresyon denemesi süre sınırında tamamlanmadı; geçmiş kabul kanıtı olarak kullanılmamalıdır.

---

## R430_GUVENLI_TAM_TEST_ZINCIRI_VE_ORTAM_AYRIMI.md

# r430 — Güvenli çoklu test zinciri, Python ortam ayrımı ve Node workspace

## Uygulanan değişiklikler

1. **Windows test başlatıcıları**: `run-tests.cmd`, `run_tests.ps1`, `test-all.bat` ve tanınan benzer adlardaki betikler sınırlı klasörlerde taranır. Basit, doğrusal ve açık komut dizileri statik olarak çözümlenir; betiğin kendisi `cmd.exe`/PowerShell üzerinden otomatik çalıştırılmaz. Tanınan Python pytest/unittest ve Node test/typecheck/build komutları sırayla, tek tek, hatada duracak biçimde yürütülür. `if`, `for`, `call`, indirme komutları, değişken genişletme ve tanınmayan seçenekler açık test sözleşmesi (`packpilot-tests.json`) gerektirir. Birden fazla aday da belirsizlik hatasıdır.
2. **İzole Python ortamları**: Kök ve bağımsız Python alt projeleri ayrı `venv` önbellek anahtarları ve bağımlılıklarıyla çalışır. `backend`, `installer` gibi bilinen bileşenlerin yanı sıra `apps/*`, `packages/*`, `services/*`, `modules/*`, `plugins/*`, `components/*` altındaki tek seviyeli bileşenler kontrollü taranır. Bir alt projenin regresyon betiği kendi test klasörünü kapsıyorsa aynı test ikinci kez pytest ile çalıştırılmaz. Standart kütüphane `unittest` çalıştırıcıları için bağımlılık listesi boş olsa bile ayrı ortam hazırlanır.
3. **Node alt projeleri ve workspaces**: Kilit dosyası ayrı olan pnpm/yarn/bun alt projeleri doğal dizin seçenekleriyle yönetilir. `package.json` workspaces ve desteklenen basit `pnpm-workspace.yaml` üyeleri için npm/pnpm/yarn kök kilit dosyasından **tek bağımlılık kurulumu** yapılır; her üyenin test, typecheck ve Vite üretim derlemesi ayrı komut olarak planlanır. Bilinmeyen workspace kalıpları sessizce atlanmaz; açık sözleşme istenir.
4. **Kanıt, ilerleme ve süre**: Workspace üye manifestleri, kaynak ve kilit dosyaları test parmak izlerine eklenir. Yeni karma planlarda komut bazlı ilerleme ve komut başına ölçülen süre raporlanır; herhangi bir zorunlu aşama hata verdiğinde genel sonuç başarısız olur.
5. **Yorumlayıcı koruması**: Açıkça hazırlanmış test ortamının Python yürütücüsü, kaynak klasöründe bulunabilecek farklı `.venv` nedeniyle değiştirilmez. Alt test klasörlerinin Python import yolları yalnızca alt sürecin ortamına eklenir.

## Doğrulama

- **107 seçili regresyon testi geçti**, Linux/Python geliştirme ortamında. r425–r429 seçim davranışı, karma Python+Node, bağımsız Node kilitleri, basit Windows betikleri, tehlikeli/belirsiz betik reddi, çoklu workspace ve ayrı Python ortam planı sınandı.
- Python modülleri sözdizimi denetiminden geçti.
- Kaynak ZIP'i ve SHA-256 dosya envanteri paketleme aşamasında doğrulandı.

## Bilinen güvenlik/ortam sınırları

- Her türlü koşullu `.ps1/.bat/.cmd` betiğinin kontrol akışını güvenle yorumlayan genel bir Windows shell motoru **bulunmuyor**. Dinamik/karmaşık betikler otomatik çalıştırılmaz; `packpilot-tests.json` kullanılması gerekir.
- Workspace desteği basit, sınırlandırılmış üyelik kalıpları ve npm/pnpm/yarn ile sınırlıdır. Bun workspace kök-tek-kilit senaryosu, özel Yarn Berry sürüm ayrıntıları, özel task-runner eklentileri ve sınırsız derinlikte monorepo yapılandırmaları bu sürümde otomatik çözülmez.
- PyPI ve Node bağımlılıklarının gerçekten yüklenebilirliği internet/yerel önbellek, kilit dosyası ve yerel araçların kurulu olmasına bağlıdır.
- **Gerçek Windows/Qt + MediaSist/Kapcatch uçtan uca kabul testi ve bütün PackPilot regresyonu tamamlanmadı**. r430 bir geliştirme adayıdır; üretim yayını için onay anlamına gelmez.

---

## R431_PYTHON_UYUMLULUK_VE_TEST_ORTAMI_ONARIMI.md

# r431 — Python uyumluluğu ve test ortamı onarımı

## Windows vaka
r430; Python 3.14 ile test ortamını oluşturup `ffsubsync==0.5.1` zincirinden gelen
`auditok==0.1.5` bulunamadığı için `pip install` aşamasında durdu. Testler çalışmadı.

## Düzeltmeler
- Projenin `pyproject.toml` dosyasındaki `requires-python` ve `.python-version`
  beyanını değerlendir; Windows `py -0p` aracından mevcut yorumlayıcıları keşfet.
- Sabitlenmiş GUI/bilimsel bağımlılık içeren projede ve proje izin veriyorsa
  kurulu Python 3.12 sürümünü öncele. Interpreter seçimi versiyonlu önbellek
  anahtarına katılır. Sürüm kısıtını karşılamayan Python kullanılmaz.
- pip hatasının gerçek `ERROR:` satırlarını nihai hataya taşı;
  `auditok==0.1.5` eksikliğini `Test ortamı hazırlanamadı (kod 1)` metni
  arkasına gizleme.
- Başarısız / yarım hazırlanmış önbellek ortamını temizle;
  bir sonraki denemeyi engelleyen bozuk klasör kalmasın.
- Mevcut izole sanal ortam ve `--only-binary=:all:` güvenlik kuralı korundu.

## Sınır
`auditok==0.1.5` paketi erişilen indeks üzerinde mevcut değilse Python 3.12
seçimi bile kurulumu garanti edemez. PackPilot kaynak bağımlılık sürümünü
sessizce güncellemez, testler başarılıymış gibi gösterilmez. Proje sahibinin
bağımlılık tanımını düzeltmesi veya doğrulanmış paket kaynağı sağlaması gerekir.

## Doğrulama
36 seçili test başarılı. Geniş regresyon tamamlanmadı; gerçek Windows
MediaSist/Kapcatch kabul testi henüz yapılmadı. Yayın onayı verilmedi.

---

## R432_KONTROLLU_BAGIMLILIK_ALTERNATIFLERI.md

# r432 — Kontrollü test bağımlılığı kurtarma

- **strict:** projenin sabit bağımlılıkları birebir korunur.
- **compatible:** PackPilot gerçek test akışında varsayılan; pip tarafından bildirilen ve sürüm aralığı ihtiyatlı şekilde uyuşan **doğrudan** sabitlemeleri azami üç alternatif ile ayrı ortamda dener.
- **experimental:** yalnızca kullanıcı seçimiyle `PACKPILOT_TEST_DEPENDENCY_POLICY=experimental`; daha geniş doğrudan sürüm alternatifleri dener, normal sürüm eşdeğerliği olarak gösterilmez.
- Her alternatif ayrı baştan oluşturulan sanal ortamda denenir. `pip check` başarısı gerekir, kaynak bağımlılık dosyaları değişmez; gerçek proje testlerinin de geçmesi gerekir. Değişiklikler test-env marker ve olay günlüğünde yer alır.
- Kalan kapsam: pip tarafından transitive zincirle talep edilen kesin bir pin (MediaSist ffsubsync→auditok==0.1.5) otomatik üzerine yazılmaz. Orijinal paketin `Requires-Dist` koşulunu yerine getirmeyen auditok 0.5.2, yalnızca kurulduğu için geçerli kabul edilemez. Bu durumda engel açık biçimde raporlanır. İleri seviye çözüm için projenin kendi alternatif test bağımlılığı sözleşmesi/onarılmış upstream sürümü gerekir.
- Test esnasında seçilen alternatif ortamı **normal imzalı yayın bağımlılığına dönüştürmez**; doğrulanmış eşdeğerlik için ayrıca Windows uçtan uca kabul gerekir.

## Test sonucu
37 ilgili hedefli test başarılı (Linux); tüm regresyon ve MediaSist Windows E2E doğrulanmadı. Yayın izni verilmedi.

---

## R433_YEREL_WHEEL_VE_DOLAYLI_BAGIMLILIK_KURTARMA.md

# r433 — Yerel wheel ve dolaylı bağımlılık kurtarma

## Gerçekleştirilen geliştirmeler
- Kaynak kökü ile dist, wheels, wheelhouse, vendor/wheels gibi sınırlı konumlarda özel sürümlü `.whl` dosyaları ad/sürüm/metadata eşleşmesiyle keşfedilir. Kaynak değiştirilmez, setup.py çalıştırılmaz, yalnız binary wheel kabul edilir.
- Yerel wheel içerik SHA-256'sı test ortamı önbellek kimliğine eklenir.
- Kullanılamayan `+mediasist.1` gibi yerel sürüm için **yalnızca test amaçlı** otomatik deneysel seçeneğe geçilebilir. Standart/uyumlu modun diğer projelerdeki davranışı korunur.
- Deneysel durumda önce yayımlanmış ana paket sürümü denenir. Onun kesin dolaylı bağımlılığı bulunamazsa ana wheel ikili arşiv olarak indirilir; `Requires-Dist` tekil ve kesin sabitlemeyse **yalnızca ayrı geçici wheel kopyasında** değiştirilir; `RECORD` hash listesi yeniden üretilir.
- Deneysel wheel için kaynak pakete dokunulmaz. `pip check` ve tam proje test zincirinin geçmesi zorunludur; sürüm ikameleri olay kaydı ve test ortamı işaretçisine yazılır.
- Deneysel sonuç Test Merkezinde **normal kilitli bağımlılıklarla eşdeğer değildir**. `profile_test_cli` bunu `release_eligible=false` olarak işaretler; `generic_exe` yönetilen derleme ve yayında testler geçse bile otomatik devamı engeller.
- Çözümleme azami 2 ardışık eksik bağımlılık ve her seviye azami 3 adayla sınırlandırılır; karmaşık wheel metadata reddedilir, başarısız sanal ortam silinir.

## Kısıtlar ve doğrulama
- Orijinal proje içinde sdist/pyproject kaynak paketini derlemek için setup kancaları otomatik çalıştırılmaz. Özelleştirilmiş wheel metadata testi geçse bile bağımlılığın gerçek davranış eşdeğerliğini kanıtlamaz.
- Yeni kurtarma yolunun tüm kontrolleri yalnızca test senaryolarıyla doğrulandı; gerçek Windows MediaSist kaynak/test çalıştırması ve projenin tam regresyonu henüz yapılmadı.
- Otomatik kurtarma yalnız `+yerel` sürümlü paket eksikse devreye girer. Diğer dolaylı paket sorunlarında deneysel mod `PACKPILOT_TEST_DEPENDENCY_POLICY=experimental` ile seçilebilir.
- İlgili r425–r433 testlerinde 80 test geçti (Linux). Bu, 80 MediaSist testi değildir.
- Test değişiklikleri GitHub'a gönderilmedi; CI/yayın işlemi yapılmadı.

---

## R435_YEREL_OZEL_WHEEL_ON_TEST_HAZIRLIGI.md

# r435 — Testten önce yerel özel wheel hazırlanması

## Yapılanlar

- `requirements*.txt` içinde `paket==sürüm+özel` gibi sabitlenen bağımlılık için kaynak kökü veya sınırlı wheel klasörleri taranır. Eşleşen wheel adı, sürümü ve `METADATA` bilgisi doğrulanır; kurulum komutunda PyPI adı yerine **doğrudan yerel wheel dosyası yolu** kullanılır.
- Projede önceden derlenmiş wheel yoksa yalnız `packpilot-test-wheels.json` dosyasında ad, sürüm, güvenli yerel arşiv yolu ve SHA-256 ile açıkça tanımlanmış `.tar.gz`/`.tgz`/`.zip` kaynak dağıtımı kullanılabilir. Arşiv üye yolları, sembolik bağlantı ve boyut limitleri kontrol edilir. Kendi kaynak arşivindeki build hook'ları **test ortamında** çalıştırılır; üretilen wheel aynı ad ve sürümü taşımalıdır.
- `dist` normalde kaynak kopyasından dışlanmaya devam eder. Yalnız tam sürümle eşleşen wheel veya manifestte hash ile doğrulanan kaynak arşivi kopyalanır ve kaynak SHA-256 denetimine dahil edilir; ilgisiz derleme çıktıları aktarılmaz.
- Bu işlem test reçetesinden **önce**, `project_test_environment.prepare` aşamasında tamamlanır. Pip kurulumunun, `pip check` denetiminin veya wheel doğrulamasının başarısız olması testleri başlatmaz.
- Orijinal kaynak arşivleri ve `requirements.txt` değişmez; geçici build çıktıları işlem sonunda silinir. Önceden başarılı ortamın önbellek kimliği yerel paket SHA-256 değerlerine bağlıdır.
- Aynı ad/sürüm için birden fazla yerel wheel bulunursa ilkini rastgele seçmek yerine işlem reddedilir. Deneysel bağımlılık ikamelerinin yayın onayı kapalı kalır.
- İşlem günlüğündeki aktif aşama için sağdaki tekrar eden “devam ediyor” metni kaldırılmış durumda.

## Projeye eklenebilecek açık yerel kaynak bildirimi

Özel `ffsubsync` wheel'i yok ancak proje kaynak arşivi varsa, MediaSist proje **kökünde** şu manifest bulunmalıdır (alanlar örnektir):

```json
{
  "schema": 1,
  "packages": [
    {
      "name": "ffsubsync",
      "version": "0.5.1+mediasist.1",
      "source": "vendor/ffsubsync-0.5.1+mediasist.1.tar.gz",
      "sha256": "<arşivin gerçek 64 karakterli SHA-256 özeti>"
    }
  ]
}
```

Hazır wheel `dist/`, `wheelhouse/`, `wheels/`, `vendor/`, `vendor/wheels/` vb. desteklenen konumda bulunuyorsa bu manifest kaynak derleme için zorunlu değildir. Ancak yerel bir kaynak arşivi olmadan **sırf sürüm adından özel uygulama paketi üretilemez**. PyPI'daki standart sürüm, uygulamaya özel sürümün eşdeğeri kabul edilmez.

## Kontrol

- Seçili 96 Python testi geçti. Gerçek Windows/MediaSist testleri ve tüm PackPilot regresyonu bu ortamda yapılmadı.
- Uygulama kaynaklarından otomatik yayımlama, GitHub işlemi veya kurulum EXE üretimi yapılmadı.
- Paket kimliği başka projelere özgü sabit değer taşımaz; sürüm ve dosya adları projeden okunur.

---

## R436_TEST_MERKEZI_GUNLUK_DUZELTMESI.md

# PackPilot r436 — Test Merkezi günlük aşamaları düzeltmesi

- Test Merkezi'nin iki aşamalı iş akışında test çıktılarına ait `[14]` veya `[176]` gibi satırların yanlışlıkla ana aşama olarak algılanması engellendi.
- `PROJECT_TESTS_STARTED` sonrası test çıktısındaki `[n]` işaretleri ana aşama listesini değiştirmiyor; ayrıntılı ham test günlüğü korunuyor.
- Normal derleme/yayın iş akışlarında gerçek `[3]`, `[4]` vb. aşama işaretleri korunuyor.
- 56 seçili Python regresyon testi geçti; gerçek Windows Qt/MediaSist kabul testleri yapılmadı.
- `16/176 files = %9` ilerleme göstergesi doğru olduğundan değiştirilmedi.

---

## R437_ISLEM_GECMISI_KALICI_TANILAMA_GUNLUGU.md

# r437 — İşlem geçmişi kalıcı tanılama günlüğü

## İnceleme
`worker_event_handlers.py` bir ana iş tamamlandığında `OperationQueue.record_external_result` ile yalnızca durum, kısa hata ve aşama özetini kaydediyordu. `OperationHistoryDialog` ise sadece bunları ve dosya SHA-256 kanıtlarını okuyordu. Geçici çalışma alanı temizlendikten ve arayüz günlük paneli kapandıktan sonra ayrıntılı test / derleme / imzalama satırları geçmişten erişilemiyordu.

## Değişiklikler
- Her tamamlanan veya başarısız ana iş için `queue.json.logs/<job-id>.log` dosyası atomik olarak yazılır; iş kimliği doğrulanır.
- Saklanan metin son 2 MB ile sınırlıdır; kesinti olduğu açıkça etiketlenir, temel token ve parola biçimleri maskelenir.
- İşlem Geçmişi ayrıntılarında kalıcı günlüğün son 120.000 karakteri açılır, 'İşlem günlüğünü kopyala' tam kaydı kopyalar.
- Yeni iş seçilmemişse son iş otomatik seçilir.
- Başarısız ana işte `PAKET_HATASI=` mevcutsa `Hata (kod 1)` yerine gerçek açıklama kuyruk kaydına yazılır.
- Günlük dosyası imzalı kanıt veya başarılı paket göstergesi değildir.
- Önceden kaydedilmemiş eski günlükler geriye dönük oluşturulamaz.

## Testler
35 seçili regresyon testi geçti (Linux/Python). Qt/PySide6 masaüstü görüntüsü ve gerçek MediaSist imza akışı doğrulanmadı. Eski iş e8b1e7623b554f7883ca0cf26ddc7f19 için gerçek durma nedeni yalnızca bu özet bilgilerden saptanamaz. Genel imzalama geçişi ayrıca incelenmelidir.

## Sınır
Yayın, imza veya güncelleme izni genişletilmedi; canlı yama kurulum kapıları korunur.

---

## R438_IMZA_ON_KONTROLU_VE_YAYIN_KIMLIGI.md

# r438 — İmzalama ve yayın hedefi ön kontrolü

## Kapsam

Yönetilen GitHub ana kaynak -> test -> Windows Setup -> imza -> GitHub taslağı zincirinde, `managed_full_draft_pipeline` tarafından başlatılan yerleşik aday üretici artık kaynak hazırlandıktan ve derleme tarifi doğrulandıktan hemen sonra `automatic_signing.verify_signing_readiness` çağırır. İncelenen kaynak, kaydedilmiş uygulama kimliği, kaynak `release-config.json` sürümü ve yayın deposu, sabit updater açık anahtarı ve kayıtlı özel anahtar tutarlılığı **test/derleme öncesi** değerlendirilir. İmza isteği olmadan çalışan bağımsız aday üretimi eski davranışını sürdürür.

Yanlış hedef depoyu otomatik değiştirmez; yeni anahtar üretmez; eski bir imza dosyasını geçerli kabul etmez; sürüm etiketini tahmin etmez; GitHub taslağı veya yayın oluşturmaz. Eşleşmeme halinde hatanın gerçek nedeni erkenden verilir ve test/derleme başlamaz.

## Testler

- `tests/test_r438_prebuild_signing_contract.py`: Üç yeni test — engel çıktığında test/derleme çalışmaması, imza istenmeyen işin etkilenmemesi, yönetilen zincire imza ayarı aktarımı.
- İlgili seçili test paketi: **36 başarılı**, **2 PySide6 gerektiren GUI testi seçilmedi** (`-k not candidate_confirmation_uses_same_pipeline_for_both_sources`).
- Gerçek MediaSist Windows/Setup/Ed25519 imza kabulü yapılmadı.

## Açık noktalar

1. `main-local-test-package` işinin ikinci aşamada durmasının kök nedeni önceki kayıp günlükten kanıtlanamıyor. Bu yola ait `generic-project` kimlik iletimi ayrıca gerçek kullanıcı oturumunda gözlemlenmeli.
2. `managed_full_draft_pipeline` dışındaki GUI/yerel paketleme yollarının tamamı için aynı ön kontrol henüz zorunlu hâle getirilmedi.
3. r439+ için plan: tek kimlik ve yayın sözleşmesi, canlı Windows güvenli uygulayıcı, kalıcı rollback ve sağlık kanıtı.

---

## R438_TEST_KANITI_KAYNAK_KOPYALAMA_DUZELTMESI.md

# r438 Test Kanıtı ve Kaynak Kopyalama Düzeltmesi

- Başarılı test kanıtı, test koşusundan **önce** alınan kaynak ve test tarifi parmak izine bağlanır.
- Testlerin çalışma klasöründe oluşturduğu yeni sonuç/rapor dosyaları, özgün kaynak dosyaları değişmedikçe kanıt kimliğini değiştirmez.
- Test sırasında mevcut kaynak dosyalarından biri değişirse ya da test tarifi veya çalışma ortamı farklılaşırsa başarı kanıtı oluşturulmaz.
- Derleme sırasında önceki test kanıtı yine doğrulanır; kaynak, tarif, çalışma ortamı, süre ve SHA-256 doğrulama kontrolleri korunmuştur.
- Kaynak kopyalama ilerlemesi dosya başına günlük yerine en fazla yaklaşık beşte bir saniyede bir ve son dosyada raporlanır.

## Doğrulama

- 16/16 odaklı test geçti (5 yeni regresyon dahil).
- Daha geniş test grubu bu çalışma ortamında süre sınırına takıldı; tam Windows regresyonu uygulanmadı.
- Gerçek MediaSist kaynak dosyaları bu yüklemede bulunmadığı için birebir MediaSist uçtan uca senaryosu doğrulanmadı.
