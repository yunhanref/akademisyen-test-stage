import { Printer } from "lucide-react";
import { useEffect, useState } from "react";
import {
  fetchDocument,
  fetchOverview,
  messageOf,
  type CheckKey,
  type DocumentDetail,
  type Overview,
} from "../api/client";
import { makeSlicer, sectionAt } from "../text";
import { Evidence, Severity, SEVERITY_LABELS } from "./AuditPanel";
import { CHECK_NAMES, checkLabel, SEVERITIES, shorten } from "./OverviewPanel";
import { Sidebar } from "./Sidebar";
import { LEVELS } from "./UsagePanel";

/** Her denetimin neye baktığı ve neyi göremediği */
const METHODS: Record<CheckKey, [string, string]> = {
  headings: [
    "Başlıkların numarası, sırası ve yazılışı belgenin kendi içinde karşılaştırılır.",
    "Başlık olarak okunamayan satırlar denetlenmez.",
  ],
  citations: [
    "Metindeki atıflar kaynakçadaki kayıtlarla eşleştirilir, künyelerin eksikleri aranır.",
    "Alışılmadık biçimde yazılmış atıflar gözden kaçabilir. Dipnotlar okunmaz.",
  ],
  references: [
    "Künyeler Crossref, OpenAlex ve doi.org kayıtlarıyla karşılaştırılır.",
    "Bu veri kaynakları her yayını içermez. Bulunamayan kaynak sahte demek değildir.",
  ],
  rules: [
    "Seçilen kurumun uygulamaya girilmiş kuralları belgede ölçülür.",
    "Yalnızca girilmiş kurallar denetlenir; kılavuzun bütünü yerine geçmez. PDF’te yazı biçimi ölçülemez.",
  ],
  ai: [
    "Özetin öğeleri, giriş ile sonucun uyumu ve akademik dil Google Gemini’ye sorulur.",
    "Sonuçlar yapay zekâ yorumudur. Yanlış veya eksik olabilir.",
  ],
  claims: [
    "Atıflı cümleler kaynağın OpenAlex’teki özetiyle Google Gemini’ye karşılaştırtılır, atıfsız iddialar aranır.",
    "Kaynağın tam metni okunmaz. Özette geçmeyen doğru bilgi eksik görünebilir.",
  ],
};

/** Yazdırılabilir denetim raporu. Yalnızca alınmış sonuçları gösterir. */
export function Report({ id, appName }: { id: number; appName: string }) {
  const [data, setData] = useState<[DocumentDetail, Overview] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let current = true;
    Promise.all([fetchDocument(id), fetchOverview(id)]).then(
      (value) => current && setData(value),
      (reason: unknown) => current && setError(messageOf(reason)),
    );
    return () => {
      current = false;
    };
  }, [id]);

  return (
    <div className="layout">
      <Sidebar appName={appName} />
      <main className="page report">
        {error && (
          <div role="alert">
            <h1>Rapor açılamadı</h1>
            <p>{error}</p>
            <a href="#/belgeler">Belgelere dön</a>
          </div>
        )}
        {!data && !error && <p role="status">Rapor hazırlanıyor…</p>}
        {data && <Content document={data[0]} overview={data[1]} appName={appName} />}
      </main>
    </div>
  );
}

