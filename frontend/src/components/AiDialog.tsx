import { useEffect, useState } from "react";
import { messageOf, type AiPreview } from "../api/client";
import { SendDialog } from "./SendDialog";

/** Tek bir soru için gidecek metni gösterir. Onay olmadan istek yapılmaz. */
export function AiDialog({
  load,
  send,
  rest = "Belgenin geri kalanı gönderilmez.",
  waiting = "Gemini’nin yanıtı bekleniyor…",
  onClose,
}: {
  /** Gönderilecek metni sunucudan alır; dışarı bir şey göndermez. */
  load: () => Promise<AiPreview>;
  /** Onaylanan metni gönderir. */
  send: (fingerprint: string) => Promise<void>;
  /** Nelerin gönderilmediği */
  rest?: string;
  waiting?: string;
  onClose: () => void;
}) {
  const [preview, setPreview] = useState<AiPreview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);

  useEffect(() => {
    let current = true;
    load().then(
      (value) => current && setPreview(value),
      (reason: unknown) => current && setError(messageOf(reason)),
    );
    return () => {
      current = false;
    };
    // Pencere tek bir soru için açılır; açıkken soru değişmez.
  }, []);

  async function approve() {
    setSending(true);
    setError(null);
    try {
      await send(preview!.fingerprint);
      return true;
    } catch (reason) {
      setError(messageOf(reason));
      setSending(false);
      return false;
    }
  }

  return (
    <SendDialog
      title="Bu metin Google Gemini’ye gönderilecek"
      consent="Uyarıyı okudum. Bu metnin Google’a gönderilmesini kabul ediyorum."
      configured={preview?.configured ?? false}
      ready={preview !== null}
      error={error}
      sending={sending ? waiting : null}
      onSend={approve}
      onClose={onClose}
    >
      {!preview && !error && <p role="status">Gönderilecek metin hazırlanıyor…</p>}
      {preview && (
        <>
          <p>
            <strong>Soru:</strong> {preview.instruction}
          </p>
          <p>
            <strong>Gidecek metin:</strong> {preview.section},{" "}
            {preview.word_count.toLocaleString("tr-TR")} kelime. {rest}
          </p>
          <details>
            <summary>Metni gör</summary>
            <p className="ai-text">{preview.text}</p>
          </details>
        </>
      )}
    </SendDialog>
  );
}
