# Mahzen

Hassas dosyaları internete/buluta çıkmadan, bilgisayarında şifreli bir kasada saklayan küçük bir Python projesi.
Hesap yok, sunucu yok, ağ bağlantısı yok: her şey yalnızca bu bilgisayarda.

Şu an: şifreleme çekirdeği, kasa mantığı, komut satırı ve **CustomTkinter masaüstü arayüzü** hazır.
Lisans: [MIT](LICENSE) · Sürüm notları: [CHANGELOG](CHANGELOG.md) · Güvenlik bildirimi: [SECURITY](SECURITY.md)

## VS Code ile kurulum (Windows)

```powershell
# proje klasöründe (içinde requirements.txt olan klasör)
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest
```

> Windows "Uygulama Denetimi" imzasız `pytest.exe` / `pip.exe` başlatıcılarını engelleyebilir. Hep `python -m pytest` ve `python -m pip` kullan: Python'un kendisi imzalıdır, engellenmez.

VS Code'da `Ctrl+Shift+P` → **Python: Select Interpreter** → `.venv`. PowerShell'de script çalıştırma hatası alırsan: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

## Arayüzü açmak

```powershell
python -m mahzen          # argümansız çalıştırınca arayüz açılır
python -m mahzen gui      # aynısı
Mahzen.bat                # çift tıkla (konsol penceresi olmadan açar)
```

**Kasa ekranı:** ekle, aç (çift tıkla), çıkar, sil, yeniden adlandır, ara, kasayı doğrula, yedek al.

- **Parola öner:** kasa oluştururken/parola değiştirirken "Öner" güçlü ve rastgele (20 karakter, karışan harfler hariç) bir parola üretir. "Kopyala" panoya alır ve **30 saniye sonra panoyu temizler**. Parolayı bir yere kaydetmeyi unutma.
- **Güç göstergesi:** elle yazılan parolalar için kaba bir tahmindir (gerçek kırma süresi değil). Asgari uzunluk **12 karakter**.
- **Çift tıkla aç:** dosya geçici bir klasöre çözülüp varsayılan programla açılır; kasa kilitlenince ya da uygulama kapanınca silinir.
- **Otomatik kilit:** hareketsizlikte (1/5/15/30 dk ya da Asla) ve istenirse **pencere küçültülünce** kasa kapanır. Bir işlem sürerken ya da dosya penceresi açıkken kilitlenmez.
- **Yanlış parola beklemesi:** 3 yanlış denemeden sonra 5, 10, 20, 40... en çok 300 saniye bekletir. Sayaç kapatıp açmakla sıfırlanmaz.
- **Ekran görüntüsü koruması** (Windows): varsayılan açık; pencere ekran görüntülerinde/kayıtlarında görünmez ya da siyah çıkar.
- **Kasayı doğrula:** her dosyayı çözmeyi dener, bozulan/eksik olanları listeler.
- **Yedek al:** kasayı (şifreli haliyle) tek bir zip yapar. Geri yüklemek için zip'i bir klasöre çıkar, Mahzen'de "Klasörü değiştir" ile o klasörü seç; aynı ana parolayla açılır.
- Ayarlar `%APPDATA%\Mahzen\settings.json` içindedir; gizli bilgi içermez.

## Mahzen.exe yapmak

Sanal ortam aktifken proje klasöründe: `build_exe.bat` → `dist\Mahzen\Mahzen.exe` (klasörün tamamı birlikte taşınmalı).

Windows "Uygulama Denetimi" imzasız `.exe`'leri engelleyebilir. Engellenirse `Mahzen.bat` ile aç (sanal ortamdaki imzalı `pythonw.exe` kullanılır). İmzalı `.exe` için kod imzalama gerekir.

## pip ile kurulum (isteğe bağlı)

```powershell
python -m pip install git+https://github.com/erva-nur03/mahzen
mahzen            # arayüzü açar (argümansız); komutlar için: mahzen --help
```

> `mahzen.exe` / `mahzen-gui.exe` başlatıcıları da imzasızdır; Windows Uygulama Denetimi engellerse `python -m mahzen` kullan.