function Content({
  document: detail,
  overview,
  appName,
}: {
  document: DocumentDetail;
  overview: Overview;
  appName: string;
}) {
  const { checks, findings, undecided, usage, models } = overview;
  const slice = makeSlicer(detail.text);
  const unfinished = checks.filter((item) => item.status !== "done");

  /** Bölümün adı ve ilgili metin */
  function placeOf({ start, end }: { start: number | null; end: number | null }) {
    if (start === null || end === null) return null;
    const section = sectionAt(detail.sections, start);
    return `${section ? `${section}: ` : ""}“${shorten(slice({ start, end }))}”`;
  }

  /** Tarayıcı PDF'in adını sayfa başlığından alır. */
  function print() {
    const old = document.title;
    document.title = `Denetim raporu - ${detail.title}`;
    window.addEventListener("afterprint", () => (document.title = old), { once: true });
    window.print();
  }

  return (
    <>
      <div className="actions no-print">
        <a className="button" href={`#/belge/${detail.id}`}>
          Belgeye dön
        </a>
        <button type="button" className="button primary" onClick={print}>
          <Printer size={18} aria-hidden /> Yazdır veya PDF kaydet
        </button>
      </div>
      <header>
        <h1>Akademik denetim raporu</h1>
        <p className="report-title">{detail.title}</p>
        <p className="muted">
          {[
            new Date().toLocaleDateString("tr-TR", { dateStyle: "long" }),
            detail.filename,
            `${overview.word_count.toLocaleString("tr-TR")} kelime`,
            overview.profile_name ? `Kurum: ${overview.profile_name}` : "Kurum seçilmedi",
          ].join(" · ")}
        </p>
      </header>

      <section>
        <h2>1. Özet</h2>
        <table>
          <caption>Bulguların önem dağılımı</caption>
          <thead>
            <tr>
              {SEVERITIES.map((item) => (
                <th key={item} scope="col">
                  {SEVERITY_LABELS[item]}
                </th>
              ))}
              <th scope="col">Karar verilemedi</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              {SEVERITIES.map((item) => (
                <td key={item}>{findings.filter((f) => f.severity === item).length}</td>
              ))}
              <td>{undecided.length}</td>
            </tr>
          </tbody>
        </table>
        <table>
          <caption>Denetimlerin durumu</caption>
          <thead>
            <tr>
              <th scope="col">Denetim</th>
              <th scope="col">Durum</th>
              <th scope="col">Bulgu</th>
            </tr>
          </thead>
          <tbody>
            {checks.map((item) => (
              <tr key={item.key}>
                <th scope="row">{CHECK_NAMES[item.key]}</th>
                <td>
                  {checkLabel(item)}
                  {item.note && <small className="muted"> {item.note}</small>}
                </td>
                <td>{findings.filter((f) => f.check === item.key).length}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {unfinished.length > 0 && (
          <p>
            <strong>Bu rapor eksiktir.</strong> Tamamlanmayan denetimler:{" "}
            {unfinished.map((item) => CHECK_NAMES[item.key]).join(", ")}.
          </p>
        )}
        <p className="muted small">
          Toplam puan verilmez, çünkü farklı türdeki bulgular tek sayıyla karşılaştırılamaz.
        </p>
      </section>

      <section>
        <h2>2. Bulgular</h2>
        {findings.length === 0 && <p>Yapılan denetimlerde uyuşmazlık veya eksik görülmedi.</p>}
        <ol className="report-findings">
          {findings.map((item) => {
            const places = item.evidence.places?.length ?? 0;
            return (
              <li key={`${item.code}-${item.start}-${item.message}`}>
                <h3>
                  <Severity value={item.severity} /> {item.message}
                </h3>
                <dl>
                  <dt>Yer</dt>
                  <dd>
                    {placeOf(item) ?? "Belgenin bütünü"}
                    {places > 1 && ` ve ${places - 1} yer daha`}
                  </dd>
                  <dt>Dayanak</dt>
                  <dd>
                    <Evidence
                      finding={item}
                      reference={detail.audit.references.find((r) => r.start === item.start)}
                    />
                  </dd>
                  {item.suggestion && (
                    <>
                      <dt>Öneri</dt>
                      <dd>{item.suggestion}</dd>
                    </>
                  )}
                </dl>
              </li>
            );
          })}
        </ol>
      </section>

      <section>
        <h2>3. Karar verilemeyenler</h2>
        {undecided.length === 0 ? (
          <p>Karar verilemeyen sonuç yok.</p>
        ) : (
          <>
            <p>Bunlar hata sayılmaz. Kendiniz kontrol etmelisiniz.</p>
            <ul>
              {undecided.map((item, index) => (
                <li key={index}>
                  <strong>{CHECK_NAMES[item.check]}:</strong> {item.message}
                  {placeOf(item) && <span className="muted"> {placeOf(item)}</span>}
                </li>
              ))}
            </ul>
          </>
        )}
      </section>

      <section>
        <h2>4. Yazım biçimi</h2>
        <p>
          <strong>Bu deneysel bir tahmindir, kanıt değildir.</strong> Bölümlerin yazımının yapay zekâ
          metnine benzerliğini gösterir. İnsan yazısı yüksek, yapay zekâ yazısı düşük çıkabilir.
          Kimseyi suçlamak için kullanılamaz.
        </p>
        {!usage.supported ? (
          <p>Ölçüm yalnızca Türkçe belgelerde yapılır.</p>
        ) : usage.sections.length === 0 ? (
          <p>Belgede ölçülecek bölüm bulunamadı.</p>
        ) : (
          <table>
            <caption>Bölümlerin benzerlik düzeyi</caption>
            <thead>
              <tr>
                <th scope="col">Bölüm</th>
                <th scope="col">Kelime</th>
                <th scope="col">Düzey</th>
              </tr>
            </thead>
            <tbody>
              {usage.sections.map((item) => (
                <tr key={item.start}>
                  <th scope="row">{item.heading}</th>
                  <td>{item.words.toLocaleString("tr-TR")}</td>
                  <td>{LEVELS[item.level ?? "none"].name}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <section>
        <h2>5. Yöntem ve sınırlılıklar</h2>
        <dl>
          {checks.map(({ key }) => (
            <div key={key}>
              <dt>{CHECK_NAMES[key]}</dt>
              <dd>
                {METHODS[key][0]} {METHODS[key][1]}
              </dd>
            </div>
          ))}
          <div>
            <dt>Yazım biçimi</dt>
            <dd>
              Cümle uzunluğu değişkenliği, kelime çeşitliliği ve kalıp ifade sıklığı bilgisayarda
              ölçülür. Sınırlar 2020-2021 tarihli altı Türkçe makaleyle belirlendi.
            </dd>
          </div>
        </dl>
        {models.length > 0 && <p>Kullanılan yapay zekâ modeli: {models.join(", ")}.</p>}
        {detail.warnings.length > 0 && (
          <>
            <p>Belge okunurken çıkan uyarılar:</p>
            <ul>
              {detail.warnings.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </>
        )}
        <p>
          Rapor {appName} ile kendiliğinden hazırlandı. Danışman veya jüri değerlendirmesinin yerine
          geçmez.
        </p>
      </section>
    </>
  );
}
