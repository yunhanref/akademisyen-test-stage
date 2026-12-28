import { useEffect, useRef, useState } from "react";
import { messageOf, type AiPreview } from "../api/client";

/** Metin dışarı gönderilmeden önce ne gideceğini gösterir. Onay olmadan istek yapılmaz. */
export function AiDialog({
  load,
  send,
  onClose,
}: {
  /** Gönderilecek metni sunucudan alır; dışarı bir şey göndermez. */
  load: () => Promise<AiPreview>;
  /** Onaylanan metni gönderir. */
  send: (fingerprint: string) => Promise<void>;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [preview, setPreview] = useState<AiPreview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  // Her pencerede boş başlar; önceki onay sonraki metin için geçmez.
  const [accepted, setAccepted] = useState(false);

  useEffect(() => {
    dialog.current?.showModal();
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

  async function approve(fingerprint: string) {
    setSending(true);
    setError(null);
    try {
      await send(fingerprint);
      dialog.current?.close();
      // Tarayıcı kapanma olayını geç iletebilir; sonuç hemen görünsün.
      onClose();
    } catch (reason) {
      setError(messageOf(reason));
      setSending(false);
    }
  }

  return (
    <dialog
      ref={dialog}
      className="ai-dialog"
      aria-labelledby="ai-dialog-title"
      onCancel={(event) => {
        // İstek yoldayken pencere kapanırsa sonuç nereden geldiği belirsiz görünür.
        if (sending) event.preventDefault();
      }}
      onClose={onClose}
    >
      <h2 id="ai-dialog-title" tabIndex={-1} autoFocus>
        Bu metin Google Gemini’ye gönderilecek
      </h2>
      {!preview && !error && <p role="status">Gönderilecek metin hazırlanıyor…</p>}
      {preview && (
        <>
          <p>
            <strong>Soru:</strong> {preview.instruction}
          </p>
          <p>
            <strong>Gidecek metin:</strong> {preview.section}, {preview.word_count}{" "}
            kelime. Belgenin geri kalanı gönderilmez.
          </p>
          <details>
            <summary>Metni gör</summary>
            <p className="ai-text">{preview.text}</p>
          </details>
          <div className="notice">
            <div>
              <p>
                Ücretsiz sürüm kullanılıyor. Google bu metni işler, ürünlerini geliştirmek için
                kullanabilir ve metni insanlar okuyabilir.{" "}
                <a
                  href="https://ai.google.dev/gemini-api/terms"
                  target="_blank"
                  rel="noreferrer"
                >
                  Google’ın koşulları
                </a>
              </p>
              <p>
                <strong>
                  Yayımlanmamış çalışma, kişisel bilgi veya gizli veri içeriyorsa göndermeyin.
                </strong>
              </p>
            </div>
          </div>
          {preview.configured ? (
            <label className="ai-consent">
              <input
                type="checkbox"
                checked={accepted}
                disabled={sending}
                onChange={(event) => setAccepted(event.target.checked)}
              />
              <span>
                Uyarıyı okudum. Bu metnin Google’a gönderilmesini kabul ediyorum.
              </span>
            </label>
          ) : (
            <p className="notice error" role="alert">
              Gemini anahtarı tanımlı değil. Anahtarı .env dosyasına ekleyip uygulamayı yeniden
              başlatın.
            </p>
          )}
        </>
      )}
      {error && (
        <p className="notice error" role="alert">
          {error}
        </p>
      )}
      {sending && <p role="status">Gemini’nin yanıtı bekleniyor…</p>}
      <div className="actions">
        <button
          type="button"
          className="button"
          disabled={sending}
          onClick={() => dialog.current?.close()}
        >
          Vazgeç
        </button>
        {preview?.configured && (
          <button
            type="button"
            className="button primary"
            disabled={!accepted || sending}
            onClick={() => void approve(preview.fingerprint)}
          >
            Gönder
          </button>
        )}
      </div>
    </dialog>
  );
}
