import { ArrowLeft, ChevronRight, TriangleAlert } from "lucide-react";
import type { Audit, Finding, Reference, VerificationStatus } from "../api/client";

export const SEVERITY_LABELS: Record<Finding["severity"], string> = {
  high: "Önemli",
  medium: "Orta",
  low: "Düşük",
  info: "Bilgi",
};

const STATUS_LABELS: Record<VerificationStatus, string> = {
  verified: "Künye uyuşuyor",
  mismatch: "Bilgiler farklı",
  not_found: "Bulunamadı",
  unchecked: "Kontrol edilmedi",
};

/** Kaynağın metindeki ve listedeki rengi. Künyesi farklı olan kaynak da bulunmuş sayılır. */
export function sourceColor({ status, verification }: Reference) {
  if (verification.retracted) return "source-retracted";
  if (status === "not_found") return "source-missing";
  return status === "unchecked" ? "source-unchecked" : "source-active";
}

/** `finished`: doğrulama yapıldı; kontrol edilmemiş kaynak artık "edilemedi" demektir. */
export function sourceLabel({ status, verification }: Reference, finished: boolean) {
  if (verification.retracted) return "Geri çekilmiş";
  return finished && status === "unchecked" ? "Kontrol edilemedi" : STATUS_LABELS[status];
}

/** Kurum kuralları "Kurum" sekmesinde ayrıca gösterilir. */
export const isRuleFinding = (item: Finding) => item.code.startsWith("rule_");

/** Bulgu numarası yeniden denetimde değişir; seçim bu anahtarla korunur. */
export const findingKey = (item: Finding) => `${item.code}:${item.start}:${item.message}`;

function Severity({ value }: { value: Finding["severity"] }) {
  return <span className={`severity ${value}`}>{SEVERITY_LABELS[value]}</span>;
}

const SEVERITIES: Finding["severity"][] = ["high", "medium", "low", "info"];

/** Listede ve "Sonraki bulgu"da kullanılan sıra: önce önemliler, sonra metindeki yer. */
export const byImportance = (findings: Finding[]) =>
  SEVERITIES.flatMap((severity) => findings.filter((item) => item.severity === severity));

export function FindingList({
  audit,
  onSelect,
  onFindBibliography,
}: {
  audit: Audit;
  onSelect: (finding: Finding) => void;
  onFindBibliography: () => void;
}) {
  const { findings, references, citations } = audit;

  const missing = audit.has_bibliography ? (
    <p>Kaynakça bölümünde kayıt bulunamadı. Bölümün doğru yerde başladığını kontrol edin.</p>
  ) : (
    <>
      <p>
        Kaynakça bölümü bulunamadığı için atıflar karşılaştırılamadı. Belgede varsa başlığını
        gösterin.
      </p>
      <button type="button" className="button primary" onClick={onFindBibliography}>
        Kaynakça başlığını göster
      </button>
    </>
  );

  return (
    <>
      <h2 tabIndex={-1}>
        {findings.length
          ? `${findings.length} bulgu`
          : references.length
            ? "Bulgu yok"
            : "Kaynakça denetlenemedi"}
      </h2>
      {references.length ? (
        <p className="muted">
          Bölüm başlıkları, {citations.length} atıf ve {references.length} kaynak incelendi.
          {!findings.length && " Uyuşmazlık veya eksik bilgi görülmedi."}
        </p>
      ) : findings.length ? (
        <section className="card">
          <h3>Kaynakça denetlenemedi</h3>
          {missing}
        </section>
      ) : (
        missing
      )}
      {SEVERITIES.map((severity) => {
        const group = findings.filter((item) => item.severity === severity);
        if (!group.length) return null;
        return (
          <section key={severity} className="finding-group" aria-label={SEVERITY_LABELS[severity]}>
            <h3>
              <Severity value={severity} /> <span className="muted">{group.length}</span>
            </h3>
            <ul className="card card-list findings">
              {group.map((item) => (
                <li key={findingKey(item)}>
                  <button type="button" onClick={() => onSelect(item)}>
                    <span>{item.message}</span>
                    <ChevronRight size={18} aria-hidden />
                  </button>
                </li>
              ))}
            </ul>
          </section>
        );
      })}
    </>
  );
}

