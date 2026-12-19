# Yayınlama rehberi: GitHub + Cloudflare Pages

Bu adımlar sırayla yapılır. Komutlar proje klasöründe (içinde `requirements.txt` olan klasör) çalıştırılır.

## 0. Hazırlık (bir kerelik)

1. GitHub hesabında **iki adımlı doğrulamayı (2FA) aç**. İleride kod imzalama başvurusu için de gerekir.
2. Git'e kim olduğunu söyle. Gerçek e-postanı herkese açık commit'lerde göstermek istemezsen GitHub'ın verdiği `no-reply` adresini kullan (GitHub → Settings → Emails → "Keep my email addresses private"):
   ```powershell
   git config --global user.name "Adın"
   git config --global user.email "123456+kullanici@users.noreply.github.com"
   ```

## 1. Yer tutucuyu doldur

Projedeki bağlantılar `erva-nur03` yer tutucusunu kullanır. Kendi GitHub kullanıcı adınla değiştir:

```powershell
python tools/set_repo.py github-kullanici-adin
```

Repo adı `mahzen` varsayılır. Farklı bir ad kullanacaksan önce klasörde "erva-nur03/mahzen" geçen yerleri elle düzelt.

## 2. GitHub deposunu oluştur ve gönder

1. GitHub'da **New repository** → ad: `mahzen`, **Public**. "Add a README / .gitignore / license" kutularını **işaretleme** (hepsi projede var).
2. Proje klasöründe:
   ```powershell
   git init -b main
   git add .
   git status
   ```
   **`git status` çıktısını oku.** Kasa klasörü (`mahzen_kasa/`, `MahzenKasa`), `.venv/` ve `dist/` listede **olmamalı** (`.gitignore` bunları dışarıda tutar). Gerçek bir kasa dosyasını asla depoya koyma.
   ```powershell
   git commit -m "Mahzen v0.5.0"
   git remote add origin https://github.com/github-kullanici-adin/mahzen.git
   git push -u origin main
   ```
3. Depoda **Actions** sekmesini aç: "Testler" iş akışı Windows ve Linux üzerinde, Python 3.12 ve 3.13 ile çalışır. **Yerelde gördüğün hatalı testin Windows'ta nedenini bu sekme gösterir.** Kırmızı bir iş varsa üzerine tıklayıp hata metnini kopyala.
4. **Settings → Code security** altında **Private vulnerability reporting**'i aç (`SECURITY.md` bu bağlantıya yönlendirir).

## 3. İlk sürümü yayınla

```powershell
git tag v0.5.0
git push origin v0.5.0
```

"Sürüm" iş akışı Windows üzerinde şunları üretip **Releases** sayfasına koyar:

- `Mahzen-v0.5.0-windows-x64-imzasiz.zip` (PyInstaller çıktısı, **imzasız**)
- `mahzen-v0.5.0-kaynak.zip`
- `SHA256SUMS.txt`

İş akışı ilk çalıştırmada hata verirse (PyInstaller seçenekleri, yol vb.) **Actions** sekmesindeki günlüğe bak ve hata metnini paylaş. İş akışlarını gerçek bir GitHub ortamında çalıştıramadan yazdım; ilk denemede küçük bir ayar gerekebilir.

İsteğe bağlı: sürüm sayfasındaki otomatik notlara ek olarak `CHANGELOG.md`'deki ilgili bölümü açıklamaya yapıştır.

## 4. Tanıtım sayfasını Cloudflare Pages'e koy

`site/` klasörü hazır, yalnızca statik dosyalardan oluşur (derleme gerekmez).

**Git bağlantısıyla (önerilen):**
1. Cloudflare panosu → **Workers & Pages** → **Create** → **Pages** → **Connect to Git** → `mahzen` deposunu seç.
2. **Build command:** boş bırak. **Build output directory:** `site`
3. Kaydet. Site `https://<proje-adi>.pages.dev` adresinde yayınlanır. Her `git push` siteyi günceller.

**Ya da elle yükleyerek:** **Create** → **Pages** → **Upload assets** → `site` klasörünü yükle.

(Cloudflare arayüzü zamanla değişebilir; menü adları farklıysa "Pages" ve "output directory" kavramlarını ara.)

Özel alan adı istersen Pages projesinde **Custom domains** bölümünden eklenir. `_headers` dosyası güvenlik başlıklarını (CSP vb.) otomatik uygular.

## 5. Yayından sonra

- Sürüm sayfasının ve tanıtım sayfasının indirme bağlantılarını bir kez elle dene.
- `SHA256SUMS.txt` ile indirdiğin zip'in özetini karşılaştır (`Get-FileHash ... -Algorithm SHA256`).
- İmzalı sürüm için [IMZALAMA.md](IMZALAMA.md).
