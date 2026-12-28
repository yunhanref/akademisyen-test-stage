# Veri Kaynakları ve Yapay Zekâ Teknolojileri

**Kontrol tarihi:** 27 Aralık 2026, resmî sayfalar ve deneme istekleri.

## Akademik veri kaynakları

| Kaynak | Kullanım | Erişim ve sınır | Denemede görülen |
|---|---|---|---|
| **Crossref** | Künye doğrulama, geri çekilme | Kayıtsız: DOI sorgusu saniyede 5, arama 1. İletişim adresiyle: 10 ve 3 | Olmayan DOI için 404; geri çekilen makalede `updated-by` içinde `retraction` |
| **OpenAlex** | Tarama, özet, atıf ilişkisi | Anahtarsız günlük 0,10 $, ücretsiz anahtarla 1 $ değerinde istek; veri CC0 | Türkçe arama çalışıyor; geri çekilen makalede `is_retracted: true` |
| Semantic Scholar | – | Anahtar başvurusu gerekiyor | Anahtarsız istek 429; alfada yok |
| arXiv, DergiPark, TR Dizin | – | İncelenmedi | Alfadan sonra |

**Lisans:** Crossref künye verileri [serbestçe kullanılabiliyor](https://www.crossref.org/documentation/retrieve-metadata/), **özetler hariç**: özetlerin hakkı yayıncıda veya yazarda. Bu yüzden özetin tamamını yayımlamayız; yalnızca karşılaştırmada kullanır, ilgili kısa bölümü kaynağına bağlantıyla gösteririz.

### Tasarımı etkileyen bulgular

- **DOI'siz Türkçe yayın çok.** Bir OpenAlex aramasının ilk 25 Türkçe sonucunda 10 DOI, 15 özet vardı. Örnek küçük, ama DOI'nin olmaması şüphe sebebi sayılamaz. Özeti olmayan kaynakta iddia sonucu "eldeki veriyle değerlendirilemiyor" olur.
- **Düzeltme, geri çekme değildir.** Crossref'te yalnızca `type: retraction` kaydı geri çekilme sayılır.
- **Geçici hatalar var.** OpenAlex iki kez 429 döndü, sonra düzeldi. İstemci bekleyip yeniden dener, olmazsa `kontrol edilemedi` der.

## Yapay zekâ

**Seçim (28 Aralık 2026):** Alfada Google Gemini API'nin ücretsiz katmanı, `gemini-3.5-flash-lite`. Model adı `.env` içinde `GEMINI_MODEL` ile değişir. İstemci `backend/app/ai/gemini.py` dosyasındadır; başka sağlayıcıya geçmek için bu dosya değişir.

Ücretsiz katmanın dakikalık ve günlük istek sınırı vardır; güncel değer Google AI Studio'da projeye göre görünür. Aynı metin ve kural için alınan yanıt saklanır, yeniden istek gönderilmez.

**Model denemesi (28 Aralık 2026, ücretsiz anahtar, tek oturum, model başına 4 soru):** `gemini-3.5-flash-lite` 3–5 saniyede yanıt verdi. `gemini-helium`, `gemini-3.6-flash` ve `gemini-4-hydrogen` 8–25 saniye sürdü veya zaman aşımına uğradı; `gemini-3.8-flash` yoğunluk hatası (503) verdi. Örnek küçüktür, yoğunluk saate göre değişebilir.

Tartışmalı sorularda modelin kararı denemeden denemeye değişebildi. Bu yüzden istem, kısmen karşılanan kuralda kesin karar yerine "karar verilemedi" ister ve sonuç "Yapay zekâ yorumu" diye gösterilir.

### Yapay zekânın kullanıldığı işler

| İş | Girdi | Güvence |
|---|---|---|
| Hazır sorular: özet, giriş ile sonuç, akademik dil | Yalnızca ilgili bölümler | Alıntı metinde aranır; emin olunmayan "belirsiz" sayılır |
| Serbest metinli kurum kuralı | Kural ve bölümü | Alıntı metinde aranır |
| Kılavuzdan kural çıkarma | Kılavuz metni | Dayanak cümle kılavuzda, kuraldaki sayılar dayanak cümlede aranır; bulunamayan işaretlenir, insan onaylar |
| İddia çıkarma | Belge | İddia cümlesi belgede aranır |
| İddia–kaynak karşılaştırma | İddia ve kaynağın özeti | Yalnızca verilen özete dayanır; özet yoksa model çağrılmaz |
| YZ kullanım açıklaması | Ölçümler ve metin | Kesin hüküm yok, yöntem belirtilir |
| Tarama sorgusu ve sıralama gerekçesi | Konu, bulunan yayınlar | Model yayın ekleyemez, yalnızca verilenleri sıralar |

"Genel denetim" ayrı bir istem değildir. Henüz yanıtı olmayan hazır soruları ve kurum kurallarını tek onayla sırayla gönderir, künye doğrulamayı başlatır. Pencere gidecek metinlerin hepsini gösterir; yarıda kalırsa yalnızca kalanlar yeniden gönderilir.

### Teknik notlar

- Yanıt JSON şemasıyla istenir ve Pydantic ile doğrulanır. Tamamlanmayan veya şemaya uymayan yanıt kaydedilmez.
- Modelin verdiği alıntılar belgede aranır; metinde bulunmayan alıntı gösterilmez.
- Belge metni istemde veri olarak ayrılır; içindeki talimatlara uyulmaması istenir.

### Gizlilik

- **Ücretsiz katmanda Google, gönderilen metni ve yanıtı ürünlerini geliştirmek için kullanıyor; insanlar da okuyabiliyor.** Google bu katmana gizli veya kişisel bilgi gönderilmemesini istiyor. Ücretli katmanda metin bu amaçla kullanılmıyor.
- Bu yüzden her gönderimden önce pencere açılır; gidecek metin ve bu uyarı gösterilir. Kullanıcı onay kutusunu işaretlemeden "Gönder" düğmesi çalışmaz; kutu her seferinde boş gelir. Yalnızca sorulan bölüm gider; dosya, belgenin adı ve kapak gönderilmez.
- İsteklerde `store: false` kullanılır: Google yanıtı konuşma kaydı olarak tutmaz. Bu ayar yukarıdaki kullanım koşulunu kaldırmaz.
- API koşulları kullanıcının en az 18 yaşında olmasını istiyor. AB, İsviçre ve Birleşik Krallık'taki kullanıcılara açılan uygulamada ücretli katman zorunlu.
- KVKK açısından belge metninin yurt dışındaki bir servise gitmesi ayrıca değerlendirilmeli; bu belge hukuki görüş değildir.

## Kaynaklar

- [Crossref erişim koşulları](https://www.crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication/), [Retraction Watch verisi](https://www.crossref.org/documentation/retrieve-metadata/retraction-watch/)
- [OpenAlex sınırları](https://help.openalex.org/how-to-use-the-api/rate-limits-and-authentication)
- Gemini: [koşullar](https://ai.google.dev/gemini-api/terms), [fiyatlar ve ücretsiz katman](https://ai.google.dev/gemini-api/docs/pricing), [yapılandırılmış çıktı](https://ai.google.dev/gemini-api/docs/structured-output)
