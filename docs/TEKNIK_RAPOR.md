## 1.3.29 · r441-audit-06

Bu belge teknik kullanım ve tasarım notlarını içerir. Güncel kabul/test özeti `GELISTIRME_DURUMU.md`, son teslim sınırları `evidence/STAGE14_FINAL_DELIVERY_2026-12-17.md` içindedir.

**r320 doğrulaması:** Ortak derleme çıktı hedefi; ilgili seçili yerel testlerde 53 passed, Windows Qt ve gerçek EXE üretimi henüz denenmedi. `R320_ORTAK_DERLEME_CIKTI_HEDEFI.md` ayrıntılı.

# PackPilot 1.3.24 — r301 Güncel Teknik ve Test Raporu

## Teslimat ilkeleri
- Kaynak dizinlerinin mevcut yapısı korunur; eski revizyon raporları paketlenmez.
- Kullanıcıya ait imzalama özel anahtarı asla kaynak deposuna, arşive veya GitHub'a kopyalanmaz.
- Yayın güveni uygulama başına kullanıcı ayar dizininde (`.package-pilotage/release-trust/<uygulama>/`) veya açıkça seçilen doğrulanmış dosya yollarında tutulur.
- Hazır `assets/release-trust` içindeki başka ürünlere ait uygulama kayıtları bu teslimattan çıkarıldı. Mevcut yayımlı güncelleyici açık anahtarı uyumluluğu için `automatic_signing.py` içindeki sabit anahtar kontrolleri **değiştirilmedi**; bunları kaldırmak ayrı güven zinciri geçişi gerektirir.
- GitHub Actions testleri yalnızca `workflow_dispatch` ile kullanıcı tarafından tetiklenir. Diğer uygulamaların GitHub depolarındaki workflow dosyaları bu teslimatın parçası değildir ve ayrıca değişmelidir.

## Mevcut özelliklerin özeti
- Otomatik Mod, Uzman Modu, Kaynak Gönderimi, PR Yönetimi, Test Merkezi, Paket Yayını ve kayıtlı uygulama yönetimi.
- Seçili uygulama kartında 2×2 eylem alanı, kompakt × seçimi kaldır, kategorilerin simgeleri ve ince konturlu sürüm rozeti.
- Kaynak seçme satırında geniş sürükle-bırak alanı ve kompakt 124×44 px dosya seçme düğmesi.
- PR birleşiminde yerel CI başarılı olma zorunluluğu kaldırılmıştır; hedef depo, commit, dal ve GitHub tarafı korumaları sürer.

## Doğrulama sınırları
- r287 sırasında 73 odaklı test başarılı raporlandı; tam regresyon başarıyla tamamlanmadı.
- r288'deki test sonuçları ayrıca bu raporun sonunda kaydedilmelidir. Canlı Windows UI/Setup testleri burada yapılmadıkça geçti sayılmaz.
- İmzalama ve güven zinciri değişiklikleri için farklı uygulamalarda gerçek anahtar taşıma/yükseltme testleri yayın öncesinde zorunlu doğrulama adımıdır.

## Birleştirilen eski raporlar
Geçmiş r187–r287 geliştirici raporları ve `raporlar/r246`–`raporlar/r251` içindeki eski kabul/kapsam raporları sürüm-tarihi niteliğindeydi. Güncel çalışma davranışı ve doğrulama sınırları yukarıdaki bölümlerde birleştirildi. Kayıtlar gerektiğinde önceki arşivlerden elde edilebilir; burada geçmiş matrislerin doğrulandığı iddia edilmez.

Son dönem raporları: r270-ORTAK-GORUNEN-AD-KABUL-RAPORU.md, r271-UYGULAMALARIM-SECIM-VE-FILTRE-RAPORU.md, r272-UYGULAMALARIM-ESKIZ-UYUM-RAPORU.md, r273-SECILI-KART-VE-DURUM-CUBUGU-RAPORU.md, r274-AYRI-BUTONLAR-VE-FILTRELER.md, r275-SECILI-KART-SIMGE-VE-BUTON-AYRIMI.md, r276-KOMPAKT-YERLESIM-VE-SECIM-KALDIRMA.md, r277-KOMPAKT-KART-TEST-MERKEZI-KAYNAK-GONDERIMI.md, r278-SECILI-KART-KOMPAKT-ALAN-DUZELTMESI.md, r280-KART-SIMGELER-KAYNAK-TEST-RAPORU.md, r281-IKON-VE-ROZET-DUZELTMESI.md, r282-ROZET-VE-FILTRE-IKONLARI.md, r284-ISTEGE-BAGLI-TEST-VE-PR-RAPORU.md, r285-SECIMI-KALDIR-BUTONU-RAPORU.md, r286-KAYNAK-SECIMI-GENISLIK-DUZELTMESI.md, r287-KOD-INCELEME-TEST-VE-TEMIZLIK-RAPORU.md.

## r288 uygulanan değişiklikler ve test kanıtı
- Eski sürüm Markdown raporları ve `raporlar/` klasörü kaldırıldı. Tek güncel rapor bu dosyadır. Kök dizindeki eski r### rapor-matris çıktıları da kaldırıldı.
- `release_preparation_dialog.resolve_release_trust` artık paket içinde hazır başka uygulama anahtarlarını öncelemez. Kaydedilen profil yolu veya kullanıcı ayarlarının yanındaki kalıcı uygulama profili kullanılır. Kullanıcının seçtiği özel anahtar konumu değişmez.
- Mevcut yayımlanmış güncelleyicilerle uyumluluğu korumak için `automatic_signing.PINNED_UPDATE_PUBLIC_KEYS` sabitleri yerinde tutuldu. Bunların kaldırılması kapsam dışıdır.
- `assets/release-trust` klasörü içindeki 3 uygulamaya ait 4 hazır güven dosyası kaldırıldı. Mevcut kullanıcı profili bulunmayan daha eski kurulumlarda profil/anahtar yeniden seçimi veya güvenli içe aktarma gerekebilir.
- `.github/workflows/manual-tests.yml` yalnızca `workflow_dispatch` ile çalışır. Kaynak paketleyicisi bu iş akışını dahil eder. Bu iş akışı tüm tam Windows regresyonu değildir, sınırlı seçilmiş test grubudur.
- Bu Linux doğrulama ortamında GitHub PR/güvenlik testleri: **15 geçti**. Evrensel yayın testleri toplu çalıştırmada **22 geçti, 11 başarısız**; 10'u PySide6 eksikliğiyle engellendi, 1'i önceki kataloğa bağlı `Bilinmeyen uygulama` durumudur. Tam paket doğrulaması/gerçek Windows testi bu sonuçlarla kanıtlanmış değildir.
- Kaynak sözdizimi ve ZIP SHA-256 bütünlüğü kontrol edilmiştir.