## İndirdiğin sürümü doğrulama

Her GitHub sürümünde `SHA256SUMS.txt` bulunur. İndirdiğin dosyanın özetini karşılaştır:

```powershell
Get-FileHash .\Mahzen-v0.5.0-windows-x64-imzasiz.zip -Algorithm SHA256
```

Yayınlama (GitHub + Cloudflare Pages) ve kod imzalama için: [docs/YAYINLAMA.md](docs/YAYINLAMA.md), [docs/IMZALAMA.md](docs/IMZALAMA.md). Tanıtım sayfası `site/` klasöründedir.

## Komut satırı

```powershell
python -m mahzen init                  # kasa oluştur
python -m mahzen add belge.pdf         # dosyayı şifreleyip ekle
python -m mahzen list                  # listele
python -m mahzen get 1 -o cikti        # 1 numaralı dosyayı çöz
python -m mahzen rename 1 "yeni.pdf"   # yeniden adlandır
python -m mahzen verify                # bütünlük kontrolü
python -m mahzen backup yedek.zip      # şifreli yedek
python -m mahzen passwd                # ana parolayı değiştir
python -m mahzen rm 1                  # kasadan sil
```

Varsayılan kasa klasörü `mahzen_kasa/`; başka yer için `python -m mahzen --vault D:\kasam list`.

## Python'dan kullanım

```python
from mahzen import Vault

with Vault.create("kasam", "ana-parolam-123") as v:
    v.add_file("tapu.pdf")

with Vault.open("kasam", "ana-parolam-123") as v:
    for e in v.list_files():
        print(e.id, e.name, e.size)
    v.export_file(1, "cikti")
```

## Klasör yapısı

```
mahzen/
├── mahzen/
│   ├── crypto.py     # scrypt, AES-256-GCM, parçalı dosya şifreleme
│   ├── vault.py      # kasa: SQLite + blobs/ (iş parçacığı güvenli); aç/doğrula/yedek
│   ├── passwords.py  # parola önerisi ve güç tahmini
│   ├── throttle.py   # yanlış parola beklemesi
│   ├── idle.py       # hareketsizlik izleyicisi
│   ├── settings.py   # uygulama ayarları (JSON)
│   ├── cli.py        # komut satırı
│   ├── gui/app.py    # CustomTkinter arayüzü
│   ├── gui/protect.py# ekran görüntüsü koruması
│   └── utils.py, errors.py
├── tests/            # pytest
├── site/             # Cloudflare Pages tanıtım sayfası (statik)
├── docs/             # yayınlama ve kod imzalama rehberleri
├── tools/            # make_icon.py, checksums.py, set_repo.py
├── .github/workflows # CI (Windows+Linux testleri) ve sürüm paketi
├── run_mahzen.py     # PyInstaller giriş noktası
├── build_exe.bat, Mahzen.bat
└── requirements.txt, pyproject.toml, LICENSE
```

Arayüz yalnızca `Vault` sınıfını çağırır, kriptografiye dokunmaz.

## Tasarım

| Konu | Karar |
|---|---|
| Parola → anahtar | scrypt (N=2^18, r=8, p=1 ≈ 256 MiB, ~1 sn). Parola NFC normalize edilir (ş, ğ, İ aynı kalsın diye). Eski kasalar kendi (daha düşük) parametreleriyle açılır; parola değiştirince güncele geçer |
| Kasa anahtarı | Rastgele 32 bayt; parola anahtarıyla AES-256-GCM ile sarılır. **Parola değişince dosyalar yeniden şifrelenmez** |
| Dosya şifreleme | 1 MiB parçalarla AES-256-GCM; dosya başına ayrı anahtar (HKDF). Büyük dosyalar belleği doldurmaz |
| Kurcalama koruması | Başlık ve "son parça" bilgisi GCM AAD'sine girer; parça silme, sıra değiştirme, kısaltma tespit edilir |
| Dosya adları | **Şifreli** saklanır; diskteki blob adları rastgeledir |
| Dışa aktarma | Geçici `.part` dosyasına çözülür, doğrulama başarılıysa yerine konur; mevcut dosyayı ezmez |
| Kurtarma | **Bilerek yok.** Hesap, e-posta, telefon, kurtarma anahtarı yok; saldırı yüzeyini küçük tutmak için |

