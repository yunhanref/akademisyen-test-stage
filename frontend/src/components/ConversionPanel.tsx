import { Copy } from "lucide-react";
import { useEffect, useState } from "react";
import type { Conversion, ConvertedReference, TextView } from "../api/client";

export const VIEW_NAMES: Record<TextView, string> = {
  original: "Özgün",
  apa: "APA",
  ieee: "IEEE",
};

const escapeHtml = (text: string) =>
  text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

const prefix = (item: ConvertedReference) => (item.number === null ? "" : `[${item.number}] `);

/** Word'e yapıştırınca italikler korunsun diye iki biçimde kopyalanır. */
async function copyReferences(references: ConvertedReference[]) {
  const plain = references
    .map((item) => prefix(item) + item.parts.map((part) => part.text).join(""))
    .join("\n");
  const html = references
    .map((item) => {
      const body = item.parts.map(({ text, italic }) =>
        italic ? `<i>${escapeHtml(text)}</i>` : escapeHtml(text),
      );
      return `<p>${prefix(item)}${body.join("")}</p>`;
    })
    .join("");
  try {
    await navigator.clipboard.write([
      new ClipboardItem({
        "text/plain": new Blob([plain], { type: "text/plain" }),
        "text/html": new Blob([html], { type: "text/html" }),
      }),
    ]);
  } catch {
    // Pano izni verilmeyen tarayıcılarda eski yöntem izin istemeden çalışır.
    const fill = (event: ClipboardEvent) => {
      event.clipboardData?.setData("text/plain", plain);
      event.clipboardData?.setData("text/html", html);
      event.preventDefault();
    };
    document.addEventListener("copy", fill);
    const done = document.execCommand("copy");
    document.removeEventListener("copy", fill);
    if (!done) throw new Error("Kopyalanamadı");
  }
}

/** Kaynakça kaydının yeni stildeki metni ve varsa eksikleri */
export function ConvertedEntry({ item }: { item: ConvertedReference }) {
  return (
    <>
      {prefix(item)}
      {item.parts.map((part, index) =>
        part.italic ? <em key={index}>{part.text}</em> : <span key={index}>{part.text}</span>,
      )}
      {!item.converted && (
        <strong className="gap">Alanları ayırt edilemedi, dönüştürülmedi.</strong>
      )}
      {item.missing.length > 0 && (
        <strong className="gap">Eksik: {item.missing.join(", ")}</strong>
      )}
    </>
  );
}

export function ConversionPanel({
  view,
  result,
  error,
  onView,
  onBibliography,
}: {
  view: TextView;
  /** Seçilen stilin sonucu; henüz gelmediyse boş */
  result: Conversion | null;
  error: string | null;
  onView: (view: TextView) => void;
  onBibliography: () => void;
}) {
  const [copied, setCopied] = useState<string | null>(null);
  useEffect(() => setCopied(null), [view]);

  const changed = result?.citations.filter((item) => item.converted).length ?? 0;
  const untouched = (result?.citations.length ?? 0) - changed;
  const unread = result?.references.filter((item) => !item.converted).length ?? 0;
  const incomplete =
    result?.references.filter((item) => item.converted && item.missing.length).length ?? 0;

  return (
    <>
      <h2 tabIndex={-1}>Atıf stili</h2>
      <p>
        Seçtiğiniz stil soldaki metinde görünür ve bu belge için hatırlanır. Yüklediğiniz dosya
        değişmez.
      </p>
      <div className="segmented" role="group" aria-label="Metnin stili">
        {(Object.keys(VIEW_NAMES) as TextView[]).map((item) => (
          <button
            key={item}
            type="button"
            aria-pressed={item === view}
            onClick={() => onView(item)}
          >
            {VIEW_NAMES[item]}
          </button>
        ))}
      </div>
      {error && (
        <p className="notice error" role="alert">
          {error}
        </p>
      )}
      {view !== "original" && !result && !error && <p role="status">Dönüştürülüyor…</p>}
      {view !== "original" && result && (
        <section className="card">
          <h3>{VIEW_NAMES[view]} görünümü</h3>
          <p>
            <span className="converted-key">Yeşil:</span> {changed} atıf ve{" "}
            {result.references.length - unread} kaynak dönüştürüldü.{" "}
            {view === "ieee"
              ? "Kaynaklar metindeki ilk atıf sırasına göre yeniden numaralandı."
              : "Kaynaklar alfabetik sıralandı."}
          </p>
          {untouched + unread > 0 && (
            <p>
              <span className="not-converted-key">Kırmızı:</span>{" "}
              {untouched > 0 &&
                `${untouched} atıf dönüştürülemedi, çünkü kaynakçada tek bir karşılığı yok. `}
              {unread > 0 &&
                `${unread} kaynak dönüştürülemedi, çünkü yazar, yıl gibi alanları ayırt edilemedi.`}
            </p>
          )}
          {incomplete > 0 && (
            <p>
              {incomplete} kaynakta eksik var. Eksikler tahmin edilmedi, kaynağın altında yazıyor.
            </p>
          )}
          <div className="actions">
            <button type="button" className="button" onClick={onBibliography}>
              Kaynakçaya git
            </button>
            <button
              type="button"
              className="button"
              onClick={() =>
                void copyReferences(result.references).then(
                  () => setCopied("Kaynakça kopyalandı."),
                  () => setCopied("Kopyalanamadı. Metni seçip elle kopyalayın."),
                )
              }
            >
              <Copy size={18} aria-hidden /> Kaynakçayı kopyala
            </button>
          </div>
          <p role="status" className="muted">
            {copied}
          </p>
        </section>
      )}
    </>
  );
}
