# r438 — Mevcut derlemeden yerel imzalamaya devam

Sorun: Uzman Modu'nda doğrulanmış `FINAL_OUTPUT_VERIFIED` çıktısı yalnızca RAM'deki `_expert_build_verified_*` alanlarında kalıyordu. Uygulama yeniden açıldığında veya kaynak profili yenilendiğinde bu geçici alanlar sıfırlanıyor, ancak daha önce oluşturulmuş Windows paketi ve `.pilotage-receipts` kaydı diskte sağlam kalıyordu.

## Yeni işlem

1. Kaynak Yönetimi'nde **aynı uygulamayı ve kaynak seçimini**, paket ayarlarında **aynı hedef sürüm, uygulama adı ve AppId'yi** koruyun.
2. Uzman Modu → İmza ve Güvenlik → **Paketi İmzala**.
3. RAM'de doğrulanmış derleme kanıtı yoksa **Önceki derlemeye devam et** penceresinde **Evet** seçin.
4. Mevcut EXE/ZIP dosyasını seçin. Paket, `.pilotage-receipts/<teslim-klasörü>.json` veya eski `paket-kaydi.json` derleme makbuzuyla doğrulanır. Paket yolu, SHA-256, uygulama adı, AppId, sürüm ve kaynak parmak izi formatı denetlenir. GitHub kaynağında **doğrulanmış commit aynı olmalıdır**.
5. Paket özeti gösterilir; yerel Ed25519 imzası için ayrıca onay alınır. İmzalama, paket oluşturmadan ve testleri tekrarlamadan sürer. Anahtar yoksa önce yerel anahtar oluşturma onayı alınır.
6. İmzalama bitince imza ve anahtar parmak izi yeniden doğrulanır; **Yayın inceleme** ekranına geçilebilir.

**Önemli:** Eski yerel kaynak paketinin makbuzu, derleme öncesindeki tüm kaynak dosyalarını sonradan kesin olarak kanıtlayamayabilir. Bu yüzden kurtarma, `test`, `build` veya `package` aşamalarını geriye dönük başarılı ilan etmez. Yerel Ed25519 imzası **Windows Authenticode kod imzası veya yayın onayı değildir**. Yayın aşamasında ayrı kaynak, test, güven anahtarı ve yayın kanıtları doğrulanmadan otomatik yayımlama yapılamaz.

Paket veya kayıt bulunamazsa, dosya değiştirilmişse, sürüm/kimlik veya GitHub commit uyuşmazsa işlem durur. Var olan derleme üzerine yazılmaz.

## Hedefli doğrulama

`python -m pytest -q tests/test_r438_resume_existing_verified_build.py tests/test_expert_signing_primary_r53.py tests/test_r363_verified_expert_sign_progress.py tests/test_r365_expert_start_and_sign_wiring.py`

Tam Windows/PySide6 regresyonu bu çalışma ortamında çalıştırılmadı; kullanıcı ortamında ayrıca doğrulanmalıdır.
