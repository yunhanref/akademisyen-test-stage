import { ChevronRight } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import {
  fetchOverview,
  messageOf,
  type Check,
  type CheckKey,
  type DocumentDetail,
  type Finding,
  type Overview,
  type OverviewFinding,
  type Undecided,
} from "../api/client";
import { sectionAt } from "../text";
import { findingKey, Severity, SEVERITY_LABELS } from "./AuditPanel";
import { LEVELS } from "./UsagePanel";

export const CHECK_NAMES: Record<CheckKey, string> = {
  headings: "Başlık düzeni",
  citations: "Kaynakça ve atıf",
  references: "Künye doğrulama",
  rules: "Kurum kuralları",
  ai: "Yapay zekâ incelemesi",
  claims: "İddialar",
};

export const SEVERITIES: Finding["severity"][] = ["high", "medium", "low", "info"];

/** Panelde seçilen süzgeç; boş alan hepsini gösterir. */
export interface FindingFilter {
  check: CheckKey | null;
  severity: Finding["severity"] | null;
}
export const NO_FILTER: FindingFilter = { check: null, severity: null };

export const applyFilter = (findings: OverviewFinding[], { check, severity }: FindingFilter) =>
  findings.filter(
    (item) => (!check || item.check === check) && (!severity || item.severity === severity),
  );

const COLORS: Record<Check["status"], string> = {
  done: "source-active",
  running: "claim-uncited",
  partial: "claim-uncited",
  not_run: "source-unchecked",
  unavailable: "source-unchecked",
};

export function checkLabel({ status, done, total }: Check) {
  if (status === "done") return "Bitti";
  if (status === "not_run") return "Yapılmadı";
  if (status === "unavailable") return "Yapılamıyor";
  return total ? `${done} / ${total}` : "Yarıda";
}

/** Bütün denetimlerin sonuçları. `active` değilken sorulmaz. */
export function useOverview(document: DocumentDetail | null, active: boolean) {
  const [overview, setOverview] = useState<Overview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const id = document?.id;

  // Belge düzeltilince, kurum değişince ve künye doğrulama bitince sonuçlar da değişir.
  useEffect(() => {
    setError(null);
    if (!active || id === undefined) return;
    let current = true;
    fetchOverview(id).then(
      (value) => current && setOverview(value),
      (reason: unknown) => current && setError(messageOf(reason)),
    );
    return () => {
      current = false;
    };
  }, [
    active,
    id,
    version,
    document?.sections,
    document?.title,
    document?.profile_id,
    document?.audit.verification?.status,
  ]);

  const reload = useCallback(() => setVersion((old) => old + 1), []);
  return { overview, error, reload };
}

