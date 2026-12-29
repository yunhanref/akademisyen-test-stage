# Akademik Denetim Platformu

Tez, makale ve ödevleri teslim etmeden önce denetleyen web uygulaması. Word veya PDF belgesini okur; kaynakça, atıf, kurum kuralları ve iddialarla ilgili sorunları metindeki yeriyle ve dayanağıyla gösterir. Türkçe çalışmalara odaklanır.

SSD 3264 dersinin final projesidir. Alfa sürümü geliştiriliyor, ürün adı geçicidir.

## Neler yapıyor?

| Özellik | Açıklama |
|---|---|
| Belge paneli | Bütün denetimlerin sonucunu önem derecesine göre tek listede toplar, süzer ve metinde renkle işaretler |
| Kaynakça ve atıf | Kaynakçada olmayan atıfları, atıf yapılmayan kaynakları ve eksik künyeleri bulur |
| Künye doğrulama | Kaynakları Crossref, OpenAlex ve doi.org kayıtlarıyla karşılaştırır, geri çekilmiş yayınları gösterir |
| Atıf stili | Atıfları ve kaynakçayı APA veya IEEE biçiminde gösterir |
| Kurum kuralları | Belgeyi üniversitenin yazım kurallarına göre denetler. Kurallar arayüzden tanımlanır veya yazım kılavuzundan taslak olarak çıkarılır |
| Yapay zekâ incelemesi | Özeti, giriş ile sonucun uyumunu ve akademik dili inceler |
| İddialar | Atıflı cümleyi kaynağın özetiyle karşılaştırır, atıf gerektirebilecek cümleleri gösterir |
| Literatür tarama | Bir konuda Türkçe ve İngilizce yayın arar, seçilenleri karşılaştırma tablosuna koyar |
| YZ analizi | Bölümlerin yazımının yapay zekâ metnine benzerliğini tahmin eder. Deneyseldir, kanıt değildir |
| Rapor | Bulguları, dayanakları, yöntemi ve sınırlılıkları yazdırılabilir sayfada verir |

## Kurulum

Gerekenler: Python 3.13 ve Node.js 22 (22.22.2 veya üstü).

Komutları proje klasöründe, PowerShell'de çalıştırın:

```powershell
python -m venv backend/.venv
backend/.venv/Scripts/python -m pip install -r backend/requirements-dev.txt
npm ci --prefix frontend
Copy-Item .env.example .env
```

### API anahtarları

Anahtarlar isteğe bağlıdır ve `.env` dosyasına yazılır. Bu dosya depoya gönderilmez.

| Ayar | Ne için? |
|---|---|
| `GEMINI_API_KEY` | Yapay zekâ incelemesi, iddialar, karşılaştırma tablosu ve kılavuzdan kural çıkarma. [Ücretsiz alınır](https://aistudio.google.com/apikey) |
| `OPENALEX_API_KEY` | Literatür tarama ve yayın özetleri. [Ücretsiz alınır](https://openalex.org/settings/api) |
| `CROSSREF_MAILTO` | Crossref'e iletişim adresi bildirmek için, zorunlu değil |

Gemini anahtarı yoksa yapay zekâ dışındaki denetimler çalışır.

## Çalıştırma

```powershell
npm run dev
```

Ardından <http://localhost:5173> adresini açın. Durdurmak için `Ctrl+C` kullanın.

Denemek için [`samples/`](samples) klasöründeki belgeleri yükleyebilirsiniz.

## Gizlilik

- Belgeler ve sonuçlar bu bilgisayarda saklanır. Yükleme sırasında hiçbir yere gönderilmez.
- Belgenin metni yapay zekâya yalnızca siz onaylayınca gider. Onay penceresi gidecek metni gösterir.
- Ücretsiz Gemini'ye gönderilen metni Google, ürünlerini geliştirmek için kullanabilir. Yayımlanmamış veya gizli çalışmaları göndermeyin.
- Künye doğrulamada dışarıya yalnızca kaynakçadaki künye bilgileri gider.
- Uygulamada giriş sistemi yoktur. Yalnızca kendi bilgisayarınızda çalıştırın, internete açmayın.

## Sınırlar

- Yapay zekâ sonuçları yorumdur, yanlış olabilir. Ekranda "Yapay zekâ yorumu" diye belirtilir.
- Kaynağın bulunamaması sahte olduğunu göstermez. Türkçe yayınlar, kitaplar ve tezler bu veri kaynaklarında çoğu zaman yer almaz.
- İddialar kaynağın tam metniyle değil, özetiyle karşılaştırılır.
- Taranmış PDF'ler ve dipnotlar okunmaz.
- Uygulama toplam puan vermez, danışman veya jüri değerlendirmesinin yerine geçmez.

## Testler

```powershell
backend/.venv/Scripts/python -m pytest backend
npm test --prefix frontend
```

## Teknolojiler

- **Sunucu:** Python, FastAPI, SQLAlchemy, SQLite
- **Arayüz:** React, TypeScript, Vite
- **Belge okuma:** python-docx, pdfplumber
- **Dış hizmetler:** Google Gemini, OpenAlex, Crossref, doi.org

| Klasör | İçindekiler |
|---|---|
| `backend/` | Belge okuma, denetimler, API ve testleri |
| `frontend/` | Arayüz ve testleri |
| `samples/` | Örnek belgeler ve beklenen sonuçları |
| `docs/` | Proje belgeleri |

## Belgeler

- [İhtiyaç analizi](docs/01-ihtiyac-analizi.md) · [Rakip analizi](docs/02-rakip-analizi.md) · [Özellikler](docs/03-ozellikler.md)
- [Veri kaynakları ve yapay zekâ](docs/04-veri-ve-yz.md) · [Mimari](docs/05-mimari.md) · [Yol haritası](docs/06-yol-haritasi.md)
- [Hazır bileşenler](docs/07-hazir-bilesenler.md) · [Tasarım dili](docs/tasarim/tasarim-dili.md) · [Örnek belgeler ve beklenen sonuçlar](samples/beklenen-hatalar.md)
- [Geliştirme günlüğü](docs/gelistirme-gunlugu.md)