## Yayın öncesi önemli kısıtlar
1. Windows'ta PySide6 kurulumu ile tam testler çalıştırılmalı.
2. Var olan uygulamaların açık anahtar profilleri kullanıcı ayarları altında doğrulanmalı, başka özel anahtarla sessiz geçiş yapılmamalı.
3. GitHub üzerinde henüz hiçbir değişiklik yayımlanmadı. Uygulama depolarındaki Actions tetikleyicileri bu kaynak paketinden etkilenmez.

## r289 test beklentisi düzeltmeleri (20 Kasım 2026)
- `tests/test_attestation_issuer.py` artık boş kullanıcı kataloğu üzerinde `next(iter(REPOSITORIES))` çağırmıyor. Teste özel bellekteki geçici GitHub kayıt eşlemesi `monkeypatch` ile eklenip test sonunda geri alınıyor. Üretim kodundaki uygulama-kayıt zorunluluğu ve imza kontrolleri aynen korunuyor.
- `tests/test_application_context_sync_r153.py` artık tarihî grid satırını aramıyor; gerçek `registered_card_breakpoints.card_layout_for_width` fonksiyonunu geniş, orta ve dar pencere ölçülerinde doğruluyor. Kaynak inceleme hatasında güvenli davranışın güncel koşullarını kontrol ediyor.
- `tests/test_r288_source_hygiene.py` içindeki paket sürüm beklentisi r289 olarak güncellendi. GitHub Actions dosyası hâlâ yalnızca manuel `workflow_dispatch` tetikleyicisini içeriyor.
- PySide6 bulunmayan Linux doğrulama ortamında geniş arayüz regresyonu sonuçlandırılamadı; gerçek Windows testi gereklidir. Bu kaynak paketinin tam regresyon onayı yoktur.


## r290 — genişletilmiş doğrulama ve güncel durum (20 Kasım 2026)
- Kaynak `r289` üzerinden devam edildi. Windows test yürütücüsünün RunDows örnek makbuzu güncel `schema=2` biçimine geçirildi; üretim `schema=1` PackPilot-dışı yasağı değiştirilmedi.
- Yayın hazırlığı testlerine test-kayıtları enjekte edildi; 23 senaryodan 16'sı çalışır durumda, **7'si mevcut yayın güvenliği sözleşmesi nedeniyle başarısız**. Testler kasıtlı biçimde olumlu sonuç vermeye zorlanmadı.
- `.github/workflows/manual-tests.yml` yalnızca `workflow_dispatch` ile tetikleniyor. `smoke` / `full` seçimi eklendi. `full` seçimi GitHub'ın Windows runner'ında bütün pytest koleksiyonunu çalıştırır, ancak geçeceği garanti edilmiyor. Bu yapılandırma GitHub'a yüklenmeden etkin olmaz.
- İzole kontrol grubu: **37/37 başarılı**. Windows test yürütücüsü/kanıt, PR kapısı, güncel kaynak hijyeni ve manuel CI seçeneği dâhil.
- Daha geniş, PySide6-dosyaları dışlanmış taramada: **247 geçti; 35 başarısızlığa ulaşınca durduruldu**. Eski sabit katalog, `schema=1` ve eski yayın hattı beklentileri belirgin uyumsuzluk alanlarıdır. PySide6'yı çağıran dolaylı testler bu taramada da vardır.
- PySide6 bu çevrimdışı Linux ortamında bulunmadığı ve `pip install PySide6` ağ/DNS erişimi nedeniyle başarısız olduğu için Windows UI testleri tamamlanamadı. Bunların geçtiği iddia edilmez.
- **Durum: Tam regresyon başarısız/eksik, yayın onayı yok.** Eski uygulama-adına bağlı otomatik yayın testleri modern genel paketleme ve imzalama sözleşmesine uyarlanmalıdır. Güvenlik doğrulaması gevşetilmemiştir.


## r291 — Eski Python ortami yolu sorunu

- `Test-Tam-Regresyon.ps1` icinde daha onceki `PackPilot-Test-Merkezi`
  dizinini gosteren gecersiz `PACKPILOT_TEST_PYTHON` yolu artik testi
  baslatmadan durdurmaz.
- Mevcut kaynak klasorunun `.venv` Python'u tercih edilir; gerekirse
  `py -3 -m venv` (veya `python -m venv`) ile olusturulur.
- Acik `-PythonPath` argumani gecersizse hata vermeye devam eder.
- Tam Windows regresyonu bu Linux ortaminda calistirilmamistir; bu bir
  PowerShell baslatici duzeltmesidir, testlerin tamamini gecmis saymaz.


## r292 — Tam regresyon canli konsol gorunumu

- `Test-Tam-Regresyon.ps1` test ciktisini hem dosyaya kaydeder hem de her yeni satiri konsola aktarir.
- PASSED / FAILED / ERROR / SKIPPED / XFAIL / XPASS durumlari renkli gosterilir; sayac ve gecen sure her tamamlanan testten sonra guncellenir.
- Tamamlanmayan testler basarili sayilmaz; 300 saniyelik ilerleme bekcisi ve hata cikis kodlari korunmustur.
- Windows PowerShell 5.1 uzerinde canli GUI/test dogrulamasi burada yapilamadi.


## r293 — Test sadeleştirme, 20 Kasım 2026

