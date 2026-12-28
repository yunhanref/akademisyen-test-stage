import { useEffect, useRef, useState, type ReactNode } from "react";

/** Birden çok istek sırayla gidiyorsa kaçının bittiği */
export interface Progress {
  done: number;
  total: number;
  /** Sayılan şey; yazılmazsa "soru" */
  unit?: string;
}

// Ölçümlerde yanıtlar çoğunlukla bundan kısa sürede geldi.
const EXPECTED_SECONDS = 25;

/** İsteğin sürdüğünü gösterir. Tek isteğin yüzdesi bilinmediği için çubuk yalnızca hareket eder. */
export function SendProgress({ text, progress }: { text: string; progress?: Progress }) {
  const [seconds, setSeconds] = useState(0);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    // Uzun pencerede görünür alanın altında kalmasın. Yalnızca bir kez kaydırılır.
    box.current?.scrollIntoView?.({ block: "nearest" });
    const start = Date.now();
    const timer = setInterval(() => setSeconds(Math.floor((Date.now() - start) / 1000)), 1000);
    return () => clearInterval(timer);
  }, []);

  const minutes = Math.floor(seconds / 60);
  return (
    <div className="send-progress" ref={box}>
      <p role="status">{text}</p>
      <progress
        aria-label="İsteğin ilerlemesi"
        {...(progress && { value: progress.done, max: progress.total })}
      />
      <p className="muted small">
        {progress && `${progress.done} / ${progress.total} ${progress.unit ?? "soru"} yanıtlandı · `}
        Geçen süre: <span role="timer">{minutes > 0 && `${minutes} dk `}{seconds % 60} sn</span>
      </p>
      {!progress && seconds >= EXPECTED_SECONDS && (
        <p className="small">Beklenenden uzun sürdü, yanıt hâlâ bekleniyor.</p>
      )}
    </div>
  );
}

/** Dışarı veri gönderen her işin onay penceresi. Kutu işaretlenmeden gönderilemez. */
export function SendDialog({
  title,
  consent,
  warning = true,
  configured,
  ready,
  error,
  sending,
  progress,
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
  progress?: Progress;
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
      {busy && <SendProgress text={sending} progress={progress} />}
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
