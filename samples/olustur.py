"""Örnek belgeleri üretir. Belgeler depoda hazırdır; yalnızca içerik değişince çalıştırın:

    backend/.venv/Scripts/python samples/olustur.py

Metinler bu proje için yazılmış kurgulardır. Kaynaklar gerçektir; bilinçli hatalar
`beklenen-hatalar.md` dosyasında listelenir.
"""

from io import BytesIO
from pathlib import Path

import docx
import pypdfium2
from docx.shared import Cm, Pt
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import BaseDocTemplate, Frame, NextPageTemplate, PageTemplate, Paragraph
from reportlab.platypus.doctemplate import FrameBreak

HERE = Path(__file__).parent
FONTS = Path("C:/Windows/Fonts")

# Her öğe (tür, metin): baslik, bolum, alt, p, kaynak
TEMIZ = [
    ("baslik", "Akademik Yazımda Denetim Yükü: Biçim, Atıf ve Kaynak Doğruluğu"),
    ("bolum", "ÖZET"),
    ("p", "Akademik yayın sürecinde araştırmacılar yalnızca araştırma yapmaz; metni biçimlendirmek, "
     "kaynakları denetlemek ve hakemlik yapmak için de önemli ölçüde zaman ayırır. Bu çalışmanın "
     "amacı, söz konusu denetim yükünü yayımlanmış çalışmalara dayanarak incelemek ve hangi "
     "adımların yazılımla desteklenebileceğini tartışmaktır. Çalışmada nitel bir derleme yaklaşımı "
     "benimsenmiş, biçimlendirme süresi, sistematik derleme süresi, alıntı doğruluğu ve hakemlik "
     "emeği konularında yayımlanmış dört çalışma seçilmiştir. Seçilen çalışmalar amaç, veri kaynağı, "
     "ölçülen değişken ve temel bulgu açısından karşılaştırılmıştır. Bulgular, biçimlendirmenin "
     "araştırmacılar için düzenli bir zaman kaybı oluşturduğunu, sistematik derlemelerin bir yılı "
     "aşabildiğini ve alıntı hatalarının tıp dergilerinde yaygın olduğunu göstermektedir. Kurala "
     "dayalı adımların, yani biçim ve atıf eşleştirme denetiminin, güvenilir biçimde "
     "otomatikleştirilebileceği değerlendirilmiştir. Buna karşılık bir kaynağın metindeki iddiayı "
     "destekleyip desteklemediği yorum gerektirmektedir. Bu adımda yazılımın karar vermesi yerine "
     "dayanağı göstermesi ve son değerlendirmeyi araştırmacıya bırakması önerilmektedir. Çalışmanın "
     "başlıca sınırlılığı, incelenen yayınların ağırlıklı olarak sağlık bilimleri alanından gelmesi "
     "ve bir bölümünün katılımcıların kendi beyanlarına dayanmasıdır. Gelecek çalışmalarda Türkçe "
     "tezler üzerinde yapılacak ölçümler, denetim yükünün ulusal bağlamda anlaşılmasına katkı "
     "sağlayacaktır. Elde edilen sonuçların enstitülere, dergi editörlerine ve denetim yazılımı "
     "geliştiren ekiplere yol göstermesi beklenmektedir. Çalışma ayrıca, denetim araçlarının neyi "
     "incelediğini ve neyi doğrulayamadığını açıkça bildirmesi gerektiğini savunmaktadır. Böylece "
     "araştırmacı, henüz kontrol edilmemiş bir noktayı yanlışlıkla sorunsuz kabul etmez ve incelemesini buna göre planlar."),
    ("p", "Anahtar Kelimeler: akademik yazım, atıf doğruluğu, biçimlendirme, hakemlik"),
    ("bolum", "1. GİRİŞ"),
    ("p", "Akademik yayın süreci araştırmanın kendisiyle sınırlı değildir. Biçimlendirme için harcanan "
     "süre, makale başına ortanca 14 saat olarak bildirilmiştir (LeBlanc vd., 2019). Sistematik "
     "derlemelerde ise kayıttan yayına kadar geçen süre ortalama 67,3 haftadır (Borah vd., 2017)."),
    ("p", "Bu çalışma, denetim yükünün hangi adımlarda yoğunlaştığını incelemektedir. Çalışmanın "
     "sorusu şudur: Hangi denetim adımları güvenle otomatikleştirilebilir?"),
    ("bolum", "2. YÖNTEM"),
    ("alt", "2.1. Çalışmaların Seçimi"),
    ("p", "Derlemeye, akademik emeği veya atıf doğruluğunu ölçen dört çalışma alınmıştır. Seçimde "
     "yayının hakemli olması ve özetine açık erişim bulunması aranmıştır."),
    ("alt", "2.2. Karşılaştırma"),
    ("p", "Çalışmalar amaç, veri kaynağı ve temel bulgu açısından karşılaştırılmıştır."),
    ("bolum", "3. BULGULAR"),
    ("p", "Alıntı hataları tıp dergilerinde yaygındır; toplam hata oranı %25,4 olarak tahmin "
     "edilmiştir (Jergas ve Baethge, 2015). Aczél vd. (2021), 2020 yılında hakemliğe dünya genelinde "
     "100 milyon saatten fazla zaman ayrıldığını tahmin etmiştir."),
    ("bolum", "4. TARTIŞMA VE SONUÇ"),
    ("p", "Biçim ve atıf eşleştirme denetimi kurala dayalıdır ve otomatikleştirilebilir. Bir kaynağın "
     "iddiayı destekleyip desteklemediği ise yorum gerektirir. Bu nedenle denetim araçları karar "
     "vermek yerine dayanağı göstermelidir."),
    ("bolum", "KAYNAKÇA"),
    ("kaynak", "Aczél, B., Szászi, B., & Holcombe, A. O. (2021). A billion-dollar donation: Estimating "
     "the cost of researchers’ time spent on peer review. Research Integrity and Peer Review, 6(1), "
     "14. https://doi.org/10.1186/s41073-021-00118-2"),
    ("kaynak", "Borah, R., Brown, A. W., Capers, P. L., & Kaiser, K. A. (2017). Analysis of the time and "
     "workers needed to conduct systematic reviews of medical interventions using data from the "
     "PROSPERO registry. BMJ Open, 7(2), e012545. https://doi.org/10.1136/bmjopen-2016-012545"),
    ("kaynak", "Jergas, H., & Baethge, C. (2015). Quotation accuracy in medical journal articles: A "
     "systematic review and meta-analysis. PeerJ, 3, e1364. https://doi.org/10.7717/peerj.1364"),
    ("kaynak", "LeBlanc, A. G., Barnes, J. D., Saunders, T. J., Tremblay, M. S., & Chaput, J.-P. (2019). "
     "Scientific sinkhole: The pernicious price of formatting. PLoS ONE, 14(9), e0223116. "
     "https://doi.org/10.1371/journal.pone.0223116"),
]