- r292 kaynak baz alındı; mevcut test dosyaları silinmedi. 563 `tests/test_*.py` modülü incelendi ve 291 dosya adında geçmiş revizyon numarası görüldü. AST tabanlı işlev gövdesi karşılaştırmasında birebir yinelenen test işlevi saptanmadı; yalnız isim benzerliğiyle silmek kapsam kaybına yol açabileceğinden yapılmadı.
- `tools/test_suites.py` açık listeyle Hızlı (10 modül), Standart (38 modül), Tam (tüm testler) profillerini seçer. Eksik modül ve bilinmeyen profil hataya düşer; güvenlik testleri Hızlı grupta kalır.
- `tools/run_audit_tests.py` mevcut güvenli çalışma alanı ve test izolasyonunu koruyarak `--packpilot-suite=` parametresini kabul eder.
- `Testi-Baslat.bat` kullanıcıya üç seçenek sunar; varsayılan Standarttır. `Tam-Testi-Baslat.bat` eski kullanıcılar için tam regresyonu başlatır. `Test-Tam-Regresyon.ps1` üç profile de canlı log ve watchdog uygular.
- `.github/workflows/manual-tests.yml` yalnız `workflow_dispatch` ile üç profili çalıştırır; PR, push ve zamanlayıcı otomatik tetikleyicileri yoktur.
- **Doğrulama sınırı:** Windows/PySide6 ve tam regresyon testleri bu Linux ortamında uçtan uca doğrulanamadı. Profil ve kritik kaynak testleri yerel olarak çalıştırıldı; yayın için `Full` Windows testi ayrıca gereklidir.

### r293 yerel test sonuçları
- Profil ve kaynak sözleşmesi testleri: **9/9 geçti**.
- Yeni ortak fixture düzeltmesi sonrası Hızlı profil: **43/43 geçti** (10 modül).
- Standart profil: **PySide6 eksikliği** nedeniyle test toplamada durdu (ör. `test_approved_setup.py`). Bu, Windows regresyonunun geçtiği anlamına gelmez.
- Hiçbir test güvenlik koşulu ve üretim imzalama/PR doğrulaması bu değişiklik sırasında kapatılmadı.


## r294 — Windows regresyon XML incelemesi ve güvenli test uyarlaması (20 Kasım 2026)

Kullanıcı Windows pytest JUnit XML raporu `regresyon-20261120-192341-525.xml` üzerinde yapılan incelemede **3475 test, 363 başarısızlık, 47 hata ve 1 atlanan test** görüldü (rapor başlangıç durumu: r293). Testler toplam 119 test sınıfına dağılmıştır. Bu sonuç **r294 için yeniden çalıştırılmış tam regresyon sonucu değildir**.

- Boş kullanıcı kataloğunu sabit kayıt varmış gibi kullanan testler için `tests/conftest.py::registered_test_apps` oluşturuldu. Fixture yalnızca açıkça çağrıldığı testlerde çalışır, testlere geçici gerçek `project_registry` kaydı ekler, bellek içi `REPOSITORIES` değerlerini test sonunda geri alır. Ürün kodunda uygulama kayıt zorunluluğu gevşetilmedi.
- `test_candidate_signing.py`, `test_common_evidence_link.py`, `test_common_evidence_next.py`, `test_common_evidence_status.py`, `test_managed_job_recovery.py`, `test_update_manifest_recovery.py`, `test_report_transfer.py`, `test_report_attestation_pipeline.py`, `test_signing_attestation.py` ve `test_release_candidate.py` testleri yeni uygulama kayıt modeliyle uyumlu hale getirildi.
- `test_build_recipes.py` eski sabit uygulama kataloğunu doğrulamak yerine kullanıcı kaydı olmayan başlangıç durumunun boş olduğunu ve eski tariflerin uygulama kaydı oluşturmadığını doğruluyor.
- Eski `local_delivery` testlerine kayıt ekleyerek hatayı örten bir çözüm uygulanmadı; yeni güvenlik sözleşmesi bu kayıtlı uygulamaları eski iş akışında bilerek reddediyor.
- Toplu seçilmiş regresyon **86/86 başarılı**, Hızlı profil **43/43 başarılı**. İmzalama onayı, yanlış anahtar ve SHA reddi gibi olumsuz güvenlik durumları testlerden çıkarılmadı.
- **Kalan:** XML'deki diğer hatalar arasında `schema=1` -> `schema=2` geçişi, terk edilmiş uygulama-özel iş akışları, eski UI kod metni beklentileri ve bazı gerçek arayüz/günlük davranışı şüpheleri bulunuyor. Bunlar otomatik temizlenmedi veya pytest'ten gizlenmedi. Tam Windows regresyonu tekrar çalıştırılmalıdır; r294 yayın onaylı değildir.

### Başlangıç raporunda en çok hata içeren test grupları

| Grup | Başlangıçta hatalı test |
|---|---:|
| `tests.test_signed_package_import` | 20 |
| `tests.test_local_delivery` | 15 |
| `tests.test_local_source_menu` | 13 |
| `tests.test_signing_attestation` | 13 |
| `tests.test_managed_job_recovery` | 11 |
| `tests.test_ready_package_pipeline_1320` | 11 |
| `tests.test_update_manifest_recovery` | 10 |
| `tests.test_workflow` | 10 |
| `tests.test_recovered_features` | 9 |
| `tests.test_report_attestation_pipeline` | 9 |
| `tests.test_runner_artifact_auto.AutoTests` | 9 |
| `tests.test_automatic_signing` | 8 |
| `tests.test_report_transfer` | 8 |
| `tests.test_runner_artifact_verify.ArtifactInspectionTests` | 8 |
| `tests.test_transfer_inbox` | 8 |
| `tests.test_auto_release_readiness` | 7 |
| `tests.test_build_recipes` | 7 |
| `tests.test_common_evidence_link.LinkReviewTests` | 7 |

Not: Yukarıdaki başlangıç hata sayıları güncel r294 durumunu göstermez; düzeltilen ve hâlâ başarısız testler birlikte r293 Windows raporundan alınmıştır.


### r294 ek doğrulama: aktarım ve GitHub artefaktları

- `test_transfer_inbox.py` ve `test_transfer_quarantine.py` eski sabit uygulama listesine bağlı kalmadan, test sırasında üretilen ve işlem klasörlerinden **ayrı tutulan** kayıtlarla çalışıyor. Böylece aktarım gelen kutusunun tam üç dosya koşulu değiştirilmedi.
- `test_runner_artifact_auto.py`, `test_runner_artifact_verify.py`, `test_runner_artifact_download.py` testleri geçici GitHub eşlemesi kullanıyor. SHA-256, ZIP path traversal, run ID, sahte imza/yayın yetkisi reddi korunuyor.
- Birleşik değiştirilmiş test seçkisi: **126/126 geçti**; ayrıca seçili Hızlı profil **43/43 geçti**. Bu iki sonuç birleştirilmiş toplam test sayısı değildir.
- Ürün kodunun yayın güveni, imza doğrulaması veya genel paketleme engelleri değiştirilmedi. Yalnızca hatalı eski test hazırlıkları ve beklentileri güncellendi.
- `test_local_delivery.py`, `test_ready_package_pipeline_1320.py`, `test_automatic_signing.py` dahil eski şema/iş akışı kullanan testler çözülmüş olarak işaretlenmemiştir.


