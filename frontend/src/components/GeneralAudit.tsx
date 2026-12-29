import { useEffect, useRef, useState } from "react";
import {
  fetchClaimSources,
  messageOf,
  previewClaims,
  previewGeneral,
  sendAiRule,
  sendAiTask,
  sendClaimRequest,
  startVerification,
  type AiTask,
  type Audit,
  type ClaimRequest,
  type DocumentDetail,
  type GeneralItem,
} from "../api/client";
import { SendDialog, type Progress } from "./SendDialog";

const CLAIM_QUESTIONS = {
  compare: "Kaynağın özeti cümleyi destekliyor mu?",
  uncited: "Atıf gerektiren ama atfı olmayan iddia var mı?",
};

/** Hazır soru, kurum kuralı veya iddia denetimi */
type Request = GeneralItem | ClaimRequest;
const questionOf = (item: Request) =>
  "kind" in item ? CLAIM_QUESTIONS[item.kind] : item.question;

/** Yapılmamış bütün denetimleri tek onayla sırayla çalıştırır. */
export function GeneralAuditDialog({
  document,
  onAnswer,
  onDocument,
  onAudit,
  onDone,
  onClose,
}: {
  document: DocumentDetail;
  onAnswer: (task: AiTask) => void;
  onDocument: (document: DocumentDetail) => void;
  onAudit: (audit: Audit) => void;
  onDone: () => void;
  onClose: () => void;
}) {
  const [items, setItems] = useState<Request[] | null>(null);
  const [configured, setConfigured] = useState(false);
  /** Özeti henüz alınmamış kaynağa dayanan iddialar ve özetlerin alınma durumu */
  const [unread, setUnread] = useState(0);
  const [reading, setReading] = useState<"busy" | "tried" | null>(null);
  // Gönderim sürerken belge yenilenir; pencerede yazan sayı değişmemeli.
  const [references, setReferences] = useState(() =>
    document.audit.verification ? 0 : document.audit.references.length,
  );
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState<string | null>(null);
  const [progress, setProgress] = useState<Progress>();
  const stopped = useRef(false);

  useEffect(() => {
    let current = true;
    Promise.all([previewGeneral(document.id), previewClaims(document.id)]).then(
      ([general, claims]) => {
        if (!current) return;
        setItems([...general.items, ...claims.items]);
        setConfigured(general.configured);
        setUnread(claims.unchecked);
      },
      (reason: unknown) => current && setError(messageOf(reason)),
    );
    return () => {
      current = false;
    };
  }, []);

  /** Karşılaştırılacak özetleri alır; gidecek metinler ancak o zaman belli olur. */
  async function readSources() {
    setReading("busy");
    setError(null);
    try {
      await fetchClaimSources(document.id);
      const claims = await previewClaims(document.id);
      setItems((old) => [...(old ?? []).filter((item) => !("kind" in item)), ...claims.items]);
      setUnread(claims.unchecked);
      setReading("tried");
    } catch (reason) {
      setError(messageOf(reason));
      setReading(null);
    }
  }

  async function send() {
    const total = items!.length;
    let left = items!;
    stopped.current = false;
    setError(null);
    setProgress(total ? { done: 0, total } : undefined);
    try {
      if (references) {
        setSending("Künye doğrulama başlatılıyor…");
        onAudit(await startVerification(document.id));
        setReferences(0);
      }
      while (left.length && !stopped.current) {
        const [item, ...rest] = left;
        setSending(`${questionOf(item!)} (${item!.label})`);
        await sendItem(item!);
        left = rest;
        // Yarıda kalırsa yalnızca kalanlar yeniden gönderilir.
        setItems(left);
        setProgress({ done: total - left.length, total });
      }
      if (!left.length) onDone();
      return true;
    } catch (reason) {
      const done = total - left.length;
      setError(`${total} sorudan ${done} tanesi yanıtlandı. ${messageOf(reason)}`);
      setSending(null);
      return false;
    }
  }

  async function sendItem(item: Request) {
    if ("kind" in item) {
      await sendClaimRequest(document.id, item);
      return;
    }
    const { task, section, rule_id, fingerprint } = item;
    if (task !== null) onAnswer(await sendAiTask(document.id, task, section!, fingerprint));
    else onDocument(await sendAiRule(document.id, rule_id!, fingerprint));
  }

  const count = items?.length ?? 0;
  const targets = [
    count > 0 && "metinlerin Google’a",
    references > 0 && "künyelerin Crossref, OpenAlex ve doi.org’a",
  ].filter(Boolean);
  return (
    <SendDialog
      title="Eksik denetimleri çalıştır"
      consent={`${count ? "Uyarıyı okudum. " : ""}Bu ${targets.join(", ")} gönderilmesini kabul ediyorum.`}
      warning={count > 0}
      configured={configured || count === 0}
      ready={items !== null && targets.length > 0 && reading !== "busy"}
      error={error}
      sending={sending}
      progress={progress}
      onSend={send}
      onStop={() => {
        stopped.current = true;
        setSending("Şu anki soru bitince duracak…");
      }}
      onClose={onClose}
    >
      {!items && !error && <p role="status">Yapılmamış denetimler bulunuyor…</p>}
      {items && !targets.length && !unread && (
        <p>Bütün denetimler yapılmış. Metin veya kural değişirse yeniden çalıştırabilirsiniz.</p>
      )}
      {items && unread > 0 && sending === null && (
        <div className="card">
          <p>
            {reading === "tried"
              ? `${unread} iddianın kaynağına ulaşılamadı. Şimdi yeniden deneyebilir veya bunları sonraya bırakabilirsiniz.`
              : `${unread} iddiayı denetlemek için önce kaynaklarının özetleri alınmalı.`}
          </p>
          {reading === "busy" ? (
            <p role="status">Özetler alınıyor…</p>
          ) : (
            <button type="button" className="button" onClick={() => void readSources()}>
              {reading === "tried" ? "Yeniden dene" : "Özetleri al"}
            </button>
          )}
          <p className="muted small">OpenAlex’e yalnızca kaynağın DOI’si veya başlığı gider.</p>
        </div>
      )}
      {count > 0 && (
        <>
          <p>
            Google Gemini’ye {count} soru sırayla sorulacak. Yanıtı alınmış sorular yeniden
            gönderilmez.
          </p>
          <ul className="general-items">
            {items!.map((item) => (
              <li key={item.fingerprint}>
                <details>
                  <summary>
                    <strong>{item.label}</strong> ({item.word_count.toLocaleString("tr-TR")}{" "}
                    kelime): {questionOf(item)}
                  </summary>
                  <p className="ai-text">{item.text}</p>
                </details>
              </li>
            ))}
          </ul>
        </>
      )}
      {references > 0 && (
        <p>
          {count > 0 && "Ayrıca kaynakçadaki "}
          {references} kaynağın künyesi Crossref, OpenAlex ve doi.org’da doğrulanacak.
        </p>
      )}
    </SendDialog>
  );
}
