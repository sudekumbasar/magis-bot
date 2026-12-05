# Magis Noord-Brabant ilan botu

https://magisrealestate.com/for-rent sayfasında **Noord-Brabant** (Eindhoven, Tilburg, 's-Hertogenbosch …) için yeni ilan çıkınca telefona bildirim gönderir.

## 1) Bildirim kanalı: ntfy (en kolayı, hesap gerekmez)

1. Telefona **ntfy** uygulamasını indir (App Store / Google Play).
2. Uygulamada **+** → "Subscribe to topic" → tahmin edilmesi zor bir isim yaz, ör. `sude-magis-brabant-8k2q`.
3. Bu ismi aşağıda `NTFY_TOPIC` olarak kullanacaksın.

> İstersen Telegram da kullanabilirsin: @BotFather ile bot aç → token'ı al; bota bir mesaj at, sonra `https://api.telegram.org/bot<TOKEN>/getUpdates` adresinden `chat.id`'yi al.

## 2) GitHub Actions ile 7/24 çalıştırma (bilgisayar kapalıyken de çalışır)

1. GitHub'da yeni bir **public** repo aç (public repolarda Actions dakikaları ücretsiz ve sınırsız; private'ta her 10 dakikalık kontrol aylık 2.000 dakikalık ücretsiz kotayı aşar).
2. Bu klasördeki dosyaları repoya yükle (`.github/workflows/check.yml` dahil).
3. Repo → **Settings → Secrets and variables → Actions → New repository secret**:
   - `NTFY_TOPIC` = ntfy konu adın
   - (opsiyonel) `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`
4. **Actions** sekmesi → "Magis ilan kontrolü" → **Run workflow** ile bir kez elle çalıştır, yeşil tik geldiğini kontrol et.

Bundan sonra her ~10 dakikada bir otomatik kontrol eder. Görülen ilanlar `state.json`'a yazılır, aynı ilan için iki kez bildirim gelmez.

## 3) Alternatif: kendi bilgisayarında çalıştırma

```bash
pip install -r requirements.txt
export NTFY_TOPIC=sude-magis-brabant-8k2q
python magis_bot.py --test        # telefona deneme bildirimi gelmeli
python magis_bot.py --loop 300    # 5 dakikada bir kontrol (terminal açık kaldığı sürece)
```

## Notlar

- Site ilanları iş günlerinde yayınlıyor; bot her yeni ilanı Brabant şehri içeriyorsa bildirir. Şehir listesi `magis_bot.py` içindeki `BRABANT_CITIES`.
- Bugün (5 Aralık 2026) sitede hiç ilan yoktu, bu yüzden ilan kartının HTML'i görülemedi. Bot bunun için iki yol kullanıyor: (a) ilan linklerini ve kartlarını genel olarak ayrıştırır, (b) ayrıştıramazsa "N available residences" sayısı arttığında yine bildirim gönderir. İlk ilanlar çıktığında bir bildirim gelip gelmediğine bak.
- Sayfa yapısı değişirse bot bir kez "sayfa okunamadı" uyarısı gönderir.
- Siteyi çok sık sorgulamamak için aralığı 5 dakikanın altına indirme.
