import { CircleAlert, ExternalLink, FileText, Search } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  comparePublications,
  fetchReferences,
  messageOf,
  previewComparison,
  previewQueries,
  searchLiterature,
  suggestQueries,
  type CompareRow,
  type LiteratureResult,
  type Publication,
  type PublicationReferences,
} from "../api/client";
import { carriedTopic, clearCarriedTopic } from "../literatureTopic";
import { AiDialog } from "./AiDialog";
import { SendProgress } from "./SendDialog";
import { Sidebar } from "./Sidebar";

const PAGE_SIZE = 20;
const MAX_COMPARED = 6;
// Süre sınırı varken bundan az sonuç çıkarsa süreyi uzatmak önerilir.
const FEW_RESULTS = 10;

const LANGUAGES: Record<string, string> = { tr: "Türkçe", en: "İngilizce" };
const TYPES: Record<string, string> = {
  article: "Makale",
  review: "Derleme",
  dissertation: "Tez",
  book: "Kitap",
  "book-chapter": "Kitap bölümü",
  "conference-paper": "Bildiri",
  "proceedings-article": "Bildiri",
  preprint: "Ön baskı",
};
const typeName = (type: string) => TYPES[type] ?? "Diğer";
const languageName = (code: string | null) => (code && LANGUAGES[code]) || "Diğer dil";

const COLUMNS = [
  ["purpose", "Amaç"],
  ["method", "Yöntem"],
  ["sample", "Örneklem"],
  ["finding", "Bulgu"],
] as const;

const unique = (values: string[]) => [...new Set(values)].sort((a, b) => a.localeCompare(b, "tr"));

function byline({ authors, year }: { authors: string[]; year: number | null }) {
  const names =
    authors.length > 2 ? `${authors[0]} ve diğerleri` : authors.join(" ve ") || "Yazar bilgisi yok";
  return `${names}, ${year ?? "tarihsiz"}`;
}