## r295 — Gerçek test envanteri temizliği

Bu sürümde **5 dosya fiziksel olarak silindi**, 1 güncel sözleşme test dosyası eklendi. Test modülü sayısı 564 → 560. Silinenler: `test_dashboard_modern_r44.py`, `test_r158_dashboard_navigation.py`, `test_dashboard_journal_layout_135.py`, `test_expert_compact_3_to_7_r48.py`, `test_r88_dashboard_history_settings_final_contract.py`. Güncel ve halen geçerli kontroller `tests/test_current_dashboard_and_expert_contract.py` altında birleştirildi.

**Gerekçe:** Eski `expert-test` rotası, 720/780 piksel eşikleri, 92px kart yüksekliği ve `outer.addWidget(primary_widget)` yasağı güncel uygulama ile çelişiyordu. Geri kalan kontroller kaldırılmadı; güncel satırlarla uyumlu biçimde korundu. Mevcut `tests/test_r225_navigation_dashboard.py`, `tests/test_expert_common_visual_r28.py` ve Qt yerleşim testleri ayrıntılı navigasyon/arayüz korumasını sürdürür.

Bu çalışma 410 Windows regresyon hatasının tamamen düzeldiği anlamına gelmez. Güvenlik odaklı eski testleri sırf geçsin diye silmedik. Python/PySide6 Windows tam test yeniden yapılmadan yayın onayı yoktur.


## r296 Test envanteri temizliği (20 Kasım 2026)
- r295'teki 560 test modülünden, `tests/test_r225_navigation_dashboard.py` kaldırıldı. Kendine özgü Test Merkezi rotası kontrolleri `tests/test_current_dashboard_and_expert_contract.py` içine taşındı; güncel dashboard kartları ve hedefleri zaten aynı dosyada doğrulanıyordu. Kalan 559 modül.
- `tests/test_automatic_mode.py` içinde `_check_registered_source()` fonksiyonunun eski içerik gövdesini arayan beklenti, güncel `_check_expert_source()` delegasyonuna ve kaynak kontrolünün paketleme başlatmaması şartına uyarlandı.
- Testlerin kaldırılması güvenlik denetimi kaldırma amacı taşımaz: tam Windows regresyonu bu ortamda çalıştırılmamıştır; r293 kaynaklı XML sonuçları r296 için başarılı kabul edilemez.
- Önceki versiyonlardan devralınmış bütün test uyumsuzlukları çözülmüş değildir.

## r297 — Fiziksel test temizliği, 20 Kasım 2026

- **Temel kaynak:** r296 ZIP. Test modülü sayısı 559'dan **553'e** indirildi.
- Eski r12/r15/r16/r17/r20/r22/r27 testleri aynı kaynak formu genişliği (520 px), sabit 44 px yüksekliği, aşama göstergesi (42 px), geri düğmesi ve QSS düzenini büyük ölçüde tekrarlıyordu. **Yedi test dosyası gerçekten silindi**; korunacak kontroller `tests/test_current_expert_source_geometry_contract.py` içine birleştirildi.
- `test_source_combo_height_r27.py` hâlâ eski `app_choice_frame` satır indeksini 1 bekliyordu; mevcut üretim kodu 2. satıra yerleştiriyor. Güncel sözleşmeye taşınan kontrolde doğru yerleşim kullanıldı. Uygulama kodu ve güvenlik kapıları değiştirilmedi.
- Çok sayıda parametrik string eşleşmesi yerine birleştirilmiş davranış grupları içinde karşılaştırma tercih edildi; yalnızca test modülü sayısı düşürülmedi, parçalı test vakası şişkinliği de azaltıldı.
- **Yerel sonuç:** güncel geometri, tek alan, combo ve uzman görsel sözleşme grupları birlikte **29/29 başarılı**; Hızlı profil **43/43 başarılı**.
- **Sınır:** Gerçek Windows/PySide6 arayüzü, tam standart profil ve 3.000+ testlik regresyon yeniden çalıştırılmadı. r293 Windows XML'deki 363 başarısızlık ve 47 hata r297 sonucu değildir. Tam regresyon onayı ve yayın yetkisi verilmedi.
- Sonraki gerçek temizlik adayları diğer eski kaynak/arayüz görsel sözleşmeleri; kayıt ve yayın şeması hataları ise test silerek değil güncel fixture ve gerçek kod doğrulamasıyla çözülmelidir.


## r298 — Kayıtlı uygulama paket/imza sözleşmesi (20 Kasım 2026)

- `tests/test_build_recipes.py`: eski sabit RunDows/Öğretmen Asistanı yetki
  varsayımları kaldırıldı; doğrulanmış kullanıcı kayıtlarıyla genel profilin
  **yayın yetkisi üretmediği** ve kayıtsız uygulamanın reddedildiği ölçülüyor.
- `tests/conftest.py`: opt-in geçici kayıt fixture'ı kayıt okuyan `release_flow`
  alias'ını da yalıtıyor; kalıcı kullanıcı kayıtlarına dokunmuyor.
- `automatic_signing.sign_candidate`: önce disk üzerindeki ad/konum/zaman ve
  `verify_receipt` denetimleri, sonra normalleştirilmiş `schema=2` kimliği.
- `common_artifact_receipt.create/verify`: kayıtlı projelerin `schema=2` paket
  kayıtları, geçerli dosya SHA-256 ve **güncel kayıtlı kaynak depo** kimliği
  üzerinden doğrulanıyor. İmzalama sırasında eksik paket kaydı oluşturulmuyor.
- `update_manifest.manifest_bytes`: kayıtlı updater uygulamalarında sabit imza
  sözleşmesindeki `TAG_PREFIX`, PackPilot'ın kendi imzalı updater formatında
  ise mevcut statik sözleşme kullanılıyor.
