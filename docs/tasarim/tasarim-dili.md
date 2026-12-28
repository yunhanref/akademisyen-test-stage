# Tasarım dili

**Seçilen yön:** B, "Kanıt masası" (kullanıcı kararı, 27 Aralık 2026). Yön A karşılaştırma için saklanıyor.

**Fikir:** Belge ortada durur. Solda haritası, sağda seçilen yerin dayanağı vardır. Ürün puan değil dayanak gösterir.

| Karar | Gerekçe |
|---|---|
| Açık temada kâğıt ve mürekkep, karanlık temada kömür ve sarı | Kullanıcının verdiği örnek site (avenoxai.github.io/sifirdan) baz alındı; iki temanın paleti ayrı |
| Site ana menüyle açılır | Uygulamanın ne yaptığını ve ilk adımı gösterir; soldaki uygulama adı buraya döner |
| Fosforlu sarı yalnızca seçim ve bulguda | Akademik okumada işaretleme alışkanlığı; dikkat tek yere çekilir |
| Başlıklarda Fraunces, metinde Schibsted Grotesk | Örnek sitenin yazı tipleri; Türkçe karakterleri var, uygulamayla birlikte gelir |
| "Metinde" ve "Dayanak" yan yana | Kullanıcı bulguya inanmak zorunda kalmaz, karşılaştırır |
| Önem ve durum yazıyla da verilir | Renk tek başına anlam taşımaz |
| Sağ panel sekmeli: Bulgular, Kaynaklar, Stil, Belge | Aynı anda tek konu görünür; her konu beyaz kartlarla ayrılır |
| Stil seçimi belge metninde görünür, kayıtlı metin değişmez | Bulgular ve bölümler özgün metindeki yerlere bağlıdır; bulgu açılınca özgün görünüme dönülür |
| Belgenin kendi hatası bulgu olur, uygulamanın yanlış okuması düzenleme ekranında düzeltilir | İkisi karışınca kullanıcı neyi düzelteceğini bilemiyor |
| Dar ekranda kanıt alanı altta | Metin görünür kalır |

Renk ve boşluk değerleri: `frontend/src/styles/tokens.css`. `yon-a.html` ve `yon-b.html` taslaktır, analiz yapmaz.
