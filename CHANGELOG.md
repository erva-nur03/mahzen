# Sürüm notları

## 0.5.1
- Düzeltme: Windows'ta `a:b.txt` gibi adlarda "a:" kısmı sürücü harfi sanılıp siliniyordu (dosya adı temizleme).

## 0.5.0
- Uygulama simgesi (pencere, görev çubuğu, `.exe`).
- `pip install` desteği (`pyproject.toml`); `mahzen` komutu argümansız çalışınca arayüzü açar.
- GitHub hazırlığı: LICENSE (MIT), SECURITY.md, CI (Windows + Linux testleri), sürüm paketi ve SHA-256 özetleri için iş akışı.
- Tanıtım sayfası (`site/`, Cloudflare Pages) ve yayınlama / kod imzalama rehberleri (`docs/`).

## 0.4.0
- Parola öner (rastgele, panoya kopyala + 30 sn sonra temizle), parola güç göstergesi, asgari parola uzunluğu 12.
- Yanlış parolada kademeli bekleme (sayaç kalıcı).
- scrypt maliyeti N=2^18 (eski kasalar kendi parametreleriyle açılır).
- Çift tıkla aç (geçici kopya, kilitlenince silinir), arama, yeniden adlandır, kasayı doğrula, şifreli yedek.
- Pencere küçültülünce kilitle seçeneği.

## 0.3.0
- Ekran görüntüsü / ekran kaydı koruması (Windows).
- `Mahzen.exe` paketleme betiği (`build_exe.bat`) ve yedek başlatıcı (`Mahzen.bat`).

## 0.2.0
- CustomTkinter masaüstü arayüzü, otomatik kilit, parola değiştirme.

## 0.1.0
- Şifreleme çekirdeği (scrypt + AES-256-GCM, parçalı dosya şifreleme), SQLite kasa, komut satırı.
