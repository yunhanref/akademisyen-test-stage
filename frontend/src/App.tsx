import { useCallback, useEffect, useState } from "react";
import {
  fetchDocuments,
  fetchStatus,
  messageOf,
  type DocumentSummary,
  type SystemStatus,
} from "./api/client";
import { Library } from "./components/Library";
import { Review } from "./components/Review";

type LoadState =
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "ready"; status: SystemStatus; documents: DocumentSummary[] };

// Arayüz sunucudan önce açılabilir; hata göstermeden önce kısa süre beklenir.
const RETRY_DELAYS = [500, 1000, 2000, 3000];

const documentIdFromHash = () => {
  const match = window.location.hash.match(/^#\/belge\/(\d+)$/);
  return match ? Number(match[1]) : null;
};

export function App({ retryDelays = RETRY_DELAYS }: { retryDelays?: number[] }) {
  const [state, setState] = useState<LoadState>({ kind: "loading" });
  const [documentId, setDocumentId] = useState(documentIdFromHash);

  const load = useCallback(async () => {
    for (let attempt = 0; ; attempt++) {
      try {
        const [status, documents] = await Promise.all([fetchStatus(), fetchDocuments()]);
        document.title = status.app_name;
        setState({ kind: "ready", status, documents });
        return;
      } catch (error) {
        const delay = retryDelays[attempt];
        if (delay === undefined) {
          setState({ kind: "error", message: messageOf(error) });
          return;
        }
        await new Promise((resolve) => setTimeout(resolve, delay));
      }
    }
  }, [retryDelays]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    const onHashChange = () => {
      setDocumentId(documentIdFromHash());
      void load();
    };
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, [load]);

  if (state.kind === "loading") {
    return (
      <main className="page">
        <p role="status">Yükleniyor…</p>
      </main>
    );
  }

  if (state.kind === "error") {
    return (
      <main className="page" role="alert">
        <h1>Uygulama açılamadı</h1>
        <p>{state.message}</p>
        <button
          type="button"
          className="button"
          onClick={() => {
            setState({ kind: "loading" });
            void load();
          }}
        >
          Yeniden dene
        </button>
      </main>
    );
  }

  if (documentId !== null) {
    return <Review key={documentId} id={documentId} appName={state.status.app_name} />;
  }
  return <Library status={state.status} documents={state.documents} />;
}