- Güncellenen otomatik imza testlerinde `schema=2` örnek kayıtları; bozuk ve eksik
  paket kaydı için açık ret regresyonları var.
- Yalıtılmış hedefli çalıştırma: kayıt/şema/imzalama 44/44, yayın taslağı/
  imza adayı/mevcut kaynak sözleşmesi 37/37 başarılı. Toplam 81 test sonucu
  iki ayrı komuttan gelir; tam regresyon değildir.
- `test_signed_package_import.py` eski `schema=1` ile kayıtlı uygulama paketi
  oluşturduğu için başarısız testler içeriyor. Eski workflow entegrasyonunun iki
  testi de bu gruptan hariç tutuldu. Bu testler **silinmedi, atlanmış veya
  geçmiş gibi kaydedilmedi**.
- Fiziksel test temizliği bu turda yok: 553 → 553 modül.
- Windows/PySide6 tam test ve gerçek Setup/güncelleme zinciri doğrulanmadı;
  **yayın onayı verilmedi**.

## r299 — Kayıtlı uygulamanın imzalı paketini içe aktarma (20 Kasım 2026)

- **Ürün kodu:** `signed_package_import.py` schema=2 kayıtlarını `build_receipt.verify_receipt()` ile normalize edip, SHA-256/PE/dosya adı ve kayıtlı repo kimliğini doğruladıktan sonra kullanıyor. Eski schema=1, kayıtlı uygulama için kabul edilmiyor. Paket imzaları güvenilir açık anahtarla doğrulanmaya devam ediyor.
- **CLI:** `recovery_cli.py` mevcut `.receipt.json` dosyasını iş kaydı oluşturmadan önce doğrulayıp normalize ediyor; `delivery.app_id` kaynaklı kimlik kullanımını destekliyor.
- **Yayın etiketi:** `common_release_layout.py` yalnızca önceden doğrulanmış güncelleyici etiket sözleşmesi olan uygulamalarda `TAG_PREFIX` kullanıyor. Diğer kayıtlı projelerde mevcut dinamik etiket davranışı sürüyor. Yayın yetkisi verilmedi.
- **Testler:** `test_signed_package_import.py` güncel schema=2 geçici örnekleriyle yenilendi; eski schema=1 ile kayıtlı ürün içe aktarımı için açık ret testi korundu. `test_automatic_signing.py` içindeki iki tekrarlı/eskimiş legacy workflow entegrasyon testi tek güvenli ret testine birleştirildi. Fiziksel test dosyası sayısı 553 olarak kaldı, test vakası sayısı 1 azaldı.
- **Doğrulama:** seçili beş regresyon modülünde 49/49 başarılı; Quick profili 43/43 başarılı. Tam Windows regresyonu, gerçek GitHub yayın akışı ve gerçek kurulum testi **yapılmadı**. r299 yayın onaylı değildir.

## r300 — Öncelikli yayın ve günlük incelemesi (20 Kasım 2026)

- `tests/test_auto_release_readiness.py` mevcut r299 üzerinde yeniden çalıştırıldı: 23/23. Uzak depo, taslak sahipliği, asset hash, sürüm düşürme ve yayın onay kapıları korundu; kanıtlanmış yeni bir yayın hazırlığı ürün hatası bulunmadığından bu bölümde üretim kodu değiştirilmedi.
- `journal_log_source.py` ile kaynak inceleme görünümü etkin olsa dahi kaynak olayları boşsa gerçek operasyon kayıtlarının ayrıntılı günlükte ve kopyalamada kullanılmasını sağlayan seçim kuralı eklendi. `main.py` bu ortak kuralı hem görüntülemede hem panoya kopyalamada kullanır.
- `tests/test_current_journal_log_selection.py` (4 başsız test) eklendi; `tests/test_automatic_mode_ui.py` dosyasına gerçek Qt ile doğrulanacak bir test eklendi. Eski bir statik satır eşitliği beklentisi ortak seçiciyi ölçmek üzere güncellendi.
- **Doğrulanan:** seçili hazırlık/yayın/günlük testleri 44/44; Hızlı profil 43/43. **Doğrulanmayan:** Windows Qt arayüzü, tam regresyon ve gerçek yayın/kurulum. Test modülü sayısı 553→554 (koruyucu regresyon ilavesi); bu turda dosya silme veya genel temizlik yapıldığı iddia edilmez.

## r301 — Tarifsiz Python projesinde yapılandırılmış geçici derleme
- Kayıtlı Python projesinde kaynakta `.spec` yoksa `common_local_build._registered_generic_plan` tekil/güvenli `.py` giriş dosyasını doğrulayarak `generic_exe.py --entry` çağrısına yönlendirir. `generic_exe.py` kendi izole PyInstaller komutunu, seçilmiş paket tercihlerini ve test kanıtını kullanır.
- `common_build_adapter.inspect` yeni aday yolunu **yayın yetkisi vermeden** yalnızca aday olarak bildirir.
- Eski `local_delivery` kayıtlı uygulamalarda halen güvenli biçimde reddedilir. Belirsiz giriş dosyası, symlink ve kayıtsız uygulama engelleri korunur.
- Yeni dört Python-yol testi eklendi. İlgili seçili testler **73/73**, Hızlı profil **43/43** geçti. Bu test kümeleri örtüşebilir; toplam bağımsız test sayısı olarak toplanmamalıdır.
- Windows Qt arayüzü, gerçek PyInstaller derlemesi ve tam regresyon bu Linux ortamında doğrulanmadı. Bu paket yayın onaylı değildir.


## r302 — Windows tam regresyonu sonrası odaklı düzeltmeler (20 Kasım 2026)

Kaynak: r301 üzerinde Windows tam regresyonunda 3449 raporlanmış test: 3232 geçti, 189 başarısız, 27 hata, 1 atlandı. r302 için Windows tam regresyon **henüz tekrar çalıştırılmadı**.

