# Kod imzalama (imzalı Mahzen.exe)

**Amaç:** `Mahzen.exe`'nin yayımcısının doğrulanabilir olması. Bu, SmartScreen uyarılarını azaltır ve Windows'un imzasız uygulamalara karşı sert tutumunu yumuşatır.

> **Dürüst not:** İmza, Windows Uygulama Denetimi (Smart App Control) ya da SmartScreen'de "hemen sorunsuz açılır" garantisi vermez. SmartScreen itibarı zamanla oluşur. Microsoft'un kod imzalama seçenekleri sayfası Uygulama Denetimi'nin imzalı uygulamaları nasıl ele aldığını anlatmıyor; bu yüzden imzalı sürümün senin makinende açılıp açılmayacağını **denemeden bilemeyiz**.

## Seçenekler (Aralık 2026 itibarıyla derlenen bilgiler)

| Seçenek | Maliyet | Not |
|---|---|---|
| **SignPath Foundation** | Ücretsiz | Yalnızca koşulları karşılayan **açık kaynak** projeler için. Sertifika SignPath Foundation adınadır; yayımcı olarak o görünür. Aşağıya bak |
| **Azure Artifact Signing** (eski adı Trusted Signing) | ~10 $/ay | Microsoft'a göre bireysel geliştiriciler için yalnızca **ABD ve Kanada**; Türkiye'den bireysel başvuru uygun görünmüyor |
| **OV sertifikası** (DigiCert, Sectigo vb.) | ~150–300 $/yıl | Dünyanın her yerinde alınabilir; donanım anahtarı/HSM gerekir |
| **EV sertifikası** | 400 $+/yıl | Artık SmartScreen'i otomatik geçmiyor; itibar yine zamanla oluşur |
| **Microsoft Store (MSIX)** | Microsoft'a göre ücretsiz | Microsoft paketi kendisi imzalar; ama Store'a yayın süreci ayrı bir iştir |

Kaynak: [Microsoft — Code signing options for Windows app developers](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options). Fiyatlar ve koşullar değişebilir; başvurmadan önce güncel sayfaya bak.

## Önerilen yol: SignPath Foundation

Koşulların resmî ve güncel metni: <https://signpath.org/terms>. Başka projelerin yayımladığı başvuru rehberlerine göre genel olarak şunlar aranıyor (**başvurmadan önce resmî sayfadan doğrula**):

- **OSI onaylı açık kaynak lisansı** (Mahzen: MIT ✅)
- GitHub gibi herkese açık bir depo ve **otomatik derleme** (Mahzen: `.github/workflows/release.yml` ✅)
- **En az bir önceki sürüm** yayınlanmış olması (⬜ önce `v0.5.0`'ı yayınla)
- Uygulamanın ne yaptığının indirme sayfasında anlatılması (Mahzen: `site/` ✅)
- Tüm ekip üyelerinin hem SignPath'te hem depoda **çok adımlı doğrulama (MFA)** kullanması (⬜ GitHub 2FA aç)
- Yayımlanmış bir **kod imzalama politikası** sayfası (⬜ aşağıdaki şablon)
- Kendi bağımlılıklarının yayımcılarına karışmaması: yalnızca kendi kodun imzalanır

### Adımlar

1. Depoyu yayınla ve `v0.5.0`'ı çıkar ([YAYINLAMA.md](YAYINLAMA.md)).
2. GitHub'da 2FA'yı aç.
3. Aşağıdaki politika şablonunu `CODE_SIGNING_POLICY.md` olarak depoya ekle, README'den bağla.
4. <https://signpath.org> adresindeki başvuru formunu doldur.
5. Onaylanırsa SignPath'in GitHub entegrasyonunu `release.yml`'ye ekle: derleme çıktısı SignPath'e gönderilir, imzalı `.exe` geri alınır. (Kurulum ayrıntıları başvuru onayından sonra SignPath'in belgelerinde; bu adımı o zaman birlikte yaparız.)

### `CODE_SIGNING_POLICY.md` şablonu

```markdown
# Kod imzalama politikası

Mahzen'in Windows sürümleri, herkese açık bu depodan GitHub Actions ile otomatik
derlenir. Onaylanırsa imzalı sürümlerde şu ifade kullanılır:

Free code signing provided by [SignPath.io](https://signpath.io), certificate by
[SignPath Foundation](https://signpath.org).

## Roller
- Sahip ve onaylayıcı: <GitHub kullanıcı adın>

## Gizlilik
Mahzen hiçbir ağ bağlantısı kurmaz, kullanıcı verisi toplamaz ve dışarı göndermez.
Dosyalar ve parolalar yalnızca kullanıcının bilgisayarında kalır.
```

## Bu arada

İmzalı sürüm gelene kadar:

- Kaynaktan çalıştırma (`python -m mahzen` / `Mahzen.bat`) imzasız `.exe` sorununa takılmaz, çünkü imzalı Python kullanılır.
- Her sürümün `SHA256SUMS.txt` özetini yayınla; kullanıcılar indirdikleri dosyayı doğrulayabilsin.
