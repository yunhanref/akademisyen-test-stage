# Hazır Bileşen Araştırması

**İnceleme tarihi:** 27 Aralık 2026

Lisans ve sürüm bilgileri GitHub, PyPI ve npm kayıtlarından alındı. "Denendi" yazan bileşenler bu bilgisayarda Python 3.13 ile, Türkçe örneklerle çalıştırıldı.

## Kararlar

| Bileşen | Lisans | Karar | Neden |
|---|---|---|---|
| pdfplumber 0.11.11 | MIT | **Kullanılacak**, denendi | Türkçe karakterler doğru; kelimelerin konumunu ve yazı boyutunu da veriyor |
| python-docx 1.2.0 | MIT | **Kullanılacak** | DOCX yapısına ve biçim bilgisine erişim sağlıyor; denendi. Atıf programlarının metnini atladığı için metin XML'den okunuyor |
| lucide-react | ISC | **Kullanılıyor** | Arayüz ikonları |
| Fraunces ve Schibsted Grotesk (Fontsource) | OFL-1.1 | **Kullanılıyor** | Başlık ve metin yazı tipleri, Türkçe karakterler var |
| reportlab 5.2.0 | BSD | **Kullanılıyor**, yalnızca geliştirmede | Örnek PDF'leri üretir |
| citeproc-py 0.13.2 | BSD 2 maddeli | **Kullanılacak**, denendi | APA ve IEEE çıktıları Türkçe örneklerde kullanılabilir |
| citeproc-py-styles 0.2.0 | Paket MIT, stiller CC BY-SA 3.0 | **Kullanılacak**, denendi | APA, IEEE, MLA, Chicago ve Türkçe APA (`apa-tr`) hazır geliyor |
| RapidFuzz 4.0.1 | MIT | **Kullanılacak** | Künye benzerliği için |
| regex 2026.12.28 | Apache-2.0 ve CNRI-Python | **Kullanılacak** | Kurumun yazdığı desenleri zaman sınırıyla çalıştırabiliyor |
| PDF.js (pdfjs-dist 6.5) | Apache-2.0 | **Gerekirse** | Özgün PDF sayfasını göstermek istersek; Aşama 2'de karar verilecek |
| PyAlex, habanero | MIT | Kullanılmayacak | Birkaç uç için kendi `httpx` istemcimiz yeterli; önbellek, istek sınırı ve hata durumu tek yerde yönetilir |
| pypdf 7.4.2 | BSD-3 | Kullanılmayacak, denendi | Türkçesi doğru, ama pdfplumber ihtiyacı tek başına karşılıyor |
| GROBID | Apache-2.0 | Kullanılmayacak | Windows'ta doğrudan çalışması desteklenmiyor, OpenJDK 21 veya Docker istiyor; bilgisayarda Java 8 var, Docker yok |
| AnyStyle | BSD 2 maddeli | Kullanılmayacak | Ruby gerektiriyor |
| PaperQA 2026.8 | Apache-2.0 | Kullanılmayacak | Hazır bir soru–cevap sistemi; iddia doğrulama bizim özgün parçamız |
| refextract | GPL-2.0+ | Kullanılmayacak | Lisansı ticarileşme hedefini kısıtlar |
| PyMuPDF | AGPL-3.0 | Kullanılmayacak | Aynı neden |
| citeproc-js, citation-js | CPAL/AGPL; citation-js MIT ama citeproc-js'e dayanıyor | Kullanılmayacak | Aynı neden; Python seçeneği yeterli |

**Kendimiz yazacaklarımız:** kaynakça kaydını alanlara ayırma (uygun lisanslı ve Windows'ta kurulumu kolay aday bulunamadı), atıf eşleştirme, kural motoru, kılavuzdan kural üretme, atıf–iddia uyumu ve inceleme ekranı.

## Denemelerde bulunan sorunlar

1. **İki sütunlu PDF:** pdfplumber da pypdf de iki sütunu aynı satırda birleştiriyor. Aşama 2'de kelime konumlarından sütunları kendimiz ayırdık.
2. **Eser adlarında büyük harf:** Dil belirtilmezse citeproc-py "Eğitim ve Bilim" adını "Eğitim Ve Bilim" yapıyor. Kayda `language: tr` eklenince düzeliyor.
3. **MLA ve Chicago'da yazar adı:** citeproc-py, stildeki `initialize="false"` ayarını uygulamıyor ve "Yılmaz, Işıl" yerine "Yılmaz, I." yazıyor. Bu iki stil eklenmeden önce telafi edilmeli. APA ve IEEE etkilenmiyor.
4. **Vancouver:** Pakette `vancouver` adlı stil yok, yalnızca kurumlara özgü türevleri var. Nihai sürüm için CSL deposunda uygun stil aranacak.

## Lisans yükümlülükleri

- CSL stilleri için uygulamada CSL projesi anılmalı ve <https://citationstyles.org/> bağlantısı verilmeli. Stil dosyalarındaki yazar bilgileri korunmalı.
- Kurulan paketlerin lisans bildirimleri ürün dağıtılırken eklenmeli.

## Kaynaklar

- <https://github.com/jsvine/pdfplumber>, <https://github.com/python-openxml/python-docx>
- <https://github.com/citeproc-py/citeproc-py>, <https://github.com/citation-style-language/styles>
- <https://pypi.org/project/citeproc-py-styles/>, <https://pypi.org/project/RapidFuzz/>, <https://pypi.org/project/regex/>
- <https://github.com/mozilla/pdf.js>, <https://github.com/J535D165/pyalex>, <https://github.com/sckott/habanero>
- <https://github.com/grobidOrg/grobid>, <https://grobid.readthedocs.io/en/latest/Frequently-asked-questions/>
- <https://github.com/inukshuk/anystyle>, <https://github.com/Future-House/paper-qa>
- <https://pypi.org/project/refextract/>, <https://github.com/pymupdf/PyMuPDF>
- <https://github.com/zotero/citeproc-js>, <https://github.com/citation-js/citation-js>