export function SourcesPanel({
  audit,
  busy,
  textOf,
  onVerify,
  onReference,
}: {
  audit: Audit;
  busy: boolean;
  textOf: (reference: Reference) => string;
  onVerify: () => void;
  onReference: (reference: Reference) => void;
}) {
  const run = audit.verification;
  const running = run?.status === "running";
  const finished = !!run && !running;
  const unchecked = audit.references.filter((item) => item.status === "unchecked").length;

  if (!audit.references.length) {
    return (
      <>
        <h2 tabIndex={-1}>Kaynaklar</h2>
        <p>Kaynakça kaydı bulunamadığı için doğrulanacak kaynak yok.</p>
      </>
    );
  }

  const action = (
    <section className="card">
      {running ? (
        <>
          <p role="status">Künyeler doğrulanıyor…</p>
          <progress
            value={run.done}
            max={Math.max(run.total, 1)}
            aria-label={`${run.total} künyeden ${run.done} tanesi incelendi`}
          />
          <p className="muted">
            {run.done} / {run.total}. Bu sırada belgeyi inceleyebilirsiniz.
          </p>
        </>
      ) : (
        <>
          {run?.error && (
            <p className="notice error" role="alert">
              {run.error}
            </p>
          )}
          {finished && !run.error && unchecked > 0 && (
            <p className="notice">
              <TriangleAlert size={20} aria-hidden />
              <span>
                {unchecked} kaynak kontrol edilemedi. Bu, kaynakların hatalı olduğu anlamına
                gelmez.
              </span>
            </p>
          )}
          {!finished && <p>Kaynakların gerçekten var olup olmadığını ve künyelerini kontrol edin.</p>}
          <button
            type="button"
            className={finished ? "button" : "button primary"}
            disabled={busy}
            onClick={onVerify}
          >
            {!finished
              ? "Künyeleri doğrula"
              : unchecked
                ? "Kontrol edilemeyenleri yeniden dene"
                : "Yeniden doğrula"}
          </button>
          <p className="muted small">
            Yalnızca kaynakça bilgileri Crossref, OpenAlex ve doi.org’a gönderilir. Belgenin metni
            gönderilmez.
          </p>
        </>
      )}
    </section>
  );

  return (
    <>
      <h2 tabIndex={-1}>{audit.references.length} kaynak</h2>
      {!finished && action}
      <ul className="card card-list reference-states">
        {audit.references.map((item) => {
          const failed = finished && item.status === "unchecked";
          return (
            <li key={item.id}>
              <button
                type="button"
                id={`kaynak-${item.start}`}
                onClick={() => onReference(item)}
              >
                <span className={`state ${sourceColor(item)}`}>{sourceLabel(item, finished)}</span>
                <span className="excerpt">{textOf(item)}</span>
                {failed && item.verification.note && <small>{item.verification.note}</small>}
              </button>
            </li>
          );
        })}
      </ul>
      {finished && action}
    </>
  );
}

export function FindingPanel({
  finding,
  reference,
  position,
  total,
  onBack,
  onNext,
  onEditHeading,
}: {
  finding: Finding;
  /** Bulgu bir kaynakça kaydındaysa o kayıt */
  reference: Reference | undefined;
  position: number;
  total: number;
  onBack: () => void;
  onNext: () => void;
  onEditHeading: () => void;
}) {
  const { evidence } = finding;
  const fromSource = finding.method === "data_source";
  // Eksik bilgi doğrulama sırasında bulunduysa burada gösterilir, belgeye eklenmez.
  const additions = reference?.verification.additions ?? [];
  const retracted = finding.code === "reference_retracted";
  const url = retracted ? (evidence.retraction_notice ?? evidence.url) : evidence.url;

  return (
    <>
      <button type="button" className="back" onClick={onBack}>
        <ArrowLeft size={18} aria-hidden /> Bütün bulgular
      </button>
      <p className="finding-meta">
        <Severity value={finding.severity} />
        <span className="muted">
          {position} / {total}
        </span>
      </p>
      <h2 tabIndex={-1}>{finding.message}</h2>

      <section className="card">
        <h3>Dayanak</h3>
        {evidence.scope && <p>{evidence.scope}</p>}
        {finding.code === "reference_retracted" ? (
          <p>{evidence.source} bu yayını geri çekilmiş olarak gösteriyor.</p>
        ) : (
          evidence.note && <p>{evidence.note}</p>
        )}
        {evidence.records && (
          <>
            <p>Kaynakçadaki ilgili kayıtlar:</p>
            <ul>
              {evidence.records.map((record, index) => (
                <li key={index}>{record}</li>
              ))}
            </ul>
          </>
        )}
        {!!evidence.differences?.length && (
          <table className="comparison">
            <thead>
              <tr>
                <th scope="col">Bilgi</th>
                <th scope="col">Belgede</th>
                <th scope="col">{evidence.source}</th>
              </tr>
            </thead>
            <tbody>
              {evidence.differences.map((item) => (
                <tr key={item.field}>
                  <th scope="row">{item.label}</th>
                  <td>{item.document}</td>
                  <td>{item.source}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {finding.code === "reference_incomplete" &&
          (additions.length > 0 ? (
            <>
              <p>{reference?.verification.source} kaydında bulunan bilgiler:</p>
              <ul>
                {additions.map((item) => (
                  <li key={item.field}>
                    {item.label}: {item.source}
                  </li>
                ))}
              </ul>
            </>
          ) : (
            <p>
              Kaydın kendisinde bu bilgi görülmedi.
              {!reference?.verification.note && " Künyeleri doğrularsanız eksik bilgi bulunabilir."}
            </p>
          ))}
        {finding.code === "reference_not_parsed" && <p>Kaydın düzeni bilinen stillere uymuyor.</p>}
        {url && (
          <p>
            <a href={url} target="_blank" rel="noreferrer">
              {retracted && evidence.retraction_notice ? "Geri çekme duyurusunu aç" : "Yayının sayfasını aç"}
            </a>
          </p>
        )}
        <p className="muted small">
          {fromSource
            ? `${evidence.source ?? "Crossref, OpenAlex ve doi.org"} sorgusuyla bulundu.`
            : "Belgenin kendi içinde karşılaştırılmasıyla bulundu."}{" "}
          Yapay zekâ kullanılmadı.
        </p>
      </section>
      {finding.suggestion && (
        <section className="card">
          <h3>Ne yapmalı?</h3>
          <p>{finding.suggestion}</p>
        </section>
      )}
      {finding.code.startsWith("heading_") && (
        <section className="card">
          <h3>Uygulama yanlış mı okudu?</h3>
          <p>Bu satır başlık değilse veya eksik başlık metinde varsa okumayı düzeltin.</p>
          <button type="button" className="button" onClick={onEditHeading}>
            Bölümleri düzenle
          </button>
        </section>
      )}
      {total > 1 && (
        <button type="button" className="button primary next" onClick={onNext}>
          Sonraki bulgu
        </button>
      )}
    </>
  );
}
