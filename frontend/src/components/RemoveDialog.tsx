import { useEffect, useRef, useState } from "react";
import { deleteDocument, messageOf, type DocumentSummary } from "../api/client";

/** Belgeyi silmeden önce sorar. Silme geri alınamaz. */
export function RemoveDialog({
  document,
  onRemoved,
  onClose,
}: {
  document: DocumentSummary;
  onRemoved: () => void;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    dialog.current?.showModal();
  }, []);

  async function remove() {
    setBusy(true);
    setError(null);
    try {
      await deleteDocument(document.id);
      onRemoved();
    } catch (reason) {
      setError(messageOf(reason));
      setBusy(false);
    }
  }

  return (
    <dialog
      ref={dialog}
      className="ai-dialog"
      aria-labelledby="remove-title"
      aria-describedby="remove-text"
      onCancel={(event) => {
        if (busy) event.preventDefault();
      }}
      onClose={onClose}
    >
      <h2 id="remove-title">Kaldırmak istediğinize emin misiniz?</h2>
      <p id="remove-text" className="remove-text">
        <strong>{document.title}</strong> ve denetim sonuçları kalıcı olarak silinecek. Bilgisayarınızdaki
        özgün dosyaya dokunulmaz.
      </p>
      {error && (
        <p className="notice error" role="alert">
          {error}
        </p>
      )}
      <div className="actions">
        {/* Yanlışlıkla Enter'a basılırsa belge silinmesin. */}
        <button
          type="button"
          className="button"
          autoFocus
          disabled={busy}
          onClick={() => dialog.current?.close()}
        >
          İptal
        </button>
        <button
          type="button"
          className="button danger"
          disabled={busy}
          onClick={() => void remove()}
        >
          Devam et
        </button>
      </div>
    </dialog>
  );
}
