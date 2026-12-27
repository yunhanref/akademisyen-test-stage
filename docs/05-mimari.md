# Sistem Mimarisi

```mermaid
flowchart LR
  U[Kullanıcı] --> W[Arayüz<br/>React]
  W -->|/api| S[Sunucu<br/>FastAPI]
  S --> P[Belge ayrıştırma]
  P --> D[(SQLite)]
  S --> A[Analiz yöneticisi]
  A --> K[Atıf]
  A --> R[Kural motoru]
  A --> I[İddia]
  A --> Y[YZ kullanımı]
  K & I --> V[Veri kaynakları<br/>Crossref, OpenAlex]
  R & I & Y --> L[Dil modeli katmanı]
  K & R & I & Y -->|ortak Bulgu yapısı| D
  S --> T[Literatür] --> V
```

## Bir belgenin yolu

1. **Yükleme:** Tür ve boyut denetlenir, metin çıkarılır.
2. **Ayrıştırma:** Bölümler, cümleler, kaynakça kayıtları ve atıflar konumlarıyla saklanır.
3. **Analiz:** Her modül ayrı bir `AnalysisRun` olarak arka planda çalışır. Biri hata verirse diğerleri sürer.
4. **Bulgular:** Hepsi aynı `Finding` yapısını üretir: konum, önem, yöntem, dayanak, öneri.
5. **Gösterim:** Panel, inceleme ekranı ve rapor aynı bulguları okur.

## Temel kararlar

| Karar | Neden | Bedeli |
|---|---|---|
| Kesin iş kodda, yorum YZ'de | Tekrarlanabilir ve ücretsiz kontrol | İki tür sonuç arayüzde ayırt edilmeli |
| Kurallar veritabanında, tür + parametre olarak | Kurum kod yazmadan kural ekler | Yeni kural *türü* kod gerektirir; serbest metin kuralı bunu kısmen telafi eder |
| Tek sunucu, SQLite | Kurulumu kolay, alfa için yeterli | Çok kullanıcılı kullanımda PostgreSQL'e geçilmeli |
| Analizler sunucu içinde arka planda | Ek servis gerekmez | Sunucu kapanırsa analiz yarım kalır ve başarısız sayılır |
| Dış servisler tek katmandan | Önbellek, istek sınırı ve hata durumu ortak | – |

## Güven sınırları

- Tarayıcıya hiçbir API anahtarı gönderilmez.
- Veri kaynaklarına yalnızca künye veya arama sorgusu gider.
- Dil modeline belge metni yalnızca o belge için onay verilmişse gider (`external_ai_consent`).
- Belge ve kaynak özetleri dil modeline "veri" olarak verilir; içlerindeki talimatlar uygulanmaz. Modelin araç kullanma yetkisi yoktur.
- Dil modelinin döndürdüğü konum ve alıntılar belgede aranarak doğrulanır; bulunamayan bulgu gösterilmez.
- Alfada giriş sistemi olmadığından sunucu yalnızca bu bilgisayardan erişilebilir.

## Büyüme yolu

Kurum hesapları ve roller → PostgreSQL → ayrı analiz kuyruğu → kurum sistemleriyle bağlantı. Modüller ortak bulgu yapısına bağlı olduğundan yeni analiz eklemek mevcutları değiştirmez.