- `tests/conftest.py`: yalnızca isteyen testlere yalıtılmış uygulama kaydı; kendi fonksiyon referansını önceden alan modüllerde de aynı geçici kayıt kullanılır.
- `tests/schema2_fixture.py`: test EXE için `schema=2` unsigned candidate kayıtları. İmzalama/yayın izni vermez. Üretim schema=1 koruması gevşetilmedi.
- `tests/test_ready_package_pipeline_1320.py`, `tests/test_release_source_gates_1320.py`, `tests/test_verified_jobs_1319.py`: güvenli ret ve sürüm/kaynak kanıtları gerçek schema=2 test kanıtıyla korunur.
- `tests/test_github_actions_import.py`: unittest testleri kendi geçici reposunu `patch.dict` ile kaydeder, canlı ağ kullanılmaz.
- `tests/test_generic_package_review.py`: test uygulamasına özgü Windows/extension tanımı kayıttan gelir.
- `tests/test_runner_preflight.py`, `tests/test_runner_workflow_check.py`, `tests/test_runner_status.py`, `tests/test_runner_setup_plan.py`: repository beklenen değerleri geçici test kaydından alınır.
- `workflow.py`: doğrulanan schema=2 kaydının normalize edilen uygulama kimliği ve sürümüyle çıktı eşleştirilir, eski kayıtlara örtük izin verilmez.
- `tests/test_fresh_workflow.py`: taze çıktı için schema=2 kanıtı; güncel GUI genel derleme hattı kontrolleri.
- `test_release_center_profiles.py`, `tests/test_update_manifest_recovery.py`: mevcut yayımlanmış güncelleyici sözleşmesi etiketlerinin büyük/küçük harfleri korunur.
- `tests/test_r88_shared_catalog_initialization.py`: test dinamik kayıt yolu bağımlılığını açıkça besler.

**Doğrulama:** Aynı anda seçili 127 test geçti; bağımsız 9 fresh-workspace testi; bağımsız 29 version/build testi; bağımsız 43 Quick testi geçti. Bu kümeler birbirinin aynısı gibi toplanıp tam regresyon sayılmaz. Python AST ve ZIP envanteri ayrıca kontrol edildi.

**Kalanlar:** eski uygulama adına özel workflow ve kaynak betiği testleri, gerçek Qt işaretleşmesi/zamanlama testleri ve eski görsel snapshot testleri henüz tümüyle uyarlanmadı. Özellikle Windows/PySide6 üzerinde tam regresyon yeniden çalıştırılmadan yayın onayı verilemez.


## r302 — Windows tam regresyonu sonrası odaklı düzeltmeler (20 Kasım 2026)

Kaynak: r301 üzerinde Windows tam regresyonunda 3449 raporlanmış test: 3232 geçti, 189 başarısız, 27 hata, 1 atlandı. r302 için Windows tam regresyon **henüz tekrar çalıştırılmadı**.

- `tests/conftest.py`: yalnızca isteyen testlere yalıtılmış uygulama kaydı; kendi fonksiyon referansını önceden alan modüllerde de aynı geçici kayıt kullanılır.
- `tests/schema2_fixture.py`: test EXE için `schema=2` unsigned candidate kayıtları. İmzalama/yayın izni vermez. Üretim schema=1 koruması gevşetilmedi.
- `tests/test_ready_package_pipeline_1320.py`, `tests/test_release_source_gates_1320.py`, `tests/test_verified_jobs_1319.py`: güvenli ret ve sürüm/kaynak kanıtları gerçek schema=2 test kanıtıyla korunur.
- `tests/test_github_actions_import.py`: unittest testleri kendi geçici reposunu `patch.dict` ile kaydeder, canlı ağ kullanılmaz.
- `tests/test_generic_package_review.py`: test uygulamasına özgü Windows/extension tanımı kayıttan gelir.
- `tests/test_runner_preflight.py`, `tests/test_runner_workflow_check.py`, `tests/test_runner_status.py`, `tests/test_runner_setup_plan.py`: repository beklenen değerleri geçici test kaydından alınır.
- `workflow.py`: doğrulanan schema=2 kaydının normalize edilen uygulama kimliği ve sürümüyle çıktı eşleştirilir, eski kayıtlara örtük izin verilmez.
- `tests/test_fresh_workflow.py`: taze çıktı için schema=2 kanıtı; güncel GUI genel derleme hattı kontrolleri.
- `test_release_center_profiles.py`, `tests/test_update_manifest_recovery.py`: mevcut yayımlanmış güncelleyici sözleşmesi etiketlerinin büyük/küçük harfleri korunur.
- `tests/test_r88_shared_catalog_initialization.py`: test dinamik kayıt yolu bağımlılığını açıkça besler.

**Doğrulama:** Aynı anda seçili 127 test geçti; bağımsız 9 fresh-workspace testi; bağımsız 29 version/build testi; bağımsız 43 Quick testi geçti. Bu kümeler birbirinin aynısı gibi toplanıp tam regresyon sayılmaz. Python AST ve ZIP envanteri ayrıca kontrol edildi.

**Kalanlar:** eski uygulama adına özel workflow ve kaynak betiği testleri, gerçek Qt işaretleşmesi/zamanlama testleri ve eski görsel snapshot testleri henüz tümüyle uyarlanmadı. Özellikle Windows/PySide6 üzerinde tam regresyon yeniden çalıştırılmadan yayın onayı verilemez.

## r304 — Gerçek test ilerlemesi ve günlük görünümü

- `packaging_test_progress.py`: pytest collection/teardown sayısı ile başarılı, başarısız, hata ve atlanan sayaçlarını gerçek raporlardan çıkarır. Kurulum veya teardown hataları başarı sayılmaz.
- `main_workflow_actions.py`, `main.py`: ortak iş akışında gerçek test tamamlanma yüzdesi ve sonuç sayacı gösterilir. Test aşaması yüzde etiketi ağırlıklı tahmin yerine tamamlanan/toplamdır. Genel paketleme göstergesi kaynak ve derleme dahil aşama ağırlığıyla ayrı kalır.
- `generic_exe.py`: PackPilot'ın proje test yolunda `--maxfail=1` kaldırıldı; testlerin bitmesi ve güvenlik kapısı farklı kavramlardır.
- `worker_operation_start.py`: yeni işlem önceki test sayacını sıfırlar.
- `tests/test_current_real_test_progress.py`: sayaç, sonuç ayrımı, özet/ayrıntı ve kesintisiz test yolu regresyonu.
- Testler: ilgili grup 28/28, Hızlı profil 43/43 geçti. Linux ortamında PySide6 bulunmadığından Windows canlı Qt ve tam regresyon doğrulanmadı.