HATALI = [
    ("baslik", "Akademik Yazımda Üretken Yapay Zekâ: Kaynakça ve Tespit Sorunları"),
    ("bolum", "Özet"),
    ("p", "Bu çalışmada üretken yapay zekâ araçlarının akademik yazımda kullanımı incelenmiştir. "
     "Kaynakça doğruluğu ve yapay zekâ metin tespiti konularında yayımlanmış çalışmalar "
     "karşılaştırılmıştır. Bulgular, iki alanda da insan denetiminin gerekli olduğunu "
     "göstermektedir."),
    ("p", "Anahtar Kelimeler: yapay zekâ, kaynakça, atıf, tespit, etik, yayın, denetim"),
    ("bolum", "1. Giriş"),
    ("p", "Üretken yapay zekâ araçları, araştırmacıların yazım alışkanlıklarını kısa sürede "
     "değiştirmiştir [5]. Öğrencilerin büyük çoğunluğu bu araçları ödevlerinde düzenli olarak "
     "kullanmaktadır. Bu yaygınlık, üretilen metnin ve kaynakların nasıl denetleneceği sorusunu öne "
     "çıkarmaktadır."),
    ("p", "Kaynakça bu denetimin ilk adımıdır. GPT-4’ün ürettiği kaynakların yarısından fazlası "
     "uydurmadır [1]. Araştırmacının her kaynağı özgün yayından kontrol etmesi bu nedenle "
     "zorunludur."),
    ("bolum", "2. Bulgular"),
    ("p", "Yapay zekâ metnini tespit eden araçlar doğru ve güvenilir bulunmamıştır [3]. Ana dili "
     "İngilizce olmayan yazarların metinleri de sıklıkla yanlış sınıflandırılmaktadır [2]. Hatalı "
     "yayınların etkisi uzun sürebilir; aşı ile otizm arasında ilişki kuran çalışma buna örnektir "
     "[6]. Kurumsal denetimin yararları başka bir çalışmada da gösterilmiştir [7]."),
    ("bolum", "3. Sonuç"),
    ("p", "Tespit puanı tek başına bir ihlal kararına dayanak olamaz. Kurumların bu puanı yalnızca "
     "inceleme başlatan bir gösterge olarak ele alması daha uygundur."),
    ("bolum", "Kaynakça"),
    ("kaynak", "[1] W. H. Walters ve E. I. Wilder, “Fabrication and errors in the bibliographic "
     "citations generated by ChatGPT,” Scientific Reports, c. 13, 14045, 2023, "
     "doi: 10.1038/s41598-023-41032-5."),
    ("kaynak", "[2] W. Liang, M. Yuksekgonul, Y. Mao, E. Wu ve J. Zou, “GPT detectors are biased "
     "against non-native English writers,” Patterns, c. 4, sy. 7, 100779, 2023, "
     "doi: 10.1016/j.patter.2023.100779."),
    ("kaynak", "[3] D. Weber-Wulff vd., “Testing of detection tools for AI-generated text,” "
     "International Journal for Educational Integrity, 2023."),
    ("kaynak", "[4] H. Jergas ve C. Baethge, “Quotation accuracy in medical journal articles,” PeerJ, "
     "c. 3, e1364, 2015, doi: 10.7717/peerj.1364."),
    ("kaynak", "[6] A. J. Wakefield vd., “Ileal-lymphoid-nodular hyperplasia, non-specific colitis, and "
     "pervasive developmental disorder in children,” The Lancet, c. 351, sy. 9103, ss. 637–641, "
     "1998, doi: 10.1016/S0140-6736(97)11096-0."),
    ("kaynak", "[7] A. Örnek ve B. Deneme, “Kurumsal denetim yazılımlarının tez kalitesine etkisi,” "
     "Kurgusal Araştırmalar Dergisi, c. 2, ss. 11–24, 2024, doi: 10.9999/ornek.uydurma.2024."),
]

