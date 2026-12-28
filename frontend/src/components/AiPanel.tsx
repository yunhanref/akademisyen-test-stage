import { Check, CircleHelp, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import {
  fetchAiPreview,
  fetchAiTasks,
  messageOf,
  previewAiTask,
  sendAiRule,
  sendAiTask,
  type AiTask,
  type AiTaskItem,
  type AiTaskKey,
  type Audit,
  type DocumentDetail,
  type RuleReport,
} from "../api/client";
import { AiDialog } from "./AiDialog";
import { GeneralAuditDialog } from "./GeneralAudit";
import { isAiRule, RuleList, type RuleFocus } from "./InstitutionPanel";

const NAMES: Record<AiTaskKey, { title: string; missing: string }> = {
  abstract: { title: "Özeti incele", missing: "Belgede özet bulunamadı." },
  consistency: {
    title: "Giriş ile sonucu karşılaştır",
    missing: "Bunun için belgede hem giriş hem sonuç bölümü bulunmalı.",
  },
  language: { title: "Akademik dili incele", missing: "Belgede incelenecek bölüm bulunamadı." },
};

const STATUS: Record<AiTaskItem["status"], { label: string; className: string; icon: typeof X }> = {
  good: { label: "sorun yok", className: "passed", icon: Check },
  problem: { label: "sorun", className: "failed", icon: X },
  unclear: { label: "belirsiz", className: "not_checked", icon: CircleHelp },
};

/** Metinde bakılan öğe */
export interface AiFocus {
  key: AiTaskKey;
  section: number;
  index: number;
}

export const isSameFocus = (a: AiFocus | null, b: AiFocus) =>
  a?.key === b.key && a.section === b.section && a.index === b.index;

/** Hazır sorular ve alınmış yanıtlar. `active` değilken sunucuya sorulmaz. */
export function useAiTasks(document: DocumentDetail | null, active: boolean) {
  const [tasks, setTasks] = useState<AiTask[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const id = document?.id;

  // Bölümler değişince sorulabilecek metin de değişir.
  useEffect(() => {
    setError(null);
    if (!active || id === undefined) return;
    let current = true;
    fetchAiTasks(id).then(
      (value) => current && setTasks(value),
      (reason: unknown) => current && setError(messageOf(reason)),
    );
    return () => {
      current = false;
    };
  }, [active, id, document?.sections, document?.title]);

  const replace = (task: AiTask) =>
    setTasks((old) => old && old.map((item) => (item.key === task.key ? task : item)));
  return { tasks, error, replace };
}

export function AiPanel({
  document,
  tasks,
  error,
  focus,
  report,
  reportError,
  ruleFocus,
  onFocus,
  onAnswer,
  onRuleFocus,
  onDocument,
  onAudit,
}: {
  document: DocumentDetail;
  tasks: AiTask[] | null;
  error: string | null;
  focus: AiFocus | null;
  onFocus: (focus: AiFocus, start: number) => void;
  onAnswer: (task: AiTask) => void;
  /** Seçili kurumun raporu; buradan yalnızca yapay zekâ kuralları gösterilir. */
  report: RuleReport | null;
  reportError: string | null;
  ruleFocus: RuleFocus | null;
  onRuleFocus: (focus: RuleFocus) => void;
  onDocument: (document: DocumentDetail) => void;
  onAudit: (audit: Audit) => void;
}) {
  const [asking, setAsking] = useState<{ key: AiTaskKey; section: number } | null>(null);
  const [askingRule, setAskingRule] = useState<number | null>(null);
  /** Genel denetim: pencere açık veya az önce bitti */
  const [general, setGeneral] = useState<"open" | "done" | null>(null);
  const list = useRef<HTMLDivElement>(null);
  const rules = report?.results.filter(isAiRule) ?? [];
  const { id, profile_id: profileId } = document;

  // Metindeki işarete basılınca öğe listede görünür olur.
  useEffect(() => {
    if (focus || ruleFocus) {
      list.current?.querySelector("li.active")?.scrollIntoView({ block: "nearest" });
    }
  }, [focus, ruleFocus]);

  return (
    <div ref={list}>
      <h2 tabIndex={-1}>Yapay zekâ ile incele</h2>
      <p>Siz onaylamadan hiçbir metin gönderilmez.</p>
      <section className="card">
        <h3>Genel denetim</h3>
        <p className="small">
          Aşağıdaki soruları, kurumunuzun yapay zekâ kurallarını ve künye doğrulamayı tek onayla
          çalıştırır.
        </p>
        <button type="button" className="button primary" onClick={() => setGeneral("open")}>
          Genel denetimi başlat
        </button>
        <div role="status">
          {general === "done" && (
            <p className="small">
              Sorular yanıtlandı, sonuçlar aşağıda. Künye sonuçları Kaynaklar sekmesindedir.
            </p>
          )}
        </div>
      </section>
      {error && (
        <p className="notice error" role="alert">
          {error}
        </p>
      )}
      {!tasks && !error && <p role="status">Bölümler hazırlanıyor…</p>}
      {tasks && (
        <ul className="card ai-tasks">
          {tasks.map((task) => (
            <TaskRow
              key={task.key}
              task={task}
              focus={focus?.key === task.key ? focus : null}
              onFocus={onFocus}
              onAsk={(section) => setAsking({ key: task.key, section })}
            />
          ))}
        </ul>
      )}
      <h3>Kurumunuzun kuralları</h3>
      {profileId === null ? (
        <>
          <p className="muted small">
            Kurumunuzun ölçülemeyen bir kuralını yazıp sorabilirsiniz. Önce Kurum sekmesinden bir
            kurum seçin.
          </p>
          <a className="button" href={`#/kurumlar/belge/${id}`}>
            Kurumlara git
          </a>
        </>
      ) : (
        <>
          {reportError && !error && (
            <p className="notice error" role="alert">
              {reportError}
            </p>
          )}
          {!report && !reportError && <p role="status">Kurallar hazırlanıyor…</p>}
          {rules.length > 0 && (
            <RuleList
              results={rules}
              focus={ruleFocus}
              onFocus={onRuleFocus}
              onAsk={setAskingRule}
            />
          )}
          {report && rules.length === 0 && (
            <p className="muted small">
              Seçili kurumda yapay zekânın değerlendireceği kural yok. Ölçülemeyen bir kuralı
              yazıp sorabilirsiniz.
            </p>
          )}
          <a className="button" href={`#/kurumlar/${profileId}/yapay-zeka/belge/${id}`}>
            {rules.length ? "Yeni kural yaz" : "Kural yaz"}
          </a>
        </>
      )}
      {general === "open" && (
        <GeneralAuditDialog
          document={document}
          onAnswer={onAnswer}
          onDocument={onDocument}
          onAudit={onAudit}
          onDone={() => setGeneral("done")}
          onClose={() => setGeneral((old) => (old === "open" ? null : old))}
        />
      )}
      {asking && (
        <AiDialog
          load={() => previewAiTask(id, asking.key, asking.section)}
          send={async (fingerprint) => {
            onAnswer(await sendAiTask(id, asking.key, asking.section, fingerprint));
          }}
          onClose={() => setAsking(null)}
        />
      )}
      {askingRule !== null && (
        <AiDialog
          load={() => fetchAiPreview(id, askingRule)}
          send={async (fingerprint) => onDocument(await sendAiRule(id, askingRule, fingerprint))}
          onClose={() => setAskingRule(null)}
        />
      )}
    </div>
  );
}

function TaskRow({
  task,
  focus,
  onFocus,
  onAsk,
}: {
  task: AiTask;
  focus: AiFocus | null;
  onFocus: (focus: AiFocus, start: number) => void;
  onAsk: (section: number) => void;
}) {
  const [chosen, setChosen] = useState<number | null>(null);
  const { title, missing } = NAMES[task.key];
  const option =
    task.options.find((item) => item.section === (focus?.section ?? chosen)) ?? task.options[0];
  // Metindeki işaretten gelinen bölüm seçili kalır.
  useEffect(() => {
    if (focus) setChosen(focus.section);
  }, [focus]);

  return (
    <li>
      <h3>{title}</h3>
      <p className="muted small">{task.question}</p>
      {!option && <p className="small">{missing}</p>}
      {option && (
        <div className="ai-ask">
          {task.options.length > 1 && (
            <select
              aria-label={`${title}: bölüm`}
              value={option.section}
              onChange={(event) => setChosen(Number(event.target.value))}
            >
              {task.options.map((item) => (
                <option key={item.section} value={item.section}>
                  {item.label}
                  {item.items ? " (incelendi)" : ""}
                </option>
              ))}
            </select>
          )}
          {!option.items && (
            <button
              type="button"
              className="button small"
              aria-label={`İncele: ${title}`}
              onClick={() => onAsk(option.section)}
            >
              İncele
            </button>
          )}
        </div>
      )}
      {option?.items && (
        <>
          {option.items.length === 0 && <p>Yapay zekâ bu bölümde bir sorun bulmadı.</p>}
          <ul className="ai-items">
            {option.items.map((item, index) => {
              const place: AiFocus = { key: task.key, section: option.section, index };
              const { label, className, icon: Icon } = STATUS[item.status];
              return (
                <li key={index} className={isSameFocus(focus, place) ? "active" : undefined}>
                  <Icon className={className} size={18} aria-label={label} />
                  <div>
                    <p>
                      <strong>{item.title}:</strong> {item.note}
                    </p>
                    {item.place && !isSameFocus(focus, place) && (
                      <button
                        type="button"
                        className="button small"
                        aria-label={`Metinde göster: ${item.title}, ${item.note}`}
                        onClick={() => onFocus(place, item.place!.start)}
                      >
                        Metinde göster
                      </button>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
          <p className="muted small">Yapay zekâ yorumu yanlış olabilir, metinden kontrol edin.</p>
        </>
      )}
    </li>
  );
}
