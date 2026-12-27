import { Check, Download, ExternalLink, Minus, Trash2, TriangleAlert } from "lucide-react";
import { useState } from "react";
import {
  deleteDocument,
  messageOf,
  setConsent,
  type DocumentDetail,
  type Section,
} from "../api/client";
import { ROLE_LABELS } from "../text";

const EXPECTED = ["abstract", "keywords", "introduction", "method", "results", "conclusion", "references"];
const LANGUAGES: Record<string, string> = { tr: "Türkçe", en: "İngilizce" };

export function DocumentPanel({
  document,
  busy,
  run,
  onEdit,
  onFind,
  onTitle,
  onSelect,
  onError,
}: {
  document: DocumentDetail;
  busy: boolean;
  run: (action: () => Promise<DocumentDetail>) => Promise<boolean>;
  onEdit: () => void;
  onFind: (role: string) => void;
  onTitle: () => void;
  onSelect: (section: Section) => void;
  onError: (message: string) => void;
}) {
  const [confirming, setConfirming] = useState(false);
  // Sayfa sayısı yalnızca PDF’te bilinir.
  const isPdf = document.page_count !== null;
  const facts = [
    document.filename,
    LANGUAGES[document.language ?? ""] ?? "Dil belirlenemedi",
    document.page_count && `${document.page_count} sayfa`,
  ].filter(Boolean);

  async function remove() {
    try {
      await deleteDocument(document.id);
      window.location.hash = "#/";
    } catch (reason) {
      setConfirming(false);
      onError(messageOf(reason));
    }
  }

  return (
    <>
      {document.title_found ? (
        <h2>{document.title}</h2>
      ) : (
        <>
          <h2>Belgenin adı bulunamadı</h2>
          <p>Şimdilik dosya adı gösteriliyor. Adı metinden seçebilir veya yazabilirsiniz.</p>
          <button type="button" className="button" onClick={onTitle}>
            Belgenin adını belirt
          </button>
        </>
      )}
      <p className="muted" style={{ overflowWrap: "anywhere" }}>
        {facts.join(" · ")}
      </p>
      <a
        className="button"
        href={`/api/documents/${document.id}/file`}
        target={isPdf ? "_blank" : undefined}
        rel="noreferrer"
        download={isPdf ? undefined : document.filename}
      >
        {isPdf ? (
          <>
            <ExternalLink size={18} aria-hidden /> Özgün PDF’i aç
          </>
        ) : (
          <>
            <Download size={18} aria-hidden /> Özgün Word dosyasını indir
          </>
        )}
      </a>
      {document.warnings.map((warning) => (
        <p key={warning} className="notice">
          <TriangleAlert size={20} aria-hidden />
          <span>{warning}</span>
        </p>
      ))}

      <p className="notice info">
        Bu sürüm yalnızca bölümleri bulur. Atıf ve kural hataları henüz işaretlenmiyor.
      </p>

      <h3>Bölümler doğru bulundu mu?</h3>
      <p>Denetimler bu listeye göre yapılacak.</p>
      <ul className="checklist">
        {EXPECTED.map((role) => {
          const section = document.sections.find((item) => item.role === role);
          return (
            <li key={role}>
              {section ? (
                <Check className="found" size={20} aria-hidden />
              ) : (
                <Minus size={20} aria-hidden />
              )}
              <span>
                {section ? (
                  <a
                    href={`#bolum-${section.start}`}
                    onClick={(event) => {
                      event.preventDefault();
                      onSelect(section);
                    }}
                  >
                    {ROLE_LABELS[role]}
                  </a>
                ) : (
                  ROLE_LABELS[role]
                )}
              </span>
              <span>
                {section ? (
                  `${section.word_count} kelime`
                ) : (
                  <button
                    type="button"
                    className="button small"
                    aria-label={`${ROLE_LABELS[role]} bölümünü metinde göster`}
                    onClick={() => onFind(role)}
                  >
                    Metinde göster
                  </button>
                )}
              </span>
            </li>
          );
        })}
      </ul>
      <p className="muted">Belgede olmayan bir bölüm için bir şey yapmanız gerekmez.</p>
      <button type="button" className="button primary" onClick={onEdit}>
        Bölümleri düzenle
      </button>

      <h3>Yapay zekâ izni</h3>
      <label className="consent">
        <input
          type="checkbox"
          checked={document.external_ai_consent}
          disabled={busy}
          onChange={(event) => {
            const allowed = event.target.checked;
            void run(() => setConsent(document.id, allowed));
          }}
        />
        <span>
          Yapay zekâ analizlerinde bu belgenin metni Anthropic’e gönderilebilir. Metin orada 30 gün
          saklanabilir.
        </span>
      </label>
      <p className="muted">İzin vermezseniz yalnızca bu bilgisayarda çalışan denetimler yapılır.</p>

      <h3>Belgeyi sil</h3>
      {confirming ? (
        <div role="group" aria-label="Silme onayı">
          <p>Belge ve sonuçları kalıcı olarak silinecek. Bu işlem geri alınamaz.</p>
          <div className="actions">
            <button type="button" className="button danger" onClick={() => void remove()}>
              Kalıcı olarak sil
            </button>
            <button type="button" className="button" onClick={() => setConfirming(false)}>
              Vazgeç
            </button>
          </div>
        </div>
      ) : (
        <button type="button" className="button danger" onClick={() => setConfirming(true)}>
          <Trash2 size={18} aria-hidden /> Sil
        </button>
      )}
    </>
  );
}