INGILIZCE = [
    ("baslik", "Auditing Citations in the Age of Generative Text"),
    ("p", "Abstract—Generative language models can produce fluent text with unreliable references. "
     "This paper reviews published evidence on fabricated citations and quotation errors. We find that "
     "both problems are measurable and that rule-based checks can detect part of them. We argue that "
     "tools should report the evidence they used rather than a single score."),
    ("p", "Index Terms—citation accuracy, language models, research integrity"),
    ("bolum", "I. INTRODUCTION"),
    ("p", "References allow readers to verify what authors claim. In one evaluation, 55% of the "
     "citations generated by GPT-3.5 and 18% of those generated by GPT-4 were fabricated [1]. Errors "
     "also occur in human writing: a meta-analysis of medical journals estimated a total quotation "
     "error rate of 25.4% [2]. These findings motivate systematic checking before submission."),
    ("p", "Manual checking is slow. Each reference must be located, compared with its metadata, and read "
     "against the sentence that cites it. The first two steps follow clear rules, whereas the third "
     "requires interpretation and therefore a careful presentation of uncertainty."),
    ("bolum", "II. METHOD"),
    ("p", "We compared published studies by aim, data source, and main finding. Only peer-reviewed "
     "studies with an available abstract were considered. No new data were collected, and no "
     "statistical synthesis was attempted because the studies measure different outcomes."),
    ("bolum", "III. RESULTS"),
    ("p", "Fabricated references and quotation errors are distinct problems. The first concerns whether "
     "a source exists; the second concerns whether an existing source supports the claim. Detection "
     "tools for generated text address neither problem and were found to be neither accurate nor "
     "reliable [3]."),
    ("p", "Matching in-text citations to the reference list is deterministic. Verifying metadata depends "
     "on the coverage of the data source, so a missing record is not proof of fabrication."),
    ("bolum", "IV. CONCLUSION"),
    ("p", "Auditing tools should separate deterministic checks from interpretation. They should state "
     "what was examined and what could not be verified. Final decisions remain with authors, reviewers, "
     "and editors."),
    ("bolum", "REFERENCES"),
    ("kaynak", "[1] W. H. Walters and E. I. Wilder, “Fabrication and errors in the bibliographic "
     "citations generated by ChatGPT,” Sci. Rep., vol. 13, Art. no. 14045, 2023."),
    ("kaynak", "[2] H. Jergas and C. Baethge, “Quotation accuracy in medical journal articles—a "
     "systematic review and meta-analysis,” PeerJ, vol. 3, Art. no. e1364, 2015."),
    ("kaynak", "[3] D. Weber-Wulff et al., “Testing of detection tools for AI-generated text,” Int. J. "
     "Educ. Integr., vol. 19, Art. no. 26, 2023."),
]  # fmt: skip