## r304 Test politikası
Uzman ve Otomatik Modlarda derleme öncesi pytest ilk başarısız/hatalı testte durur (`--maxfail=1`); sonraki derleme kapısı kapalı kalır. Test Merkezi bağımsızdır; "Hata olsa da diğer testlere devam et" seçeneği açıkken tam tanılama sürer, kapatılırsa ilk hatada durur. Gerçek test sayaçları ve kompakt aşama günlüğü korunur. Windows tam regresyonu bu ortamda çalıştırılmadı.


## r305 — 20 Kasım 2026 Windows regresyon kök nedenleri

Dayanak: `regresyon-20261120-230546-613.xml` + `.log` (r302 kaynağı,
3.449 test, 139 başarısız, 3 hata, 1 atlama); önceki r301 raporunda
189 başarısız, 27 hata vardı. Farkların hepsi birebir düzeltme sayısı değildir.

Düzeltilen / güncellenen başlıca gruplar:

1. **Kaynak kimliği:** `PACKAGE_INFO.json` ve `VERSION.txt` artık aynı
   semantik sürümü doğrular; geliştirme revizyonu ayrı kaydedilir. r88 kaynak
   paketleme ve r95 kendini paketleme koruma testleri geçer.
2. **Salt-okunur kayıt:** Eski kaynak inceleme yardımcısı yalnız gerçekten
   etkin kayıtlı proje için çalışır; görünen adı boş `catalog.APPLICATIONS`
   yerine kayıtlı proje adından alır. Kayıtsız kaynak yine reddedilir.
3. **Gerçek kaynak isimleri:** Masaüstü ürününün özgün/native adı (ör.
   `OgretmenAsistani`) ve görünen adı (ör. `Öğretmen Asistanı`) tüm yerel/ZIP
   kaynak önizleme yollarında ayrı korunur.
4. **Doğrulanmış kanıt:** Testlerin artık imzalama/yayına yetki vermeyen
   `schema=2` gerçek SHA-256 ve PE/teslim kimliği kontrollerini kullanması
   sağlandı; kayıtlı uygulamaya legacy receipt verme açılmadı.
5. **Yayın etiketi:** Güvenli temizleme testi `rundows-v` gibi sabit beklenti
   yerine `layout()` ile uygulamanın gerçek `RunDows-v` sözleşmesini kullanır.
6. **Test yalıtımı:** Başka testte geçici oluşturulan eski uygulama/kategori/
   GitHub liste girdileri test sonunda geri alınır. Yeni bir Python sürecinde
   kayıtlı depo testi açıkça kendi geçici kayıt dosyasını kullanır.
7. **Arayüz kontrolleri:** Test Merkezi'nin 7. ana menü oluşu, `force=True`
   ön kontrol yenileme, yeni buton yerleşimi ve sabit aşama navigasyonu
   testlerde güncel gerçek sözleşmeyle eşleştirildi.
8. **Qt kapanışının gerçek riski:** r302 smoke hatası `QThread: Destroyed while
   thread is still running` idi. Smoke başlangıcında gereksiz çalışanların
   başlaması önlenip gerçek kapanış engelleri beklenir; **Windows test edilmedi**.
9. **Eski akışlar:** `workflow`, `automatic_draft_pipeline` ve özel uygulama
   komutları kaydedilmiş uygulamalara hâlâ kapalıdır. Testler bu ret davranışını
   sınar; güncel derleme ise genel motor ve onaylanmış kanıt üzerinden ilerler.

r305 hedefli Linux test sonuçları: `176 passed, 12 deselected` (GUI içeren
bazı senaryolar seçilmedi), ayrı 4/4 yeni regresyon, 43/43 Quick. Standard
test toplama PySide6 yokluğu nedeniyle durdu. Bunlar Windows tam testin
başarılı olduğu anlamına gelmez.

### Henüz çözülmüş sayılmayan Windows test kümeleri

- `test_recovery_pipeline_integration.py`: üç eski tam zincir denemesi artık
  açıkça emekli edilen `common_job_build` yolunu kullanıyor. Genel iş motoru
  ile uçtan uca eşdeğer senaryolar ayrıca doğrulanmadan bu testler silinmez.
- `test_automatic_mode_ui.py` testindeki `journal_report_open` ve diğer Qt
  etkinleşme/zamanlama durumları Windows'ta gerçek canlı koşum gerektirir.
- Yayın oturumu, ilk yayın, Uzman Modu seçimleri ve `schema=2` kaynak-iş kimlik
  zincirinin geri kalan tam Windows senaryoları henüz doğrulanmadı.

Korunan kurallar: Uzman/Otomatik Modda ilk başarısız kaynak testi derlemeyi,
imzalamayı ve yayını engeller. Test Merkezi'nde durma/devam seçeneği ayrıdır.
Geçici betik ve `-Version` davranışı korunur. Onaysız yayın yoktur.


## r306 — Windows regresyon takibi

- r305 Windows XML: 3460 toplam, 3377 geçti, 79 başarısız, 3 hata, 1 atlanan.
- Eski sabit depo üzerinden StopIteration veren 8 karantina attestation testi yalıtılmış kayıt fixtures ile düzeltildi; ürün güvenlik koşulu değiştirilmedi.
- Uzman kaynak incelemesinin `test_recipe` alanı açıklayıcı etiket içeriyor; iki eski test bu gerçek sunum sözleşmesine uyarlandı.
- Kaynak logo seçimi, Qt asenkron çalışanları ve eski workflow testlerindeki diğer hatalar halen açık; tam regresyon geçti iddiası yok.

- Ek bulgu: `test_expert_source_r60` fixture PNG baytlarını `.ico` uzantısıyla sunuyordu. Test resmi `.png` uzantısına alınarak görsel biçim doğrulaması korunmuştur; iki metadata senaryosu geçti.

- Ek bulgu: `test_expert_source_r60` fixture PNG baytlarını `.ico` uzantısıyla sunuyordu. Test resmi `.png` uzantısına alınarak görsel biçim doğrulaması korunmuştur; iki metadata senaryosu geçti.

## r307 durum ve kapsam

