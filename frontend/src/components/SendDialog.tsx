import { useEffect, useRef, useState, type ReactNode } from "react";

/** Dışarı veri gönderen her işin onay penceresi. Kutu işaretlenmeden gönderilemez. */
export function SendDialog({
  title,
  consent,
  warning = true,
  configured,
  ready,
  error,
  sending,
  onSend,
  onStop,
  onClose,
  children,
}: {
  title: string;
  /** Onay kutusunun yazısı */
  consent: string;
  /** Google'a metin gidiyorsa ücretsiz sürüm uyarısı gösterilir. */
  warning?: boolean;
  configured: boolean;
  /** Gönderilecek şey hazır */
  ready: boolean;
  error: string | null;
  /** Gönderim sürüyorsa kullanıcıya gösterilen durum */
  sending: string | null;
  onSend: () => Promise<boolean>;
  /** Verilirse uzun gönderim yarıda durdurulabilir. */
  onStop?: () => void;
  onClose: () => void;
  children?: ReactNode;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  // Her pencerede boş başlar; önceki onay sonraki metin için geçmez.
  const [accepted, setAccepted] = useState(false);
  const busy = sending !== null;

  useEffect(() => {
    dialog.current?.showModal();
  }, []);

  return (
    <dialog
      ref={dialog}
      className="ai-dialog"
      aria-labelledby="ai-dialog-title"
      onCancel={(event) => {
        // İstek yoldayken pencere kapanırsa sonuç nereden geldiği belirsiz görünür.
        if (busy) event.preventDefault();
      }}
      onClose={onClose}
    >
      <h2 id="ai-dialog-title" tabIndex={-1} autoFocus>
        {title}
      </h2>
      {children}
      {ready && (
        <>
          {warning && (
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
          )}
          {configured ? (
            <label className="ai-consent">
              <input
                type="checkbox"
                checked={accepted}
                disabled={busy}
                onChange={(event) => setAccepted(event.target.checked)}
              />
              <span>{consent}</span>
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
        <p
          className="notice error"
          role="alert"
          // Uzun pencerede hata görünür alanın altında kalmasın.
          ref={(element) => element?.scrollIntoView?.({ block: "nearest" })}
        >
          {error}
        </p>
      )}
      {busy && <p role="status">{sending}</p>}
      <div className="actions">
        <button
          type="button"
          className="button"
          disabled={busy && !onStop}
          onClick={() => (busy ? onStop?.() : dialog.current?.close())}
        >
          {busy && onStop ? "Durdur" : ready ? "Vazgeç" : "Kapat"}
        </button>
        {ready && configured && (
          <button
            type="button"
            className="button primary"
            disabled={!accepted || busy}
            onClick={() =>
              void onSend().then((done) => {
                if (!done) return;
                dialog.current?.close();
                // Tarayıcı kapanma olayını geç iletebilir; sonuç hemen görünsün.
                onClose();
              })
            }
          >
            Gönder
          </button>
        )}
      </div>
    </dialog>
  );
}
