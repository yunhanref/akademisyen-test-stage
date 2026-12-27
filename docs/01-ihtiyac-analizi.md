# Akademik İhtiyaç ve Problem Analizi

**Tarih:** 27 Aralık 2026 · Yöntem: yayımlanmış çalışmaların ve kurum kılavuzlarının taranması. Kullanıcı görüşmesi henüz yapılmadı; aşağıdaki kullanıcı tanımları bu kaynaklardan çıkardığımız varsayımlardır.

## Öne çıkan sonuç

Taradığımız çalışmalarda üç sorun öne çıkıyor: literatürü elemek, biçim kurallarına uymak ve kaynakları kontrol etmek. Son ikisi büyük ölçüde kurala dayalı olduğu için güvenle otomatikleştirilebilir. Bir kaynağın iddiayı destekleyip desteklemediği ise yorum ister; burada sistem karar vermemeli, dayanağı göstermeli.

## Kanıtlar

| Problem | Bulgu | Kaynak | Sınır |
|---|---|---|---|
| Literatür taraması uzun sürüyor | 195 sistematik derlemede ortalama süre 67,3 hafta; bulunan çalışmaların ortalama %2,94'ü derlemeye girmiş | [Borah vd., 2017](https://doi.org/10.1136/bmjopen-2016-012545) | Yalnızca tıp; süre yayımlanmayı da içeriyor |
| Biçimlendirme zaman alıyor | Makale başına ortanca 14 saat, kişi başına yılda 52 saat | [LeBlanc vd., 2019](https://doi.org/10.1371/journal.pone.0223116) | 372 kişinin kendi beyanı, %60'ı Kanada'dan |
| Atıflar kaynağı doğru yansıtmıyor | Tıp dergilerinde toplam alıntı hatası %25,4; ciddi hata %11,9 | [Jergas ve Baethge, 2015](https://doi.org/10.7717/peerj.1364) | Çalışmalar arasında büyük fark var |
| Yapay zekâ kaynak uyduruyor | Uydurma kaynak oranı GPT-3.5'te %55, GPT-4'te %18 | [Walters ve Wilder, 2023](https://doi.org/10.1038/s41598-023-41032-5) | Eski modeller; bugünkü oran farklı olabilir |
| Geri çekilen yayınlara atıf sürüyor | İncelenen bir makalede, geri çekilme sonrası atıfların %96'sı bunu belirtmemiş (107/112) | [Schneider vd., 2020](https://doi.org/10.1007/s11192-020-03631-1) | Tek makalelik vaka çalışması |
| YZ dedektörleri güvenilir değil | 14 araç doğru ve güvenilir bulunmamış | [Weber-Wulff vd., 2023](https://doi.org/10.1007/s40979-023-00146-z) | 2023'teki araçlar |
| Dedektörler bazı yazarları dezavantajlı kılıyor | Ana dili İngilizce olmayanların metinleri sık sık YZ sanılmış | [Liang vd., 2023](https://doi.org/10.1016/j.patter.2023.100779) | İngilizce metinler; Türkçe için veri bulamadık |
| Hakemlik büyük bir yük | 2020'de dünya genelinde 100 milyon saatten fazla | [Aczél vd., 2021](https://doi.org/10.1186/s41073-021-00118-2) | Tahmin |

Verileri Crossref/OpenAlex kayıtlarındaki özetlerden aldık, tam metinleri okumadık.

## Türkiye'de durum

- **Kurallar kurumdan kuruma değişiyor, hatta çelişiyor:**

| Kural | [Başkent Ü. Fen Bilimleri](https://fbe.baskent.edu.tr/kw/upload/910/dosyalar/tez-klavuzu-1-1.pdf) (2024) | [İstanbul Topkapı Ü.](https://www.topkapi.edu.tr/resources/files/enstitu/dosyalar/TezVeProjeYazimKilavuzu15.05.2025.pdf) (2025) |
|---|---|---|
| Özet uzunluğu | En fazla 400 kelime (PDF s. 9) | En az 200 kelime (s. 4) |
| Sol kenar boşluğu | 3 cm (PDF s. 3) | 4 cm (s. 6) |
| Metin satır aralığı | 1,5 (PDF s. 4) | 1,5 (s. 5) |
| Anahtar kelime | En fazla 5 (PDF s. 9) | Taramamızda sayı bulamadık |

- **Kontrol elle yapılıyor.** Örneğin [Marmara](https://muisef.marmara.edu.tr/dosya/muisef/Tez%20Kontrol%C3%BC%20%C4%B0%C3%A7in%20Checklist.docx) ve [Akdeniz](https://webis.akdeniz.edu.tr/uploads/1050/.tmb/Tez-Kontrol-Listesi.pdf) üniversiteleri tez kontrol listesi yayımlıyor.
- **YZ kullanımı düzenleniyor.** YÖK 2024'te [üretken yapay zekâ etik rehberi](https://www.yok.gov.tr/en/Sayfalar/news/2024/cohe-has-prepared-the-ethics-guide-of-generative-artificial-intelligence-use.aspx) yayımladı.
- **Bulamadığımız veri:** Türkçe tezlerdeki atıf hatalarının oranını ölçen bir çalışmaya bu taramada rastlamadık.

## Kim, neye ihtiyaç duyuyor?

| Kullanıcı | Sorun | Platformdaki karşılığı |
|---|---|---|
| Lisansüstü öğrenci | Kılavuza uymadığı için tezin geri dönmesi | Kendi kurumunun kurallarıyla ön denetim |
| Araştırmacı | Atıf–kaynakça uyumsuzluğu, farklı dergi stilleri | Atıf eşleştirme, künye doğrulama, stil dönüşümü |
| Danışman, hakem | Kaynakların iddiayı destekleyip desteklemediğini kontrol etmek | Atıf–iddia karşılaştırması, dayanak gösterimi |
| Dergi editörü | Ön kontrolün elle yapılması | Dergi profili ve denetim raporu |
| Enstitü | Kuralların kişiden kişiye farklı uygulanması | Kurumun kendi tanımladığı ortak kural seti |

## Yönergenin yedi sorusu

1. **En çok zaman alan işler:** Literatür eleme ve biçimlendirme (yukarıdaki veriler).
2. **Nasıl verimli olur?** Kesin kurallar koda, yorum gerektiren işler yapay zekâya, karar insana bırakılarak.
3. **Mevcut araçların eksikleri:** [02-rakip-analizi.md](02-rakip-analizi.md).
4. **Kalite nasıl sistematik değerlendirilir?** Tek puanla değil; her biri konumu, dayanağı ve yöntemi belli bulgularla.
5. **Kurumlar nerede destek istiyor?** Biçim ön denetimi, kaynak kontrolü ve tutarlı kural uygulaması.
6. **Tek platform mümkün mü?** Evet, modüller aynı belge ve bulgu yapısını paylaşırsa. Mimarimizin temeli bu.
7. **Ne kazandıracak?** Kurumun Türkçe kılavuzunu, dayanak maddesi belli kurallara dönüştürüp belgeyle birlikte denetleyen bütünleşik bir akış.
