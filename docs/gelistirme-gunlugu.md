# Geliştirme Günlüğü

## Aşama 0: Hazır kod araştırması ve iskelet (27 Aralık 2026)

### Ne yapıldı?

- Hazır bileşenler lisans, güncellik ve Windows uyumu açısından incelendi, dört tanesi Türkçe örneklerle denendi. Sonuçlar [07-hazir-bilesenler.md](07-hazir-bilesenler.md) dosyasında.
- Sunucu, arayüz, veri modeli ve testler kuruldu.

### Nasıl çalışıyor?

1. `npm run dev`, [scripts/dev.mjs](../scripts/dev.mjs) ile sunucuyu ve arayüzü birlikte açar.
2. Tarayıcı `/api/...` adresine istek gönderir. Vite bu isteği 8000 numaralı porttaki FastAPI sunucusuna iletir.
3. Sunucu, SQLite veritabanından okuyup JSON döndürür.

Veri modelinin merkezinde `Document` var. Bölümler, atıflar ve bulgular metindeki yerlerini `start` ve `end` karakter konumlarıyla tutar; `text[start:end]` ilgili parçayı verir. Bir bulguya tıklayınca metindeki yere gitmek bu sayede mümkün olacak.

### Bilinçli kararlar

- **Kurallar varsayılan olarak kapalı.** Kılavuzdan üretilen kural onaylanmadan çalışmaz.
- **Künye durumu varsayılan olarak `unchecked`.** Kontrol edilmemiş kaynak doğrulanmış görünmez.
- **Belge silinince bağlı her şey silinir.** SQLite bunu varsayılan olarak denetlemediği için `PRAGMA foreign_keys=ON` ayarı açıldı ve testle doğrulandı.
- **Sunucu yalnızca `127.0.0.1` adresini dinler.** Giriş sistemi olmadığı için ağdaki başka cihazlar erişemez.

### Karşılaşılan sorunlar

| Sorun | Çözüm |
|---|---|
| Türkçe karakterler konsolda bozuk göründü | Kütüphane doğru okuyordu, sorun konsol kodlamasındaydı; metin karşılaştırmasıyla doğrulandı |
| Python'un standart kütüphanesi GitHub'a bağlanırken sertifika hatası verdi | Doğrulama kapatılmadı; `httpx` ile bağlantı sorunsuz çalışıyor |
| OpenAlex iki istekte 429 döndürdü | Sonraki istekler başarılı; istemciye yeniden deneme eklenecek |
| Uygulama açıkken `npm run dev` yeniden çalıştırılınca Vite uzun bir hata verdi | Başlatma betiği önce portları kontrol ediyor; uygulama açıksa adresini yazıyor, portu başka program kullanıyorsa bunu söylüyor |

## Aşama 1: Araştırma, mimari ve tasarım (27 Aralık 2026)

- İhtiyaçlar yayımlanmış çalışmalara, rakip bilgileri ürünlerin kendi sayfalarına dayandırıldı. Okunamayan sayfalar belgede açıkça yazıldı.
- **Yön değiştiren bulgu:** Penelope.ai ve Paperpal kurum kuralı denetimi yapıyor. Özgünlük iddiası bu yüzden kılavuzdan kural üretme ve Türkçe odağa daraltıldı.
- **Kullanılacak örnek:** Başkent FBE özeti en fazla 400, İstanbul Topkapı Ü. en az 200 kelime istiyor. Aynı belge iki kurumda farklı sonuç verir.
- İki tasarım yönü aynı örnek belgeyle hazırlandı (`docs/tasarim/`). Metin kurgu, kaynaklar gerçektir; bu sayfalarda analiz çalışmaz.

## Aşama 2: Belge işleme ve inceleme ekranı (27 Aralık 2026)

- Tasarım yönü B seçildi (`docs/tasarim/tasarim-dili.md`).
- **Word:** python-docx, kaynak yöneticilerinin eklediği atıf metinlerini atlıyor. Bu yüzden belgenin XML'i doğrudan geziliyor.
- **PDF:** Paragraf ve başlık bilgisi olmadığı için sonuç tahmindir; kullanıcı bölümleri düzeltebilir. İki sütun, satır boşluğu ve ortak hizadan bulunur.
- **Gerçek belge denemesi:** İki üniversitenin kılavuzu (53 ve 45 sayfa) yaklaşık 5'er saniyede okundu. "12 punto boyutunda…" gibi satırların başlık sayıldığı görüldü ve düzeltildi. Kapak sayfalarındaki büyük yazılar hâlâ başlık sanılabiliyor.
- **Gizlilik:** Belge silinince metni veritabanı dosyasından da siliniyor; testle doğrulandı. Özgün dosya, biçim kuralları için yerel veritabanında tutuluyor.
- **Bilinen sınırlar:** Dipnotlar ve metin kutuları alınmıyor, kullanıcıya bildiriliyor. Taranmış PDF desteklenmiyor. PDF'te satır sonunda bölünen "non-native" gibi kelimelerin tiresi kaybolabilir. Kapağında Word "Başlık" stili kullanılmayan belgede çalışma adı olarak dosya adı gösterilir.

