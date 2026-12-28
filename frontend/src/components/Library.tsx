import { CircleAlert, Trash2, Upload } from "lucide-react";
import { useState, type DragEvent } from "react";
import { messageOf, uploadDocument, type DocumentSummary, type SystemStatus } from "../api/client";
import { RemoveDialog } from "./RemoveDialog";
import { Sidebar } from "./Sidebar";

const dateFormat = new Intl.DateTimeFormat("tr-TR", { dateStyle: "long", timeStyle: "short" });

export function Library({
  status,
  documents,
  onRemoved,
}: {
  status: SystemStatus;
  documents: DocumentSummary[];
  /** Belge silindi; liste yenilenmeli. */
  onRemoved: (id: number) => void;
}) {
  const [uploading, setUploading] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [over, setOver] = useState(false);
  const [removing, setRemoving] = useState<DocumentSummary | null>(null);
  const [removed, setRemoved] = useState<string | null>(null);

  async function upload(file: File | undefined) {
    if (!file || uploading) return;
    setUploading(file.name);
    setError(null);
    try {
      const created = await uploadDocument(file);
      window.location.hash = `#/belge/${created.id}`;
    } catch (reason) {
      setError(messageOf(reason));
      setUploading(null);
    }
  }

  function onDrop(event: DragEvent) {
    event.preventDefault();
    setOver(false);
    if (event.dataTransfer.files.length > 1) {
      setError("Belgeleri teker teker yükleyin.");
      return;
    }
    void upload(event.dataTransfer.files[0]);
  }

  return (
    <div className="layout">
      <Sidebar appName={status.app_name} current="documents" />
      <main className="page">
        <h1>Belgeler</h1>
        <div
          className={over ? "dropzone over" : "dropzone"}
          onDragOver={(event) => {
            event.preventDefault();
            setOver(true);
          }}
          onDragLeave={() => setOver(false)}
          onDrop={onDrop}
        >
          {uploading ? (
            <p role="status">
              <strong>{uploading}</strong> okunuyor. Uzun PDF’lerde bu işlem yarım dakikayı bulabilir.
            </p>
          ) : (
            <>
              <p>Word veya PDF belgesini buraya bırakın ya da seçin.</p>
              <label>
                <input
                  type="file"
                  className="visually-hidden"
                  accept=".docx,.pdf"
                  onChange={(event) => {
                    void upload(event.target.files?.[0]);
                    event.target.value = "";
                  }}
                />
                <span className="button primary">
                  <Upload size={18} aria-hidden /> Belge seç
                </span>
              </label>
              <p className="muted">
                En fazla 20 MB. Belge bu bilgisayarda saklanır, yükleme sırasında başka bir yere
                gönderilmez.
              </p>
            </>
          )}
        </div>
        {error && (
          <p className="notice error" role="alert">
            <CircleAlert size={20} aria-hidden />
            <span>{error}</span>
          </p>
        )}

        <div role="status">
          {removed && (
            <p className="notice done page-notice">
              <span>“{removed}” kaldırıldı.</span>
            </p>
          )}
        </div>

        {documents.length === 0 ? (
          <p className="muted">Henüz belge yok.</p>
        ) : (
          <ul className="document-list">
            {documents.map((item) => (
              <li key={item.id} className="document-row">
                <a href={`#/belge/${item.id}`}>
                  <strong>{item.title}</strong>
                  <span className="muted">
                    {item.filename} · {dateFormat.format(new Date(item.created_at))}
                  </span>
                </a>
                <button
                  type="button"
                  className="button small danger"
                  aria-label={`Kaldır: ${item.title}`}
                  onClick={() => {
                    setRemoved(null);
                    setRemoving(item);
                  }}
                >
                  <Trash2 size={16} aria-hidden /> Kaldır
                </button>
              </li>
            ))}
          </ul>
        )}
        {removing && (
          <RemoveDialog
            key={removing.id}
            document={removing}
            onRemoved={() => {
              setRemoved(removing.title);
              setRemoving(null);
              onRemoved(removing.id);
            }}
            onClose={() => setRemoving(null)}
          />
        )}
      </main>
    </div>
  );
}