def word(content, path: Path, left_cm: float, styled: bool) -> None:
    """`styled` False ise başlıklar, tezlerde sık görüldüğü gibi yalnızca kalın yazılır."""
    document = docx.Document()
    section = document.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.left_margin = Cm(left_cm)
    section.right_margin = section.top_margin = section.bottom_margin = Cm(2.5)
    normal = document.styles["Normal"]
    normal.font.name, normal.font.size = "Times New Roman", Pt(12)
    normal.paragraph_format.line_spacing = 1.5
    for kind, text in content:
        if kind == "baslik":
            document.add_heading(text, 0)
        elif kind in ("bolum", "alt") and styled:
            document.add_heading(text, 1 if kind == "bolum" else 2)
        elif kind in ("bolum", "alt"):
            document.add_paragraph().add_run(text).bold = True
        else:
            paragraph = document.add_paragraph(text)
            if kind == "kaynak":
                paragraph.paragraph_format.left_indent = Cm(1.25)
                paragraph.paragraph_format.first_line_indent = Cm(-1.25)
                paragraph.paragraph_format.line_spacing = 1.0
    document.save(path)


def pdf(content, path: Path, columns: int, header: str) -> None:
    pdfmetrics.registerFont(TTFont("Metin", FONTS / "times.ttf"))
    pdfmetrics.registerFont(TTFont("Metin-Bold", FONTS / "timesbd.ttf"))
    size = 10 if columns == 2 else 12
    body = ParagraphStyle("p", fontName="Metin", fontSize=size, leading=size * 1.25,
                          alignment=TA_JUSTIFY, firstLineIndent=12 if columns == 2 else 28)  # fmt: skip
    styles = {
        "baslik": ParagraphStyle("t", fontName="Metin-Bold", fontSize=18, leading=22,
                                 alignment=TA_CENTER, spaceAfter=14),
        "bolum": ParagraphStyle("h", fontName="Metin-Bold", fontSize=size, leading=size * 1.3,
                                spaceBefore=10, spaceAfter=4, keepWithNext=1),
        "p": body,
        "kaynak": ParagraphStyle("r", parent=body, firstLineIndent=-18, leftIndent=18, spaceAfter=3),
    }  # fmt: skip
    styles["alt"] = styles["bolum"]
    width, height = A4
    margin, gap, top = 56, 20, 130
    column = (width - 2 * margin - gap) / 2

    def furniture(canvas, document) -> None:
        canvas.setFont("Metin", 8)
        canvas.drawCentredString(width / 2, height - 36, header)
        canvas.drawCentredString(width / 2, 30, str(document.page))

    document = BaseDocTemplate(str(path), pagesize=A4, title="", author="")
    if columns == 1:
        frames = [Frame(margin, 60, width - 2 * margin, height - 120)]
        document.addPageTemplates(PageTemplate("tek", frames, onPage=furniture))
        story = []
    else:
        # İlk sayfa kısa tutulur ki belge ikinci sayfaya geçsin.
        first = [Frame(margin, height - 60 - top, width - 2 * margin, top - 40)] + [
            Frame(margin + i * (column + gap), 330, column, height - 390 - top) for i in range(2)
        ]
        later = [Frame(margin + i * (column + gap), 60, column, height - 120) for i in range(2)]
        document.addPageTemplates([
            PageTemplate("ilk", first, onPage=furniture),
            PageTemplate("diger", later, onPage=furniture),
        ])
        story = [NextPageTemplate("diger")]
    for kind, text in content:
        story.append(Paragraph(text, styles[kind]))
        if kind == "baslik" and columns == 2:
            story.append(FrameBreak())
    document.build(story)


def scan(source: Path, path: Path) -> None:
    """PDF'in ilk sayfasını resme çevirir; seçilebilir metin kalmaz."""
    image = pypdfium2.PdfDocument(source)[0].render(scale=1.3).to_pil().convert("L")
    buffer = BytesIO()
    image.save(buffer, "JPEG", quality=60)
    canvas = Canvas(str(path), pagesize=A4)
    canvas.drawImage(ImageReader(buffer), 0, 0, *A4)
    canvas.save()


if __name__ == "__main__":
    word(TEMIZ, HERE / "temiz-tr.docx", left_cm=4, styled=True)
    word(HATALI, HERE / "hatali-tr.docx", left_cm=4, styled=False)
    pdf(HATALI, HERE / "hatali-tr.pdf", columns=1, header="Örnek Araştırmalar Dergisi")
    pdf(INGILIZCE, HERE / "iki-sutun-en.pdf", columns=2, header="Sample Journal of Research Auditing")
    scan(HERE / "hatali-tr.pdf", HERE / "taranmis.pdf")