* Girdi: `regresyon-20261120-235243-920.xml` (r305 Windows; 79 FAIL, 3 ERROR, 1 SKIP).
* Dosya: `REGRESYON_R305_ACIK_TESTLER.tsv` (82 hata/hatalı testin tam kimliği ve ilk hata satırı).
* Yerel hedefli doğrulama: 45 PASSED. PySide6 kurulu olmadığı için Windows Qt testleri koşulmadı.
* Eski kayıt zorunluluğu, schema=2, yayın imzası, güvenli etiket, derleme ilk hatada durma ve kullanıcı onayı gevşetilmedi.
* Windows tam regresyonu yeşil değil; r307 geliştirme adayı olarak değerlendirilmelidir.


## r308 — Test uyumu ve fail-fast düzenlemesi

Ayrıntılı denetim, değişen dosyalar, doğrulanan ve kalan Windows grupları için `R308_KALAN_TESTLER_TEKNIK_INCELEME.md` dosyasına bakın. Önceki tam regresyon sonucu hâlâ 79 failure, 3 error (r305 XML); r308 tam Windows regresyonu yoktur.


## r310
42 başarısız r309 Windows testi yeniden sınıflandırıldı; kaynak listesinin yenileme sırasında seçimi görünür tutması düzeltildi. 95 seçili başsız test geçti. Tam Windows regresyonu ve Qt canlı testleri doğrulanmadı. Ayrıntı için `R310_REGRESYON_DUZELTMELERI_VE_DOGRULAMA.md`.


## r311
`R311_KALAN_TESTLER_DURUM.md` içinde değişiklikler ve açık Windows Qt testleri belgelenmiştir.


## r312 — Windows kalan 10 testi

Güncelleyici sözleşmesi doğrulanmadan yayın rotası açılmaması ve kaynak inceleme günlüğünün işlem kanıtını maskelememesi düzeltildi. `R312_Windows_Kalan_10_Teknik_Rapor.md` raporundaki Windows testleri hâlâ doğrulama gerektirir.

### r313
Kaynak: r312 Windows 10 koşulu, 7 PASS / 3 FAIL. Fixture/yönlendirme iyileştirmeleri ve gerekçeleri `R313_SON_UC_TEST_DURUM.md` içindedir. Üretim güvenlik kapısı değiştirilmedi.


## r317 Ortak app_id kimligi
Ayrintilar `R317_ORTAK_APP_ID_KIMLIK_VE_YAYIN.md` dosyasinda. Eski kayit ID'leri korunur; derleme, imza ve yayin hazirliginda dogrulanmis kaynak `app_id` eslemesi kullanilir. Windows tam regresyonu ve yayin dogrulamasi henuz tamamlanmadi.


## r319 sınırları
59 ilgili yerel test geçti, 2 atlandı, 10 Qt bağımlı test seçilmedi. Eski istemciye otomatik geçiş yapılmış sayılmaz. Gerçek GitHub yayını yok.

## r438 regresyon altıncı hata düzeltmesi — 23 Kasım 2026

- Windows devam regresyonu `tests/test_r432_dependency_policy.py::test_experimental_retries_direct_pin_and_records_substitution` testinde durdu (önceden 3.245 test atlandı, 31 başarılı, 1 başarısız).
- Neden: `r432` testinin sahte venv çalıştırıcısı Linux'a özgü `bin/python` oluşturuyor, gerçek üretim kodu Windows'ta doğru biçimde `Scripts/python.exe` arıyor. Üretim hata denetimi değiştirilmedi.
- Aynı sahte çalıştırıcı deseninin bulunduğu `r432`, `r433`, `r434`, `r435` test dosyalarında platforma uygun yürütücü yolu kullanıldı. Güvenlik reddi ve bağımlılık denetimi olduğu gibi korundu.
- Yerel Linux hedefli kontrol: `r431`–`r435` ilgili testleri **23 geçti**. Windows tam regresyonu henüz yeniden çalıştırılmadı.
- Devam başlangıcı: `tests/test_r432_dependency_policy.py::test_experimental_retries_direct_pin_and_records_substitution`; ilk 3.276 test atlanabilir. Kalan testlerin başarı durumu henüz bilinmiyor.

## r438 — Arayüz yanıt verme, aşama odağı ve imzalama geri bildirimi

- Uzun proje testlerinde PACKAGING_PROGRESS kayıtlarının **tamamı** iş modeline alınmaya devam eder; yalnızca Qt ilerleme göstergesinin görsel yeniden çizimi 150 ms içinde tekleştirilir. Hata bildirimleri geciktirilmez.
- Ayrıntılı işlem günlüğü ve gerçek test kanıtları kaybolmaz; duraklatma, devam, iptal ve ilk hatada durma politikalarına dokunulmadı.
- Derleme/paketleme sırasında önceki başarıyla doğrulanmış test adımları yeni aktif aşamanın iş listesine taşınmaz. Gerçek `PROJECT_TESTS_DEFERRED`/`PROJECT_TESTS_SKIPPED` kanıtı varsa eksik test doğrulaması ayrıca bekleyen iş olarak görüntülenir; test geçilmiş sayılmaz.
- Uzman Modu'nun birincil `Paketi İmzala` düğmesi, kaynak/versiyon/derleme makbuzu eksikliğinde sessizce pasif kalmak yerine doğrulama hatasının nedenini kullanıcıya gösterir. Doğrulanmamış paket imzalanmaz. Eksik anahtar ancak geçerli derleme kanıtı doğrulandıktan sonra kullanıcıya onaylatılır.
- Otomatik regresyon: `tests/test_r438_ui_responsiveness_and_sign_feedback.py`; gerçek Windows / PySide6 etkileşim kabulü ayrıca yapılmalıdır.

## r438 — Otomatik Mod: sekiz aşamanın canlı alt iş açıklamaları

Uzman Modu için tanımlı 26 alt iş ve `SUBSTEP_FOOTER_TEXT` metinleri değişmedi.
Otomatik Mod'un kompakt aşama görünümü `automatic_footer()` ile aynı
`current_substep_footer()` seçicisini kullanır; `main.py` görünümü yenilerken
ve toplam ilerlemeyi çizerken ilgili açıklamayı alt başlığa yansıtır.
Gerçek yayın işçisinin `[1]`–`[5]` olayları sadece `universal_release_review`
işleminde bilinen taslak/yayın etiketleriyle eşleşirse işlenir. Taslak
onaylanmadan yayınlandı sayılmaz; bu değişiklik güvenlik kanıtı değildir.
Hedefli regresyon: `tests/test_r438_auto_mode_eight_stage_dynamic_footer.py`.