/** Konudan yayın arar, listeler ve seçilenleri karşılaştırır. */
export function Literature({ appName }: { appName: string }) {
  // İddialar sekmesinden gelindiyse cümle hazır yazılıdır; arama kendiliğinden başlamaz.
  const [topic, setTopic] = useState(carriedTopic);
  const [turkish, setTurkish] = useState("");
  const [english, setEnglish] = useState("");
  /** Son kaç yıl; 0 ise sınır yok */
  const [years, setYears] = useState(0);
  const [asking, setAsking] = useState<"queries" | "comparison" | null>(null);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<LiteratureResult | null>(null);
  /** Listedeki sonucun arandığı süre */
  const [searchedYears, setSearchedYears] = useState(0);
  const [chosen, setChosen] = useState<string[]>([]);
  const [rows, setRows] = useState<CompareRow[] | null>(null);

  useEffect(clearCarriedTopic, []);

  async function search(limit: number) {
    if (searching) return;
    if (!turkish.trim() && !english.trim()) {
      setError("En az bir dilde arama sözcüğü yazın.");
      return;
    }
    setSearching(true);
    setError(null);
    try {
      const since = limit ? new Date().getFullYear() - limit + 1 : null;
      setResult(await searchLiterature({ topic, turkish, english, since }));
      setSearchedYears(limit);
      setChosen([]);
      setRows(null);
    } catch (reason) {
      setError(messageOf(reason));
    } finally {
      setSearching(false);
    }
  }

  return (
    <div className="layout">
      <Sidebar appName={appName} current="literature" />
      <main className="page wide">
        <h1>Literatür tara</h1>
        <form
          className="form literature-form"
          onSubmit={(event: FormEvent) => {
            event.preventDefault();
            void search(years);
          }}
        >
          <label>
            Araştırma konunuz
            <input
              type="text"
              maxLength={500}
              value={topic}
              placeholder="Örnek: Uyku süresinin öğrencilerin akademik başarısına etkisi"
              onChange={(event) => setTopic(event.target.value)}
            />
          </label>
          <div className="literature-step">
            <button
              type="button"
              className="button"
              disabled={searching || topic.trim().length < 3}
              onClick={() => setAsking("queries")}
            >
              Arama sözcüklerini öner
            </button>
            <span className="muted small">
              İsteğe bağlı. Gemini’ye yalnızca konu cümlesi gider, önce onayınız istenir. Sözcükleri
              kendiniz de yazabilirsiniz.
            </span>
          </div>
          <div className="literature-words">
            <label>
              Türkçe arama sözcükleri
              <input
                type="text"
                maxLength={500}
                value={turkish}
                onChange={(event) => setTurkish(event.target.value)}
              />
            </label>
            <label>
              İngilizce arama sözcükleri
              <input
                type="text"
                maxLength={500}
                value={english}
                onChange={(event) => setEnglish(event.target.value)}
              />
            </label>
            <label>
              Yayın yılı
              <select value={years} onChange={(event) => setYears(Number(event.target.value))}>
                <option value={0}>Hepsi</option>
                <option value={2}>Son 2 yıl</option>
                <option value={5}>Son 5 yıl</option>
                <option value={10}>Son 10 yıl</option>
              </select>
            </label>
          </div>
          <div className="literature-step">
            <button type="submit" className="button primary" disabled={searching}>
              <Search size={18} aria-hidden /> Yayın ara
            </button>
            <span className="muted small">
              Konu cümlesi ve arama sözcükleri OpenAlex’e gönderilir. Belgeleriniz gönderilmez.
            </span>
          </div>
        </form>
        {searching && <SendProgress text="OpenAlex’te yayın aranıyor…" />}
        {error && (
          <p className="notice error" role="alert">
            <CircleAlert size={20} aria-hidden />
            <span>{error}</span>
          </p>
        )}
        {result && !searching && (
          <Results
            // Yeni aramada süzgeçler ve sayfa başa döner.
            key={result.publications.map((item) => item.id).join()}
            result={result}
            years={searchedYears}
            chosen={chosen}
            onChoose={(ids) => {
              setChosen(ids);
              setRows(null);
            }}
            onExtend={() => {
              setYears(0);
              void search(0);
            }}
            onCompare={() => setAsking("comparison")}
          />
        )}
        {rows && <ComparisonTable rows={rows} />}
        {asking === "queries" && (
          <AiDialog
            load={() => previewQueries(topic)}
            send={async (fingerprint) => {
              const words = await suggestQueries(topic, fingerprint);
              setTurkish(words.turkish);
              setEnglish(words.english);
              setError(null);
            }}
            rest="Başka bir şey gönderilmez."
            onClose={() => setAsking(null)}
          />
        )}
        {asking === "comparison" && (
          <AiDialog
            load={() => previewComparison(chosen)}
            send={async (fingerprint) => setRows(await comparePublications(chosen, fingerprint))}
            rest="Belgeleriniz gönderilmez."
            onClose={() => setAsking(null)}
          />
        )}
      </main>
    </div>
  );
}