### Kullanıcı denemesi ve arayüz düzeltmesi (27 Aralık 2026)

- **Geri bildirim:** Yükleme hızlı ve sorunsuz. Ancak "Eksik başlığı göster" sonrasında açılan panel görevini ve yapılması gerekeni açıklamıyordu.
- **Nedenler:** Satıra tıklamak değişikliği sormadan uyguluyordu. Seçilebilir satırlar sarı olduğu için hata gibi görünüyordu.
- **Yapılan:** İki adımlı ekleme (satırı seç, onayla), soru biçiminde bölüm paneli, her düğmenin sonucunu anlatan metin, kayıt bildirimi ve "Geri al". Cümle ve kaynakça kayıtları artık başlık adayı değil.

### Bölüm düzenleme ekranı (27 Aralık 2026)

Önce tıklanabilir taslak gösterildi, kullanıcı onayladıktan sonra uygulandı.

- **Geri bildirim:** "Eksik başlık ekle" düğmesi belgenin adını da aday gösteriyordu, ne işe yaradığı anlaşılmıyordu.
- **Tek düğme:** "Bölümleri düzenle". Ekleme, tür değiştirme ve normal metne çevirme aynı yerde. Bulunamayan bölümün yanında "Metinde göster" var.
- **Belgenin adı ayrı bilgi:** Metnin üstünde durur, bölüm sayılmaz. Bulunamazsa uygulama bunu söyler; ad metinden seçilir veya yazılır.
- **Yok sayılan satır:** Dergi adı gibi satırlar metinde üstü çizili kalır, kelime sayısına girmez ve geri getirilebilir.
- **Özgün belgeyle karşılaştırma:** Kullanıcı, dergi adıyla belge adının yer değiştirdiğini ve "Anahtar Kelimeler" satırının bölündüğünü fark etti. İkisi de özgün sıraya ve satıra uyduruldu, özgün dosyayı açma düğmesi eklendi.

## Aşama 3: Kaynakça ve atıf analizi (28 Aralık 2026)

### Karşılaşılan sorunlar ve çözümleri

| Sorun | Neden | Çözüm |
|---|---|---|
| DOI'si olmayan kaynak şüpheli görünebilirdi | Türkçe yayınların çoğunda DOI yok (bir aramadaki 25 sonuçtan 10'unda vardı) | DOI'nin olmaması hata sayılmıyor, kaynak başlığıyla da aranıyor |
| Düzeltme yayımlanan makale "geri çekilmiş" sanılabilirdi | Crossref ikisini aynı listede veriyor | Yalnızca `retraction` türündeki kayıt geri çekilme sayılıyor |
| İnternet kesilince kaynak "yok" gibi görünebilirdi | Ulaşılamayan sorgu ile sonuçsuz sorgu birbirine benziyor | İki durum ayrıldı; ulaşılamayan kaynak "kontrol edilemedi" oluyor |
| Word'deki gizli Zotero, Mendeley ve EndNote künyeleri okunmuyor | Her programdan örnek dosya gerekiyor | Ertelendi (kullanıcı kararı) |

## Aşama 4: Kural motoru ve yapay zekâ (28 Aralık 2026)

### Karşılaşılan sorunlar ve çözümleri

