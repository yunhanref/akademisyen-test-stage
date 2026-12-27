# Örnek belgeler ve beklenen sonuçlar

Metinler bu proje için yazılmış kurgulardır. `[7]` dışındaki kaynaklar gerçektir. Bu liste, sonraki modüllerin doğruluk ölçümünde beklenen sonuçtur.

| Dosya | Amaç |
|---|---|
| `temiz-tr.docx` | Hatasız Türkçe belge, yazar–yıl atıfları. Bulgu çıkarsa yanlış alarmdır |
| `hatali-tr.docx`, `hatali-tr.pdf` | Bilinçli hatalı Türkçe belge, numaralı atıflar. Word'de başlıklar stil yerine elle kalın yazılmıştır |
| `iki-sutun-en.pdf` | İki sütunlu, iki sayfalı İngilizce belge |
| `taranmis.pdf` | Metin içermeyen taranmış sayfa. Yükleme açıklamayla reddedilmelidir |

## `hatali-tr` içindeki hatalar

| No | Yer | Hata | Bulması gereken modül |
|---|---|---|---|
| 1 | Giriş, `[5]` | Kaynakçada yok | Atıf eşleştirme |
| 2 | Kaynakça, `[4]` | Metinde atıf yok | Atıf eşleştirme |
| 3 | Kaynakça, `[3]` | Cilt (19) ve makale numarası (26) eksik | Künye denetimi |
| 4 | Kaynakça, `[6]` | Yayın geri çekilmiş | Künye doğrulama |
| 5 | Kaynakça, `[7]` | Uydurma kaynak; DOI Crossref'te yok (404). Sonuç "bulunamadı" olmalı, "sahte" değil | Künye doğrulama |
| 6 | Giriş, `[1]` cümlesi | Kaynağa göre GPT-4 oranı %18, "yarısından fazla" değil. %55 GPT-3.5'e ait | Bilgi doğrulama |
| 7 | Giriş, "Öğrencilerin büyük çoğunluğu…" | Güçlü iddia, atıf yok | Bilgi doğrulama |
| 8 | Özet | 30 kelime; Topkapı en az 200 istiyor | Kural denetimi |
| 9 | Anahtar kelimeler | 7 adet; Başkent FBE en fazla 5 istiyor | Kural denetimi |
| 10 | Belge | Yöntem bölümü yok | Kural denetimi |

`temiz-tr.docx` özeti 200–400 kelime aralığındadır, iki kurumun kuralına da uyar.
