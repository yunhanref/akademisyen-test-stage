import { Check, Download, ExternalLink, Minus, Trash2, TriangleAlert } from "lucide-react";
import { useState } from "react";
import {
  deleteDocument,
  messageOf,
  type DocumentDetail,
  type Section,
} from "../api/client";
import { ROLE_LABELS } from "../text";

/** Kurum seçilmediyse gösterilen yaygın bölümler */
const COMMON = ["abstract", "keywords", "introduction", "method", "results", "conclusion", "references"];
const LANGUAGES: Record<string, string> = { tr: "Türkçe", en: "İngilizce" };

export function DocumentPanel({
  document,
  onEdit,
  onFind,
  onTitle,
  onSelect,
  onError,
}: {
  document: DocumentDetail;
  onEdit: () => void;
  onFind: (role: string) => void;
  onTitle: () => void;
  onSelect: (section: Section) => void;
  onError: (message: string) => void;
}) {
  const chosen = document.profile_id !== null;
  const expected = document.required_sections.length
    ? document.required_sections
    : COMMON.map((role) => ({
        section: role,
        start: document.sections.find((item) => item.role === role)?.start ?? null,
      }));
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
      window.location.hash = "#/belgeler";
    } catch (reason) {
      setConfirming(false);
      onError(messageOf(reason));
    }
  }

  return (
    <>
      {document.title_found ? (
        <h2 tabIndex={-1}>{document.title}</h2>
      ) : (
        <>
          <h2 tabIndex={-1}>Belgenin adı bulunamadı</h2>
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

      <section className="card">
        <h3>Bölümler doğru bulundu mu?</h3>
        <p>Denetimler bu listeye göre yapılacak.</p>
        <ul className="checklist">
          {expected.map(({ section: wanted, start }) => {
            const section = document.sections.find((item) => item.start === start);
            const name = ROLE_LABELS[wanted] ?? wanted;
            return (
              <li key={wanted}>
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
                      {name}
                    </a>
                  ) : (
                    name
                  )}
                </span>
                <span>
                  {section ? (
                    `${section.word_count} kelime`
                  ) : !(wanted in ROLE_LABELS) ? (
                    "yok"
                  ) : (
                    <button
                      type="button"
                      className="button small"
                      aria-label={`${name} bölümünü metinde göster`}
                      onClick={() => onFind(wanted)}
                    >
                      Metinde göster
                    </button>
                  )}
                </span>
              </li>
            );
          })}
        </ul>
        <p className="muted">
          {document.required_sections.length
            ? "Bu liste seçtiğiniz kurumun zorunlu bölümlerini gösterir."
            : chosen
              ? "Seçtiğiniz kurumda zorunlu bölüm kuralı yok. Bu liste yaygın bölümleri gösterir."
              : "Kurum seçilmediği için hangi bölümlerin zorunlu olduğu denetlenmedi. Bu liste yaygın bölümleri gösterir."}
        </p>
        <button type="button" className="button" onClick={onEdit}>
          Bölümleri düzenle
        </button>
      </section>
      <section className="card">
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
      </section>
    </>
  );
}