| Sorun | Neden | Çözüm |
|---|---|---|
| Gemini sık sık "yoğun" (503) hatası verdi, özellikle kılavuzdan kural çıkarırken | Google'ın ücretsiz modelindeki trafik. İstek boyutundan şüphelenildi ve ölçüldü: aynı iki dakikada 15 isteğin 6'sı geçti. Uzun kılavuz 3 denemede 2, kısa ve basit soru 3 denemede 1 kez geçti; yani boyut belirleyici görünmüyor. Örnek küçüktür | Ücretsiz Gemini'de kalındı (kullanıcı kararı). Hata iletisi nedeni söylüyor, istek sürerken ilerleme çubuğu ve geçen süre görünüyor, yarıda kalan Genel denetim kaldığı yerden sürüyor |
| Yapay zekânın çıkardığı kural kılavuzda yazmayabilir | Dil modeli değer veya cümle uydurabilir | Dayanak cümle kılavuzda, sayılar dayanak cümlede aranıyor. Bulunamayan işaretleniyor; kullanıcı eklemeden hiçbir taslak kural olmuyor |
| Doğru taslaklar "kılavuzda bulunamadı" diye işaretlendi | Model iki ayrı yerdeki cümleyi tek alıntıda birleştiriyordu | Alıntının iki parçası ayrı ayrı aranıyor, ikisi de bulunursa kabul ediliyor |
| "Dış kapak" ve "Diğer bölümler" zorunlu bölüm olarak çıktı | Kılavuzdaki sıralama listesi olduğu gibi alınıyordu; bu adlar her belgede eksik görünürdü | Bilinen bölümler ortak türlere çevriliyor, belgede aranamayacak olanlar çıkarılıyor |
| Aynı soruda modelin kararı değişebildi | Tartışmalı durumlarda dil modeli kararlı değil | Kısmen karşılanan kuralda "karar verilemedi" isteniyor, sonuç "Yapay zekâ yorumu" diye gösteriliyor |
| Kullanıcı uyarıyı okumadan gönderebilirdi | Onay tek düğmeydi | Her seferinde boş gelen zorunlu onay kutusu eklendi |
| Onay penceresi ekranın altında açıldı | Kartların son öğesinin alt boşluğunu sıfırlayan stil, pencereye de uygulanıyordu | Açık pencereye kendi boşluğu verildi |

## Aşama 5: Literatür tarama (28 Aralık 2026)

### Nasıl çalışıyor?

1. Kullanıcı konusunu yazar. İsterse Gemini, onay penceresinden sonra Türkçe ve İngilizce arama sözcükleri önerir; sözcükler düzenlenebilir.
2. OpenAlex'te üç arama aynı anda yapılır: Türkçe sözcükler, İngilizce sözcükler ve konu cümlesi.
3. Tekrarlar birleştirilir. Sıralama yapay zekâ kullanmaz: yayının aramalardaki sırasına ve başlığında geçen arama sözcüklerine bakar. Gerekçesi her yayının altında yazar.
4. Seçilen 2-6 yayının özetleri onaydan sonra Gemini'ye gider. Her hücrenin dayanağı ve sayıları o yayının özetinde aranır.

### Karşılaşılan sorunlar ve çözümleri

| Sorun | Neden | Çözüm |
|---|---|---|
| Türkçe konu cümlesiyle sözcük araması ilgisiz yayınlar getirdi | OpenAlex bütün sözcükleri birlikte arıyor; uyku konusunda 10 sonuçtan yalnızca 1'inin başlığında uyku geçti | Arama 3-6 kısa sözcükle yapılıyor |
| Türkçe arama İngilizce yayınları getirmedi | Kayıtlar kendi dillerinde aranıyor | Her dil için ayrı arama yapılıp sonuçlar birleştiriliyor |
| Cümleyle (anlam) arama ilk denemede 10 isteğin 5'inde reddedildi | OpenAlex yoğun saatte ücretsiz kullanımı kısıtlıyor | Yalnızca ek sonuç sayılıyor: bir kez deneniyor, ağırlığı yarım, yanıt gelmezse öteki aramalar gösteriliyor |
| Aynı yayın iki kez listelendi | Ön baskı ve dergi sürümü ayrı kayıt | DOI veya başlık, yazar ve yıl aynıysa birleştiriliyor. Yalnızca başlık yetmiyor, çünkü "Editörden" gibi başlıklar ortak |
| Bazı yayınların özeti yok | Yayıncı özeti paylaşmıyor | Yayın listeleniyor ama karşılaştırmaya seçilemiyor |
| Yapay zekâ tabloya özette olmayan bilgi yazabilir | Dil modeli uydurabilir | Olmayan bilgi "özette belirtilmemiş" yazılıyor; özette bulunmayan dayanak ve sayı işaretleniyor |

### Deneme ve sınırlar

- Beş konuyla gerçek OpenAlex'te denendi: aramalar 3-6 saniye sürdü, konu başına 137-148 yayın geldi.
- İstemler gerçek Gemini'de yalnızca bu deneme için yazılmış metinlerle denendi (4 istek, 4 yanıt). Özete gizlenen talimata uymadı. Örnek küçüktür.
- Her aramadan en çok 50 sonuç alınır; liste sistematik tarama yerine geçmez. Tarama kaydedilmez, sayfadan çıkınca silinir.

## Aşama 5: Bilgi doğrulama (28 Aralık 2026)

### Nasıl çalışıyor?