function Results({
  result,
  years,
  chosen,
  onChoose,
  onExtend,
  onCompare,
}: {
  result: LiteratureResult;
  years: number;
  chosen: string[];
  onChoose: (ids: string[]) => void;
  onExtend: () => void;
  onCompare: () => void;
}) {
  const [order, setOrder] = useState<"relevance" | "citations" | "year">("relevance");
  const [language, setLanguage] = useState("");
  const [type, setType] = useState("");
  const [onlyOpen, setOnlyOpen] = useState(false);
  const [count, setCount] = useState(PAGE_SIZE);
  const heading = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    heading.current?.focus();
  }, []);

  const all = result.publications;
  const shown = all.filter(
    (item) =>
      (!language || languageName(item.language) === language) &&
      (!type || typeName(item.type) === type) &&
      (!onlyOpen || item.open_access),
  );
  if (order === "citations") shown.sort((a, b) => b.citations - a.citations);
  if (order === "year") shown.sort((a, b) => (b.year ?? 0) - (a.year ?? 0));

  return (
    <section aria-labelledby="results-title">
      <h2 id="results-title" ref={heading} tabIndex={-1}>
        {all.length ? `${all.length} yayın bulundu` : "Yayın bulunamadı"}
      </h2>
      {result.failed.length > 0 && (
        <p className="notice">
          Şu arama yanıt vermedi: {result.failed.join(", ")}. Liste öteki aramalardan oluşuyor.
        </p>
      )}
      {years > 0 && all.length < FEW_RESULTS && (
        <div className="notice">
          <span>Son {years} yılda az yayın var.</span>
          <button type="button" className="button small" onClick={onExtend}>
            Bütün yıllarda ara
          </button>
        </div>
      )}
      {!all.length && <p>Daha az veya daha genel sözcüklerle yeniden deneyin.</p>}
      {all.length > 0 && (
        <>
          <p className="muted small">
            {result.merged > 0 && `${result.merged} tekrar birleştirildi. `}
            Her aramanın en ilgili sonuçları alınır; bu liste bütün literatür değildir.
          </p>
          <div className="literature-filters form">
            <label>
              Sırala
              <select
                value={order}
                onChange={(event) => setOrder(event.target.value as typeof order)}
              >
                <option value="relevance">İlgiye göre</option>
                <option value="citations">En çok atıf alan</option>
                <option value="year">En yeni</option>
              </select>
            </label>
            <label>
              Dil
              <select value={language} onChange={(event) => setLanguage(event.target.value)}>
                <option value="">Hepsi</option>
                {unique(all.map((item) => languageName(item.language))).map((name) => (
                  <option key={name}>{name}</option>
                ))}
              </select>
            </label>
            <label>
              Tür
              <select value={type} onChange={(event) => setType(event.target.value)}>
                <option value="">Hepsi</option>
                {unique(all.map((item) => typeName(item.type))).map((name) => (
                  <option key={name}>{name}</option>
                ))}
              </select>
            </label>
            <label className="literature-check">
              <input
                type="checkbox"
                checked={onlyOpen}
                onChange={(event) => setOnlyOpen(event.target.checked)}
              />
              Yalnızca açık erişim
            </label>
          </div>
          <p role="status" className="small">
            {shown.length === all.length
              ? ""
              : shown.length
                ? `${shown.length} yayın süzgeçlere uyuyor.`
                : "Süzgeçlere uyan yayın yok."}
          </p>
          <ul className="literature-list">
            {shown.slice(0, count).map((item) => (
              <Item
                key={item.id}
                item={item}
                checked={chosen.includes(item.id)}
                full={chosen.length >= MAX_COMPARED}
                onCheck={(checked) =>
                  onChoose(
                    checked ? [...chosen, item.id] : chosen.filter((other) => other !== item.id),
                  )
                }
              />
            ))}
          </ul>
          {shown.length > count && (
            <button
              type="button"
              className="button literature-more"
              onClick={() => setCount(count + PAGE_SIZE)}
            >
              {Math.min(PAGE_SIZE, shown.length - count)} yayın daha göster
            </button>
          )}
          <div className="literature-compare">
            <span role="status">
              {chosen.length < 2
                ? `Karşılaştırmak için 2-${MAX_COMPARED} yayın seçin.`
                : `${chosen.length} yayın seçildi.`}
            </span>
            {chosen.length > 0 && (
              <button type="button" className="button small" onClick={() => onChoose([])}>
                Seçimi temizle
              </button>
            )}
            {chosen.length > 1 && (
              <button type="button" className="button primary" onClick={onCompare}>
                Karşılaştır
              </button>
            )}
          </div>
        </>
      )}
    </section>
  );
}