Kendi algoritmamızı yazmıyoruz; yalnızca `cryptography` kütüphanesinin hazır yapıları kullanılıyor.

## Güvenlik modeli (dürüst sınırlar)

**Korur:** Diskin/yedeğin çalınması, kasa klasörünün başkasına verilmesi, dosya içeriğinin ve adlarının okunması, blob'lara müdahale.

**Kasa klasörünü ele geçiren biri neyi deneyebilir?** Arayüzü hiç kullanmadan, kendi bilgisayarında parolayı sürekli deneyebilir. Arayüzdeki bekleme buna engel **değildir**. Buna karşı asıl koruma: **uzun parola** (12+ karakter; "Öner" ile üretilen ya da 5-6 kelimelik bir cümle) ve scrypt'in bellek/zaman maliyeti. Kısa ve tahmin edilebilir bir parola kasayı korumaz.

**Parola ipucu bilerek yok:** ipucu kasanın yanında şifresiz durmak zorunda olurdu ve saldırgana yardım ederdi.

**Korumaz / dikkat:**
- **Parolayı unutursan geri dönüş yok.**
- **Açıkta kalan üst bilgi:** dosya sayısı, boyutlar ve eklenme zamanları `vault.db` içinde şifresiz.
- **"Aç" ve "Çıkar" şifresiz kopya üretir.** Açılan dosya, program kapatılıp kasa kilitlenene kadar diskte (geçici klasörde, gerçek adıyla) şifresiz durur; değişiklikler kasaya yazılmaz. Windows "Son kullanılanlar", küçük resim ve arama dizini gibi izler bırakabilir. Dosya başka bir programda açıkken silinemezse, bir sonraki Mahzen açılışında temizlenir.
- **Ekran koruması** yalnızca Mahzen'in ana penceresini kapsar; açılan diyaloglar/dosyalar kapsanmaz. Telefonla ekran fotoğrafını engellemez.
- **Pano:** "Kopyala" ile kopyalanan parola Windows pano geçmişine (Win+V) düşebilir; 30 sn sonra temizlenmesi bunu kapsamaz.
- **Orijinal dosya:** `add` varsayılan olarak orijinali silmez. "Orijinali sil" normal silmedir; SSD, yedekler ve geri dönüşüm kutusu yüzünden güvenli imha **değildir**.
- **Çalışan bilgisayardaki zararlı yazılım:** keylogger, ekran görüntüsü, bellek okuma. Kasa açıkken anahtar bellektedir; Python'da baytları garantili silemeyiz.
- **Parola gücü göstergesi** kaba bir tahmindir; sözlük kelimelerinden oluşan cümleleri olduğundan güçlü gösterebilir.
- **Kasa klasörünün tümüyle silinmesi ya da eski bir kopyayla değiştirilmesi** (rollback) tespit edilmez.

## Yol haritası

1. ~~Proje iskeleti, şifreleme çekirdeği, SQLite kasa~~
2. ~~CustomTkinter arayüzü, otomatik kilit~~
3. ~~Parola önerisi, bekleme, aç/yeniden adlandır/doğrula/yedek~~
4. ~~GitHub hazırlığı (LICENSE, CI, sürüm paketi, SHA-256), tanıtım sayfası, simge~~ (yayınlamak için: [docs/YAYINLAMA.md](docs/YAYINLAMA.md))
5. İmzalı `.exe` ([docs/IMZALAMA.md](docs/IMZALAMA.md))
6. İsteğe bağlı: anahtar dosyası (ikinci faktör), sürükle-bırak. Dosya biçimini etkilediği için (anahtar dosyası) ve ek paket gerektirdiği için (sürükle-bırak) bilerek ertelendi
