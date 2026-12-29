import { useCallback, useEffect, useState } from "react";
import {
  fetchDocuments,
  fetchStatus,
  messageOf,
  type DocumentSummary,
  type SystemStatus,
} from "./api/client";
import { Comparison } from "./components/Comparison";
import { Home } from "./components/Home";
import { InstitutionEditor, InstitutionList } from "./components/Institutions";
import { Library } from "./components/Library";
import { Literature } from "./components/Literature";
import { Report } from "./components/Report";
import { Review } from "./components/Review";

type LoadState =
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "ready"; status: SystemStatus; documents: DocumentSummary[] };

// Arayüz sunucudan önce açılabilir; hata göstermeden önce kısa süre beklenir.
const RETRY_DELAYS = [500, 1000, 2000, 3000];

type Route =
  | { page: "home" }
  | { page: "library" }
  | { page: "literature" }
  | { page: "document"; id: number; tab?: "institution" | "claims" }
  | { page: "comparison"; id: number }
  | { page: "report"; id: number }
  /** `documentId`: buraya gelinen belge */
  | { page: "institutions"; documentId: number | null }
  /** `aiRule`: yapay zekâ kuralı formu açık gelir */
  | { page: "institution"; id: number; documentId: number | null; aiRule: boolean };

function routeFromHash(): Route {
  const { hash } = window.location;
  const document = hash.match(/^#\/belge\/(\d+)(?:\/(kurum|karsilastir|iddialar|rapor))?$/);
  if (document) {
    const id = Number(document[1]);
    if (document[2] === "karsilastir") return { page: "comparison", id };
    if (document[2] === "rapor") return { page: "report", id };
    const tab = { kurum: "institution", iddialar: "claims" } as const;
    return { page: "document", id, tab: tab[document[2] as keyof typeof tab] };
  }
  const institution = hash.match(/^#\/kurumlar(?:\/(\d+)(\/yapay-zeka)?)?(?:\/belge\/(\d+))?$/);
  if (institution) {
    const documentId = institution[3] ? Number(institution[3]) : null;
    return institution[1]
      ? { page: "institution", id: Number(institution[1]), documentId, aiRule: !!institution[2] }
      : { page: "institutions", documentId };
  }
  if (hash === "#/literatur") return { page: "literature" };
  return { page: hash === "#/belgeler" ? "library" : "home" };
}

export function App({ retryDelays = RETRY_DELAYS }: { retryDelays?: number[] }) {
  const [state, setState] = useState<LoadState>({ kind: "loading" });
  const [route, setRoute] = useState(routeFromHash);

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
      setRoute(routeFromHash());
      window.scrollTo(0, 0);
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

  const { status, documents } = state;
  const appName = status.app_name;
  switch (route.page) {
    case "document":
      return <Review key={route.id} id={route.id} appName={appName} initialTab={route.tab} />;
    case "comparison":
      return <Comparison key={route.id} id={route.id} appName={appName} />;
    case "report":
      return <Report key={route.id} id={route.id} appName={appName} />;
    case "literature":
      return <Literature appName={appName} />;
    case "institutions":
      return <InstitutionList appName={appName} documentId={route.documentId} />;
    case "institution":
      return (
        <InstitutionEditor
          key={route.id}
          id={route.id}
          appName={appName}
          documents={documents}
          documentId={route.documentId}
          aiRule={route.aiRule}
        />
      );
    case "library":
      return (
        <Library
          status={status}
          documents={documents}
          onRemoved={(id) =>
            setState({ ...state, documents: documents.filter((item) => item.id !== id) })
          }
        />
      );
    default:
      return <Home appName={appName} documents={documents} />;
  }
}
