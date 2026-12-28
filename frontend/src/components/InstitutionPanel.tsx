import { Check, Minus, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import {
  fetchAiPreview,
  fetchRuleReport,
  messageOf,
  sendAiRule,
  type DocumentDetail,
  type RuleReport,
  type RuleResult,
  type RuleStatus,
} from "../api/client";
import { AiDialog } from "./AiDialog";
import { SEVERITY_LABELS } from "./AuditPanel";
import { ProfileSelect, useProfiles } from "./ProfileSelect";

export const RULE_STATUS_LABELS: Record<RuleStatus, string> = {
  failed: "uymuyor",
  not_checked: "denetlenemedi",
  passed: "uyuyor",
};

const ICONS = { failed: X, not_checked: Minus, passed: Check };
const STATUSES: RuleStatus[] = ["failed", "not_checked", "passed"];
const MAX_DETAILS = 3;

/** Metinde gösterilen kural ve o an bakılan yeri */
export interface RuleFocus {
  ruleId: number;
  places: RuleResult["places"];
  index: number;
}

export function RuleCounts({ report }: { report: RuleReport }) {
  return (
    <p className="rule-counts">
      {STATUSES.filter((status) => report[status] > 0).map((status) => (
        <span key={status} className={`rule-status ${status}`}>
          {report[status]} {RULE_STATUS_LABELS[status]}
        </span>
      ))}
    </p>
  );
}

/** Sorunun ayrıntıları; ileti zaten aynısını söylüyorsa gösterilmez. */
export function RuleDetails({ result }: { result: RuleResult }) {
  const { details, message } = result;
  if (!details.length || (details.length === 1 && message.includes(details[0]!))) return null;
  const rest = details.length - MAX_DETAILS;
  return (
    <ul className="rule-details">
      {details.slice(0, MAX_DETAILS).map((item, index) => (
        <li key={index}>{item}</li>
      ))}
      {rest > 0 && <li>ve {rest} tane daha</li>}
    </ul>
  );
}

/** Belgenin seçili kuruma göre raporu. `active` değilken sunucuya sorulmaz. */
export function useRuleReport(document: DocumentDetail | null, active: boolean) {
  const [report, setReport] = useState<RuleReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const id = document?.id;
  const profileId = document?.profile_id ?? null;

  // Bölümler veya belgenin adı değişince sonuç da değişebilir.
  useEffect(() => {
    setError(null);
    if (!active || id === undefined || profileId === null) return;
    let current = true;
    fetchRuleReport(id, profileId).then(
      (value) => current && setReport(value),
      (reason: unknown) => current && setError(messageOf(reason)),
    );
    return () => {
      current = false;
    };
  }, [active, id, profileId, document?.sections, document?.title]);

  return { report: report?.profile_id === profileId ? report : null, error };
}

export function InstitutionPanel({
  document,
  report: shown,
  error,
  busy,
  focus,
  onChoose,
  onFocus,
  onDocument,
  onError,
}: {
  document: DocumentDetail;
  report: RuleReport | null;
  error: string | null;
  busy: boolean;
  focus: RuleFocus | null;
  onChoose: (profileId: number | null) => void;
  onFocus: (focus: RuleFocus) => void;
  /** Yapay zekâ sonucu yazılmış belge */
  onDocument: (document: DocumentDetail) => void;
  onError: (message: string) => void;
}) {
  const source = useProfiles();
  const { id, profile_id: profileId } = document;
  const [asking, setAsking] = useState<number | null>(null);
  const results = useRef<HTMLDivElement>(null);

  // Metindeki işarete basılınca kural listede görünür olur.
  const focusedRule = focus?.ruleId;
  useEffect(() => {
    if (focusedRule === undefined) return;
    results.current?.querySelector("li.active")?.scrollIntoView({ block: "nearest" });
  }, [focusedRule]);

  const problem = error ?? source.error;

  return (
    <>
      <h2 tabIndex={-1}>Kurum kuralları</h2>
      <ProfileSelect
        label="Belge hangi kuruma göre denetlensin?"
        value={profileId}
        empty="Kurum seçilmedi"
        disabled={busy}
        source={source}
        onChange={onChoose}
        onError={onError}
      />
      {problem && (
        <p className="notice error" role="alert">
          {problem}
        </p>
      )}
      {profileId === null ? (
        <>
          <p>
            Kurumunuzu seçince belge o kurumun yazım kılavuzuna göre denetlenir. Kurumunuz listede
            yoksa kurallarını kendiniz ekleyebilirsiniz.
          </p>
          <a className="button" href={`#/kurumlar/belge/${id}`}>
            Kurum ekle
          </a>
        </>
      ) : (
        <>
          {!shown && !error && <p role="status">Kurallar denetleniyor…</p>}
          {shown && (
            <div ref={results}>
              {shown.results.length ? (
                <RuleCounts report={shown} />
              ) : (
                <p>Bu kurumda kullanılan kural yok. “Kuralları düzenle” ile kural ekleyin.</p>
              )}
              {STATUSES.map((status) => (
                <ResultGroup
                  key={status}
                  status={status}
                  results={shown.results.filter((item) => item.status === status)}
                  focus={focus}
                  onFocus={onFocus}
                  onAsk={setAsking}
                />
              ))}
            </div>
          )}
          <div className="actions institution-actions">
            <a className="button" href={`#/belge/${id}/karsilastir`}>
              Başka kurumla karşılaştır
            </a>
            <a className="button" href={`#/kurumlar/${profileId}/belge/${id}`}>
              Kuralları düzenle
            </a>
          </div>
          <p className="muted small">
            {shown?.results.some((item) => item.method === "ai_interpretation" && !item.needs_ai)
              ? "“Yapay zekâ yorumu” yazan sonuçlar yanlış olabilir, metinden kontrol edin. Ötekiler belge üzerinde ölçülerek bulundu."
              : "Sonuçlar belge üzerinde ölçülerek bulundu. Yapay zekâ kullanılmadı."}
          </p>
          {asking !== null && (
            <AiDialog
              load={() => fetchAiPreview(id, asking)}
              send={async (fingerprint) => onDocument(await sendAiRule(id, asking, fingerprint))}
              onClose={() => setAsking(null)}
            />
          )}
        </>
      )}
    </>
  );
}

/** Yapay zekânın değerlendirdiği kural; henüz sorulmamış olabilir. */
export const isAiRule = (item: RuleResult) => item.method === "ai_interpretation";

const SEVERITY_ORDER = { high: 0, medium: 1, low: 2, info: 3 };

function ResultGroup({
  status,
  results,
  focus,
  onFocus,
  onAsk,
}: {
  status: RuleStatus;
  results: RuleResult[];
  focus: RuleFocus | null;
  onFocus: (focus: RuleFocus) => void;
  onAsk: (ruleId: number) => void;
}) {
  if (!results.length) return null;
  const list = <RuleList results={results} focus={focus} onFocus={onFocus} onAsk={onAsk} />;
  if (status === "failed") return list;
  return (
    <details className="rule-group" open={status === "not_checked"}>
      <summary>
        {results.length} kural {RULE_STATUS_LABELS[status]}
      </summary>
      {list}
    </details>
  );
}

/** Kural sonuçları, önemli olan önce. */
export function RuleList({
  results,
  focus,
  onFocus,
  onAsk,
}: {
  results: RuleResult[];
  focus: RuleFocus | null;
  onFocus: (focus: RuleFocus) => void;
  onAsk: (ruleId: number) => void;
}) {
  const ordered = [...results].sort((a, b) => SEVERITY_ORDER[a.severity] - SEVERITY_ORDER[b.severity]);
  return (
    <ul className="card rule-results">
      {ordered.map((item) => {
        const { status } = item;
        const Icon = ICONS[status];
        const active = focus?.ruleId === item.rule_id ? focus : null;
        const byAi = item.method === "ai_interpretation" && !item.needs_ai;
        const next = active ? (active.index + 1) % item.places.length : 0;
        return (
          <li key={item.rule_id} className={active ? "active" : undefined}>
            <Icon className={status} size={20} aria-hidden />
            <div>
              <p>{status === "failed" ? item.message : item.description}</p>
              {(status === "not_checked" || (byAi && status === "passed")) && (
                <p className="muted small">{item.message}</p>
              )}
              {byAi && status === "failed" && <p className="muted small">{item.description}</p>}
              {status === "failed" && <RuleDetails result={item} />}
              <p className="muted small">
                {status === "failed" && item.severity === "high" && (
                  <span className="severity high">{SEVERITY_LABELS.high} · </span>
                )}
                {byAi && "Yapay zekâ yorumu · "}
                {item.source_clause ? `Dayanak: ${item.source_clause}` : "Dayanak yazılmamış"}
              </p>
              {item.needs_ai && (
                <button
                  type="button"
                  className="button small"
                  aria-label={`Yapay zekâya sor: ${item.description}`}
                  onClick={() => onAsk(item.rule_id!)}
                >
                  Yapay zekâya sor
                </button>
              )}
              {status === "failed" && item.places.length > 0 && (
                <div className="place-steps">
                  {(!active || item.places.length > 1) && (
                    <button
                      type="button"
                      className="button small"
                      aria-label={`${active ? "Sonraki yer" : "Metinde göster"}: ${item.message}`}
                      onClick={() =>
                        onFocus({ ruleId: item.rule_id!, places: item.places, index: next })
                      }
                    >
                      {active ? "Sonraki yer" : "Metinde göster"}
                    </button>
                  )}
                  {active && (
                    <span className="muted small" role="status">
                      {active.index + 1} / {item.places.length}
                    </span>
                  )}
                </div>
              )}
            </div>
          </li>
        );
      })}
    </ul>
  );
}