1. Atıflı cümleler kaynakçadaki kayıtlarla eşleştirilir. Yapay zekâ kullanılmaz. Bir cümlede birkaç kaynak varsa her biri ayrı değerlendirilir.
2. Kaynakların özetleri OpenAlex'ten alınır ve saklanır. Oraya yalnızca DOI veya başlık gider.
3. Onaydan sonra cümle ve özet çiftleri, en çok beşerli gruplarla Gemini'ye gider. Atıfsız iddialar için ana metin ayrı isteklerle gönderilir.
4. Sonuç dört durumdan biridir: destekleniyor, kısmen destekleniyor, çelişiyor olabilir, eldeki veriyle değerlendirilemiyor. Özetteki dayanak yanında gösterilir.
5. Atıfsız iddia, "Literatürde ara" düğmesiyle Literatür sayfasına taşınır. Arama kendiliğinden başlamaz.

### Karşılaşılan sorunlar ve çözümleri

| Sorun | Neden | Çözüm |
|---|---|---|
| Atıf noktadan sonra yazılınca iddia boş kalıyordu | "… başlar. (Demir, 2015)." yazımında atıf ayrı cümle sayılıyor | Cümlede atıftan başka söz yoksa önceki cümle de alınıyor |
| Yanlış DOI, iddiayı başka bir yayının özetiyle karşılaştırabilirdi | DOI tek başına doğru yayını göstermiyor | Başlık ve yazar da eşleşmezse o özet kullanılmıyor, kaynak başlığıyla aranıyor |
| Yapay zekâ özette olmayan bir dayanak gösterebilir | Dil modeli uydurabilir | Dayanak özette aranıyor; bulunamazsa sonuç "değerlendirilemiyor" oluyor |
| Özeti olmayan kaynak iddiayı yanlış gösterebilirdi | OpenAlex'te her yayının özeti yok | "Değerlendirilemiyor" yazılıyor ve bunun yanlış anlamına gelmediği söyleniyor. Bağlantı kesilirse ayrı durum: "kontrol edilemedi" |
| Atıf taşıyan cümle "atıfsız" diye işaretlenebilir | Model yakındaki atfı kaçırabilir | Atıf taşıyan ve belgede bulunmayan cümleler ayıklanıyor |
| Ücretsiz Gemini'de istek sayısı sınırlı | Her cümle için ayrı istek gerekirdi | Çiftler beşerli gönderiliyor, her çiftin yanıtı ayrı saklanıyor; yarıda kalırsa yalnızca kalanlar gidiyor |

### Deneme ve sınırlar

- Gerçek Gemini'de doğru yanıtı önceden belli 10 çift denendi, 10'u da doğru çıktı. Özete gizlenen talimata uymadı. İstekler 6-10 saniye sürdü. Örnekleri istemi yazan kişi hazırladı ve sayıları az; bu bir başarı oranı değildir.
- Atıfsız iddia denemesinde kaynak gerektiren üç cümleden ikisi bulundu, yanlış işaretlenen olmadı. Yani bazı cümleler gözden kaçabilir.
- Yalnızca özet okunur. Doğru bir atıf da "değerlendirilemiyor" çıkabilir.

## Aşama 5: YZ kullanım analizi (28 Aralık 2026)

### Nasıl çalışıyor?

"YZ analizi" sekmesi her ana bölümde üç göstergeyi ölçer: cümle uzunluğu değişkenliği, kelime çeşitliliği ve kalıp ifade sıklığı. Dikkat çeken gösterge sayısı düzeyi belirler. Kalıplar metinde işaretlenir. Yapay zekâ kullanılmaz, metin gönderilmez. Sınırlar ve yöntem: `04-veri-ve-yz.md`.

### Karşılaşılan sorunlar ve çözümleri

| Sorun | Neden | Çözüm |
|---|---|---|
| İki varsayım yanlış çıktı: kelime çeşitliliği az ve tekrarı çok olan metni yapay zekâya benzer sanıyorduk | Ölçümde tersi görüldü: insan yazısı daha çok yineliyor, yapay zekâ metni daha çeşitli | Çeşitliliğin yüksek olması dikkat çekiyor; tekrar göstergesi kaldırıldı |
| Türkçe ekler kelimeleri farklı gösteriyor | "okul", "okulun", "okuldan" ayrı sayılıyor | Kelimenin ilk 5 harfi karşılaştırılıyor |
| Uzun metinde çeşitlilik kendiliğinden düşüyor | Aynı kelimeler yeniden geçiyor | Ölçüm hep 100 kelimelik parçalarda yapılıyor |
| Makaleler PDF'ten çevrilirken bazı cümleler karışmış | İki sütunlu sayfa ve tablolar | Tablo, kaynakça ve İngilizce kısımlar ayıklandı. Kalan karışıklık insan metnindeki değişkenliği olduğundan yüksek gösterebilir |
| Sonuç suçlama için kullanılabilir | İnsan yazısı da sınırı aşabiliyor | Yüzde yok; "kanıt değildir" uyarısı sonuçla aynı ekranda, kapatılamıyor |

