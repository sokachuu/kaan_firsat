# Fırsat Botu

Akakçe, Trendyol ve Hepsiburada'yı yaklaşık yarım saatte bir tarar. Yalnızca kurallarına uyan,
gerçekten alınmaya değer fırsatları Telegram'dan gönderir. GitHub Actions'ta ücretsiz çalışır,
bilgisayarının ya da telefonunun açık olması gerekmez.

## Bir ürün hangi kurallarla fırsat sayılır?

- **Fiyat sınırı:** Kargo dahil fiyat `en_yuksek_fiyat`ı geçmez. Kargo bedava değilse tahmini kargo ücreti eklenir.
- **Son 6 ayın en düşük fiyatı:** Fiyat, son `gecmis_ay` ayın en düşüğü olmalı (en fazla `tolerans` yüzde üstü).
  Kanıt şu kaynaklardan gelir:
  - Akakçe'nin "Son 6 Ayın En Ucuz Fiyatlı Ürünleri" listesi ve ürün fiyat geçmişi (piyasa geneli)
  - Botun kendi tuttuğu fiyat kaydı (zamanla 6 aya ulaşır)
  - Trendyol'un "son 30 günün en düşük fiyatı" bilgisi
  6 aylık kanıt bulunamazsa ve `erken_donem: true` ise, en az 30 günlük kanıta göre karar verilir; mesajda bu yazar.
- **Gerçek indirim:** Fiyat, ürünün normal fiyatından (geçmişteki fiyatların ortancası) en az `en_az_indirim` yüzde ucuz olmalı.
  Sitelerin üstü çizili fiyatları tek başına kanıt sayılmaz.
- **Puan ve yorum:** En az `en_az_puan` puan ve `en_az_yorum` değerlendirme.
- **Satıcı:** Satıcı puanı en az `en_az_satici_puani`.
- **Beden:** Giyim ve ayakkabıda senin bedenin stokta olmalı ("oversize" ve "slim fit" kalıplar ayrıca hesaplanır).
- **Piyasa kontrolü:** Aynı ürün diğer tercih ettiğin mağazada daha ucuzsa gönderilmez.
- **Süzgeç:** Kadın, kız ve çocuk ürünleri ile `yasakli_kelimeler` gönderilmez.
- Aynı ürün 7 gün içinde, fiyatı en az %5 daha düşmedikçe tekrar gönderilmez. Günde en fazla `gunluk_limit` fırsat gelir.

## Ayarları değiştirmek

**Telegram'dan:** Bota `/yardim` yaz. Örnekler: `/fiyat 1500`, `/indirim 40`, `/beden ust XL`,
`/ara ekle kamp sandalyesi`, `/yasakla kılıf`, `/duraklat`, `/devam`, `/durum`.
Bot komutlara bir sonraki taramada (genelde yarım saat içinde) cevap verir.

**GitHub'dan:** `ayarlar.yml` dosyasını aç, kalem simgesine bas, değiştir, **Commit changes**'e bas.
Bot hemen çalışır ve değişikliği Telegram'dan haber verir. Dosyada yazım hatası olursa bot uyarır ve
son çalışan ayarlarla devam eder.

## Dosyalar

| Dosya | Ne işe yarar |
|---|---|
| `ayarlar.yml` | Bütün kurallar ve arama kelimeleri |
| `durum.md` | Botun günlük özeti |
| `bot/` | Botun kodu |
| `.github/workflows/bot.yml` | Botu yarım saatte bir çalıştıran zamanlayıcı |
| `veri` dalı | Botun hafızasının (fiyat geçmişi) günlük yedeği |

## Sorun olursa

- **Mesaj gelmiyor:** Telegram'da kendi botunu açıp **Başlat**'a (`/start`) bastığından emin ol.
  `TELEGRAM_TOKEN` secret'ının doğru girildiğini kontrol et.
- **Elle çalıştırma:** **Actions** → **Fırsat Botu** → **Run workflow**. "Teşhis modu"nu seçersen
  bot sitelere erişimi test eder; sonuçlar `veri` dalındaki `teshis.json` dosyasına yazılır.
- **Bir site engellerse:** Bot o siteyi atlayıp diğerleriyle devam eder, birkaç saat sürerse Telegram'dan haber verir.
- Bot sitelerin koruma sistemlerini aşmaya çalışmaz ve siteleri yormamak için istekler arasında bekler.

# Kamu İlan Botu

Resmî sitelerdeki kamu personel ve işçi alımlarını yaklaşık saatte bir tarar, yalnızca başvurabileceğin
lise düzeyi ilanları ayrı bir Telegram botundan gönderir. Kodu `ilan/` klasöründedir.

- **Baktığı siteler:** ilan.gov.tr, İŞKUR e-Şube, Ceza ve Tevkifevleri, Adalet Bakanlığı Personel ve İcra İşleri,
  Orman Genel Müdürlüğü, MSB Personel Temin, Emniyet, Jandarma ve Sahil Güvenlik Akademisi, Sahil Güvenlik.
- **Kurulum:** BotFather'dan ayrı bir bot aç, anahtarını `ILAN_TELEGRAM_TOKEN` adıyla secret olarak ekle, bota
  **Başlat** de ve istediği bilgileri tek mesajda yaz. Bilgiler kodda ya da kayıtlarda değil, bot anahtarıyla
  şifrelenmiş hafızada durur.
- **KPSS merkezi atama (ÖSYM):** Yeni bir KPSS tercih kılavuzu çıkınca lise kadro tablosunu okur, sana uyan
  kadroları ÖSYM kodlarıyla (önce yakın iller) ve tercih son günüyle gönderir. Mesajda geçmiş dönemlerde sana uyan
  türden kadroların tabanı da yazar. Yerleştirme sonuçları çıkınca aynı kadroların taban puanlarını gönderir.
  ÖSYM'ye en sık üç saatte bir bakılır.
- **Komutlar:** `/ilanlar`, `/kpss`, `/bilgi`, `/durum`, `/duraklat`, `/devam`, `/yardim`. Bot yarım saatte bir
  uyandığı için cevap hemen gelmez.
- **İşaretler:** 🟢 bütün şartlar tutuyor, 🟡 bir engel ya da kontrol edilecek şart var, 🔎 şartlar okunamadı.
  Cezaevi, kâtiplik ve orman işçiliği alımları ayrı başlıkla gelir.
- Bot ilanı yanlış okuyabilir; başvurmadan önce mesajdaki resmî ilana bak.
