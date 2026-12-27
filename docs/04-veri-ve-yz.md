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

**Seçim:** Claude API, `claude-opus-5-6`. Model adı tek bir ayarda tutulur, sağlayıcı katmanı değiştirilebilir.

| Model | Girdi / çıktı (milyon token) | Tam analiz için kaba tahmin |
|---|---|---|
| Claude Opus 5.6 | 4 $ / 20 $ | 0,80 $ |
| Claude Sonnet 5.6 | 2 $ / 10 $ | 0,40 $ |

Tahmin, belge başına 100.000 girdi ve 20.000 çıktı tokenı varsayar; Aşama 5'te gerçek kullanımla ölçülecek.

### Yapay zekânın kullanıldığı işler

| İş | Girdi | Güvence |
|---|---|---|
| Kılavuzdan kural çıkarma | Kılavuz metni | Dayanak madde metinde aranır, insan onaylar |
| İddia çıkarma | Belge | İddia cümlesi belgede aranır |
| İddia–kaynak karşılaştırma | İddia ve kaynağın özeti | Yalnızca verilen özete dayanır; özet yoksa model çağrılmaz |
| YZ kullanım açıklaması | Ölçümler ve metin | Kesin hüküm yok, yöntem belirtilir |
| Tarama sorgusu ve sıralama gerekçesi | Konu, bulunan yayınlar | Model yayın ekleyemez, yalnızca verilenleri sıralar |

### Teknik notlar

- Yanıtlar Pydantic şemasıyla alınır (`messages.parse`). Okumadan önce `stop_reason` kontrol edilir; ret, kesilme ve şema hatası ayrı ele alınır.
- Yapılandırılmış çıktı ile API'nin yerleşik atıf (`citations`) özelliği birlikte kullanılamıyor. Bu yüzden alıntıları kendimiz belgede arayarak doğrularız.

### Gizlilik

- Anthropic belgelerine göre saklanan veriler açık izin olmadan model eğitiminde kullanılmıyor.
- **Claude Opus 5.6, verilerin 30 gün saklanmasını gerektiriyor.** Onay ekranında kullanıcıya söylenecek. Daha kısa saklama isteyen kurum için başka model veya kurumsal anlaşma gerekir.
- KVKK açısından belge metninin yurt dışındaki bir servise gitmesi ayrıca değerlendirilmeli; bu belge hukuki görüş değildir.

## Kaynaklar

- [Crossref erişim koşulları](https://www.crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication/), [Retraction Watch verisi](https://www.crossref.org/documentation/retrieve-metadata/retraction-watch/)
- [OpenAlex sınırları](https://help.openalex.org/how-to-use-the-api/rate-limits-and-authentication)
- [Claude modelleri](https://platform.claude.com/docs/en/models/overview), [veri saklama](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention), [yapılandırılmış çıktı](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)