### Deneme ve sınırlar

- Tarayıcıda, bir bölümü Gemini'nin, bir bölümü insanın yazdığı deneme belgesi açıldı: ilki orta, ikincisi düşük çıktı. Kısa bölüme düzey verilmedi.
- Bu metinler sınırlar belirlenirken de kullanıldı; deneme ekranın çalıştığını gösterir, doğruluğu kanıtlamaz.
- Sınırların belirlendiği makaleler telifli olabileceği için depoya eklenmedi.

## Aşama 6: Belge paneli ve rapor (29 Aralık 2026)

### Nasıl çalışıyor?

1. "Bulgular" sekmesi altı denetimin sonucunu toplar: başlık düzeni, kaynakça ve atıf, künye doğrulama, kurum kuralları, yapay zekâ incelemesi, iddialar. Her denetimin durumu ve bulgu sayısı görünür.
2. Liste denetime ve önem derecesine göre süzülür. Süzgeç, metindeki işaretleri ve "Sonraki bulgu" sırasını da belirler.
3. "Eksik denetimleri çalıştır", yapılmamış denetimleri tek onayla başlatır. Paneli açmak dışarı hiçbir şey göndermez.
4. Rapor ayrı sayfadadır; tarayıcının yazdırma penceresinden kâğıda veya PDF'e aktarılır. Bulgular, dayanakları, öneriler, karar verilemeyenler, yöntem ve sınırlılıklar yazılır. Tamamlanmayan denetim varsa raporun eksik olduğu söylenir.

### Önem dereceleri

- Kurum kuralı, kullanıcının seçtiği dereceyle gösterilir.
- Kaynağıyla çelişiyor görünen iddia orta; kısmen desteklenen ve atıfsız iddia düşük sayılır.
- Akademik dil notları düşük, öteki yapay zekâ incelemeleri orta sayılır. Yapay zekâ yorumu hiçbir zaman "önemli" olmaz.
- Karar verilemeyen sonuç ve yazım biçimi tahmini bulgu sayılmaz, ayrı gösterilir. Toplam puan verilmez.

### Karşılaşılan sorunlar ve çözümleri

| Sorun | Neden | Çözüm |
|---|---|---|
| Aynı yerde birkaç bulgu olunca işaretler çakışıyor | Atıf, onu içeren cümle ve paragraf ayrı ayrı bulgu olabiliyor | Seçilen bulgu, seçilen yoksa daha önemli olan işaretleniyor |
| Bulgular yeterince dikkat çekmiyordu (kullanıcı geri bildirimi) | Bütün kutular ve işaretler aynı renkteydi | Kutu ve metindeki yeri önem derecesinin rengiyle boyanıyor: kırmızı, turuncu, sarı, mavi. Derece yazıyla da belirtiliyor |
| Paragraf biçimi kuralı bütün metni boyuyordu | Kural bütün paragrafı kapsıyor | Yalnızca o bulgu seçilince işaretleniyor |
| İddiaları tek onaya eklemek zordu | Gidecek metin, kaynakların özetleri alınmadan belli olmuyor | Pencerede ayrı "Özetleri al" düğmesi var; onay, gidecek metin görüldükten sonra veriliyor |
| Tablette panel metnin sağını örtüyordu | Kaynakçadaki uzun bağlantı metin sütununu genişletiyordu | Uzun bağlantılar artık satıra bölünüyor |
| Raporda açık modun kâğıt dokusu da basılıyordu ve dosyayı büyütüyordu | Tarayıcı arka plan resmini PDF'e ekliyor | Baskıda her zaman beyaz zemin ve siyah yazı kullanılıyor |

### Deneme ve sınırlar

- Akış, kendi yazdığımız kısa bir belgeyle denendi. Yapay zekâ yanıtları sahteydi; yayın özetleri ve künyeler gerçek kaynaklardan alındı. Gerçek Gemini ve gerçek bir çalışmayla baştan sona deneme henüz yapılmadı.
- Bir soru yanıtsız kalınca pencere bunu söyledi ve yalnızca kalan soruyu yeniden sordu.
- Rapor iki temada da PDF'e basıldı, aynı çıktı alındı.
- Rapor kaydedilmez, her açılışta o anki sonuçlardan hazırlanır.
