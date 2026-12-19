# Güvenlik

Mahzen bir şifreleme aracıdır; güvenlik açıklarını ciddiye alıyoruz.

## Açık bildirme

**Lütfen güvenlik açıklarını herkese açık bir "issue" olarak yazma.**

GitHub'daki **Security → Report a vulnerability** (özel bildirim) bağlantısını kullan:
<https://github.com/erva-nur03/mahzen/security/advisories/new>

Bildirimde şunlar işimizi kolaylaştırır: etkilenen sürüm, açığı yeniden üretme adımları, sonucun ne olduğu (ör. "parola olmadan dosya adı okunabiliyor") ve varsa önerin.

Bildirimlere en kısa sürede dönmeye çalışırız. Bu bir gönüllü projedir; sabit bir yanıt süresi sözü veremeyiz.

## Kapsam

- `mahzen/crypto.py` ve `mahzen/vault.py`: şifreleme, anahtar türetme, dosya biçimi, yedek/geçici dosya işlemleri.
- Parola işleme, otomatik kilit ve geçici dosyaların temizlenmesi.

## Kapsam dışı (bilinen ve belgelenmiş sınırlar)

README'deki **"Güvenlik modeli (dürüst sınırlar)"** bölümünde açıkça yazılanlar tek başına açık sayılmaz; örneğin:

- Kasa klasörünü ele geçiren birinin parolayı çevrimdışı denemesi (koruma: uzun parola + scrypt maliyeti).
- Dosya sayısı, boyutları ve eklenme zamanlarının şifresiz olması.
- Çalışan bilgisayardaki zararlı yazılım (keylogger, bellek okuma).
- "Aç" ve "Çıkar" ile üretilen şifresiz kopyalar.

Bu sınırların kendisinde bir hata (ör. belgelenenden daha fazlasının sızması) bulduysan bildir.

## Desteklenen sürümler

Yalnızca en son sürüm düzeltme alır.
