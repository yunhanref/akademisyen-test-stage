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
