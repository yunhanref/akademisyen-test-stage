import { useEffect, useRef, useState } from "react";
import {
  messageOf,
  previewGeneral,
  sendAiRule,
  sendAiTask,
  startVerification,
  type AiTask,
  type Audit,
  type DocumentDetail,
  type GeneralItem,
} from "../api/client";
import { SendDialog, type Progress } from "./SendDialog";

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
  const [items, setItems] = useState<GeneralItem[] | null>(null);
  const [configured, setConfigured] = useState(false);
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
    previewGeneral(document.id).then(
      (value) => {
        if (!current) return;
        setItems(value.items);
        setConfigured(value.configured);
      },
      (reason: unknown) => current && setError(messageOf(reason)),
    );
    return () => {
      current = false;
    };
  }, []);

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
        setSending(`${item!.question} (${item!.label})`);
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

  async function sendItem({ task, section, rule_id, fingerprint }: GeneralItem) {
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
      title="Genel denetim"
      consent={`${count ? "Uyarıyı okudum. " : ""}Bu ${targets.join(", ")} gönderilmesini kabul ediyorum.`}
      warning={count > 0}
      configured={configured || count === 0}
      ready={items !== null && targets.length > 0}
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
      {items && !targets.length && (
        <p>Bütün denetimler yapılmış. Metin veya kural değişirse yeniden çalıştırabilirsiniz.</p>
      )}
      {count > 0 && (
        <>
          <p>
            Google Gemini’ye {count} soru sırayla sorulacak. Yanıtı alınmış sorular yeniden
            gönderilmez.
          </p>
          <ul className="general-items">
            {items!.map((item) => (
              <li key={`${item.task}-${item.section}-${item.rule_id}`}>
                <details>
                  <summary>
                    <strong>{item.label}</strong> ({item.word_count.toLocaleString("tr-TR")}{" "}
                    kelime): {item.question}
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