/** Belge paneli: ne yapılmalı, hangi denetim ne durumda, bütün bulgular */
export function OverviewPanel({
  document,
  overview,
  error,
  filter,
  textOf,
  onFilter,
  onSelect,
  onRun,
  onTab,
  onFindBibliography,
}: {
  document: DocumentDetail;
  overview: Overview | null;
  error: string | null;
  filter: FindingFilter;
  textOf: (range: { start: number; end: number }) => string;
  onFilter: (filter: FindingFilter) => void;
  onSelect: (finding: OverviewFinding) => void;
  /** Eksik denetimlerin onay penceresini açar */
  onRun: () => void;
  onTab: (tab: "institution" | "usage") => void;
  onFindBibliography: () => void;
}) {
  if (!overview) {
    return (
      <>
        <h2 tabIndex={-1}>Bulgular</h2>
        {error ? (
          <p className="notice error" role="alert">
            {error}
          </p>
        ) : (
          <p role="status">Sonuçlar toplanıyor…</p>
        )}
      </>
    );
  }

  const { findings, undecided, usage } = overview;
  const { verification } = document.audit;
  // Doğrulama sürerken ilerleme belgeyle birlikte yenilenir.
  const checks = overview.checks.map((item) =>
    item.key === "references" && verification?.status === "running"
      ? { ...item, status: "running" as const, done: verification.done, total: verification.total }
      : item,
  );
  const high = findings.filter((item) => item.severity === "high").length;
  const finished = checks.filter((item) => item.status === "done").length;
  // Kurum seçmek onay penceresinde yapılamaz; o satırın kendi düğmesi vardır.
  const missing = checks.some(
    ({ key, status }) =>
      status === "partial" || (status === "not_run" && key !== "rules"),
  );
  const visible = applyFilter(findings, filter);
  const chosen = checks.find((item) => item.key === filter.check);
  const levels = (["high", "medium"] as const).flatMap((level) => {
    const names = usage.sections.filter((item) => item.level === level).map((item) => item.heading);
    return names.length ? [{ level, names }] : [];
  });
  const measured = usage.sections.some((item) => item.level !== null);

  return (
    <>
      <h2 tabIndex={-1}>
        {high
          ? `Önce ${high} önemli bulguyu inceleyin`
          : findings.length
            ? `${findings.length} bulgu`
            : "Bulgu yok"}
      </h2>
      <p className="muted">
        {high > 0 && `Toplam ${findings.length} bulgu var. `}
        {checks.length} denetimden {finished} tanesi bitti.
      </p>
      {error && (
        <p className="notice error" role="alert">
          {error}
        </p>
      )}
      <div className="actions">
        {missing && (
          <button type="button" className="button primary" onClick={onRun}>
            Eksik denetimleri çalıştır
          </button>
        )}
        <a className="button" href={`#/belge/${document.id}/rapor`}>
          Raporu aç
        </a>
      </div>
      <h3>Denetimler</h3>
      <ul className="card card-list" aria-label="Denetimler">
        {checks.map((item) => {
          const count = findings.filter((finding) => finding.check === item.key).length;
          return (
            <li key={item.key}>
              <button
                type="button"
                aria-pressed={filter.check === item.key}
                onClick={() =>
                  onFilter({ check: filter.check === item.key ? null : item.key, severity: null })
                }
              >
                <span>
                  {CHECK_NAMES[item.key]}
                  {(count > 0 || item.status === "done") && (
                    <small className="muted"> {count ? `${count} bulgu` : "bulgu yok"}</small>
                  )}
                </span>
                <span className={`state ${COLORS[item.status]}`}>{checkLabel(item)}</span>
              </button>
            </li>
          );
        })}
      </ul>
      {/* Kaynakçasız belgede atıflar hiç denetlenmez; çözümü süzgeç seçilmeden de görünür. */}
      {document.audit.references.length === 0 && (
        <section className="card">
          <h3>Kaynakça denetlenemedi</h3>
          {document.audit.has_bibliography ? (
            <p>
              Kaynakça bölümünde kayıt bulunamadı. Bölümün doğru yerde başladığını kontrol edin.
            </p>
          ) : (
            <>
              <p>
                Kaynakça bölümü bulunamadığı için atıflar karşılaştırılamadı. Belgede varsa
                başlığını gösterin.
              </p>
              <button type="button" className="button" onClick={onFindBibliography}>
                Kaynakça başlığını göster
              </button>
            </>
          )}
        </section>
      )}
      {document.profile_id === null && (
        <section className="card">
          <h3>Kurum seçilmedi</h3>
          <p>Belgenin kurumunuzun yazım kurallarına uyup uymadığını görmek için kurumu seçin.</p>
          <button type="button" className="button" onClick={() => onTab("institution")}>
            Kurum seç
          </button>
        </section>
      )}

      <h3 aria-live="polite">
        {chosen ? CHECK_NAMES[chosen.key] : "Bütün bulgular"} ({visible.length})
      </h3>
      {findings.length > 0 && (
        <div className="claim-filters" role="group" aria-label="Önem derecesi">
          {([null, ...SEVERITIES] as const).map((severity) => {
            const count = applyFilter(findings, { ...filter, severity }).length;
            if (severity && !count) return null;
            return (
              <button
                key={severity ?? "all"}
                type="button"
                className="button small"
                aria-pressed={filter.severity === severity}
                onClick={() => onFilter({ ...filter, severity })}
              >
                {severity ? SEVERITY_LABELS[severity] : "Hepsi"} {count}
              </button>
            );
          })}
        </div>
      )}
      {chosen?.note && <p className="small">{chosen.note}</p>}
      {visible.length > 0 ? (
        <ul className="card-list findings">
          {visible.map((item) => {
            const place = item.start === null ? null : sectionAt(document.sections, item.start);
            return (
              <li key={findingKey(item)}>
                <button type="button" className={item.severity} onClick={() => onSelect(item)}>
                  <span>
                    <Severity value={item.severity} /> {item.message}
                    <small className="muted">
                      {[
                        CHECK_NAMES[item.check],
                        place,
                        item.method === "ai_interpretation" && "Yapay zekâ yorumu",
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                    </small>
                  </span>
                  <ChevronRight size={18} aria-hidden />
                </button>
              </li>
            );
          })}
        </ul>
      ) : (
        <p>
          {chosen && chosen.status !== "done"
            ? "Bu denetim tamamlanmadığı için sonuç yok."
            : "Yapılan denetimlerde uyuşmazlık veya eksik görülmedi."}
        </p>
      )}
      <UndecidedList items={undecided.filter((item) => !chosen || item.check === chosen.key)} textOf={textOf} />

      {usage.supported && measured && (
        <section className="card">
          <h3>Yazım biçimi</h3>
          {levels.length ? (
            levels.map(({ level, names }) => (
              <p key={level}>
                {LEVELS[level].name}: {names.join(", ")}
              </p>
            ))
          ) : (
            <p>Ölçülen bölümlerin hepsi: {LEVELS.low.name.toLocaleLowerCase("tr")}</p>
          )}
          <p className="muted small">
            Yapay zekâ metnine benzerliğin deneysel tahminidir, kanıt değildir. Bulgu sayılmaz.
          </p>
          <button type="button" className="button small" onClick={() => onTab("usage")}>
            Ayrıntıları gör
          </button>
        </section>
      )}
    </>
  );
}

function UndecidedList({
  items,
  textOf,
}: {
  items: Undecided[];
  textOf: (range: { start: number; end: number }) => string;
}) {
  if (!items.length) return null;
  return (
    <details className="undecided">
      <summary>Karar verilemeyen {items.length} sonuç</summary>
      <p className="muted small">Bunlar hata sayılmaz, kendiniz kontrol edin.</p>
      <ul>
        {items.map((item, index) => (
          <li key={index}>
            {item.message}
            {item.check !== "references" && item.start !== null && item.end !== null && (
              <small className="muted"> “{shorten(textOf({ start: item.start, end: item.end }))}”</small>
            )}
          </li>
        ))}
      </ul>
    </details>
  );
}

const MAX_EXCERPT = 180;

export function shorten(text: string) {
  const line = text.replace(/\s+/g, " ").trim();
  return line.length > MAX_EXCERPT ? `${line.slice(0, MAX_EXCERPT).trimEnd()}…` : line;
}
