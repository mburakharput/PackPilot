# r438 – İmzalama dosya seçimi kolaylıkları

- Dış paket kimliği EXE/ZIP adından **düzenlenebilir öneri** olarak gelir; kimlik imzalama öncesinde tekrar doğrulanır.
- Sürüm (`-v1.2.3`) ve mimari (`-x64`, `-64bit`) ekleri öneriden ayıklanır; kullanıcı değiştirilebilir.
- Dış paket ve önceki derleme dosya seçicileri önce var olan görünür paket çıktı klasörünü, sonra kayıtlı ortak çıktı klasörünü kullanır.
- Bulunmayan klasör oluşturulmaz; fallback klasöre geçilir.
- Eski imzalama/yayın güvenlik kapıları değiştirilmedi.
- Gerçek Windows Qt arayüzünde kabul testi gereklidir.
