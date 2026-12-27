# Geliştirme Yol Haritası

| Sürüm | Tarih | İçerik |
|---|---|---|
| **0.1 Alfa** | 8 Ocak 2027 | Beş temel işlev, kılavuzdan kural üretme, atıf–iddia uyumu, kurum karşılaştırma, rapor |
| **1.0 Nihai** | 11 Ocak 2027 | Alfa geri bildirimleri, sürüm karşılaştırma, MLA/Chicago/Vancouver, doğruluk ölçümü |
| **Sonrası** | Final sonrası | Giriş ve kurum rolleri, OCR, açık erişimli tam metin karşılaştırması, atıf ağı, DergiPark bağlantısı |

## Riskler

| Risk | Önlem |
|---|---|
| Alfa ile nihai teslim arasında üç gün var | Ana modüller alfada biter, sonra yalnızca iyileştirme yapılır |
| API anahtarı gecikir | Kesin kurallı modüller anahtarsız çalışır |
| PDF yapıları çok çeşitli | Kullanıcı yanlış algılanan bölümü düzeltebilir; en güvenilir biçim DOCX |
| YZ analizinin Türkçede doğruluğu bilinmiyor | Kesin karar verilmez, örnek kümede ölçülür |
| Veri kaynağı yanıt vermez | Önbellek ve `kontrol edilemedi` durumu |

## Doğrulanacak varsayımlar

- En az bir öğrenci ve bir akademisyenle kısa görüşme yapılmalı; kullanıcı ihtiyaçları şu an yalnızca yayınlara dayanıyor.