function Item({
  item,
  checked,
  full,
  onCheck,
}: {
  item: Publication;
  checked: boolean;
  /** Seçim sınırına ulaşıldı */
  full: boolean;
  onCheck: (checked: boolean) => void;
}) {
  const titleId = `yayin-${item.id}`;
  return (
    <li className={checked ? "chosen" : undefined}>
      {item.has_abstract && (
        <input
          type="checkbox"
          aria-label={`Karşılaştırmaya ekle: ${item.title}`}
          checked={checked}
          disabled={!checked && full}
          onChange={(event) => onCheck(event.target.checked)}
        />
      )}
      <div>
        <h3 id={titleId}>{item.title}</h3>
        <p>
          {byline(item)}
          {item.venue && ` · ${item.venue}`}
        </p>
        <p className="literature-tags">
          {item.retracted && <span className="rule-status failed">Geri çekilmiş</span>}
          <span className="rule-status">{languageName(item.language)}</span>
          <span className="rule-status">{typeName(item.type)}</span>
          <span className="rule-status">{item.citations.toLocaleString("tr-TR")} atıf</span>
          {!item.has_abstract && (
            <span className="rule-status">Özeti yok, karşılaştırılamaz</span>
          )}
        </p>
        <p className="muted small">
          Bulunduğu arama: {item.found_by.join(", ")}.
          {item.title_words.length > 0 && ` Başlıkta geçen: ${item.title_words.join(", ")}.`}
        </p>
        <div className="actions">
          {item.pdf_url && (
            <a
              className="button small"
              href={item.pdf_url}
              target="_blank"
              rel="noreferrer"
              aria-describedby={titleId}
            >
              <FileText size={16} aria-hidden /> PDF’i aç
            </a>
          )}
          <a
            className="button small"
            href={item.url}
            target="_blank"
            rel="noreferrer"
            aria-describedby={titleId}
          >
            <ExternalLink size={16} aria-hidden /> Yayın sayfasına git
          </a>
        </div>
        <References id={item.id} count={item.reference_count} />
      </div>
    </li>
  );
}

/** Kaynakça yalnızca açılınca istenir. */
function References({ id, count }: { id: string; count: number }) {
  const [found, setFound] = useState<PublicationReferences | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (!count) return <p className="muted small">Kaynakça bilgisi yok.</p>;

  function load() {
    if (found) return;
    setError(null);
    fetchReferences(id).then(setFound, (reason: unknown) => setError(messageOf(reason)));
  }

  return (
    <details className="small" onToggle={(event) => event.currentTarget.open && load()}>
      <summary>Kaynakçası ({count} kaynak)</summary>
      {error ? (
        <p role="alert">{error}</p>
      ) : !found ? (
        <p role="status">Kaynakça alınıyor…</p>
      ) : (
        <>
          <p className="muted">En çok atıf alan {found.publications.length} kaynak:</p>
          <ul>
            {found.publications.map((item) => (
              <li key={item.url}>
                <a href={item.url} target="_blank" rel="noreferrer">
                  {item.title}
                </a>{" "}
                ({byline(item)})
              </li>
            ))}
          </ul>
        </>
      )}
    </details>
  );
}

function ComparisonTable({ rows }: { rows: CompareRow[] }) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    heading.current?.scrollIntoView?.({ block: "start" });
    heading.current?.focus({ preventScroll: true });
  }, []);

  return (
    <section aria-labelledby="table-title" className="literature-table">
      <h2 id="table-title" ref={heading} tabIndex={-1}>
        Karşılaştırma
      </h2>
      <p>
        Yapay zekâ yorumu. Yalnızca özetlere dayanır; kullanmadan önce yayının kendisinden kontrol
        edin.
      </p>
      <table className="comparison rule-comparison">
        <thead>
          <tr>
            <th scope="col">Yayın</th>
            {COLUMNS.map(([key, name]) => (
              <th key={key} scope="col">
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id}>
              <th scope="row">
                <a href={row.url} target="_blank" rel="noreferrer">
                  {byline(row)}
                </a>
                <span className="muted small">{row.title}</span>
              </th>
              {COLUMNS.map(([key, name]) => (
                <td key={key} data-label={name}>
                  <TableCell cell={row.cells && row.cells[key]} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function TableCell({ cell }: { cell: NonNullable<CompareRow["cells"]>["purpose"] | null }) {
  if (!cell) return <span className="muted">Yapay zekâ bu yayını yanıtlamadı</span>;
  if (!cell.text) return <span className="muted">Özette belirtilmemiş</span>;
  return (
    <>
      <p>{cell.text}</p>
      {!cell.supported && (
        <p className="guide-warning small">
          <CircleAlert size={16} aria-hidden />{" "}
          <span>
            {cell.quote ? "Buradaki sayı özette geçmiyor" : "Dayanağı özette bulunamadı"}
          </span>
        </p>
      )}
      {cell.quote && (
        <details className="small">
          <summary>Dayanağı</summary>
          <blockquote>{cell.quote}</blockquote>
        </details>
      )}
    </>
  );
}
