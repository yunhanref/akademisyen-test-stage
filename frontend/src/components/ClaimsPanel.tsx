import { useEffect, useRef, useState } from "react";
import {
  fetchClaims,
  fetchClaimSources,
  messageOf,
  previewClaims,
  sendClaimRequest,
  type ClaimRequest,
  type Claims,
  type DocumentDetail,
  type PairStatus,
  type TextRange,
} from "../api/client";
import { openLiterature } from "../literatureTopic";
import { SendDialog, SendProgress, type Progress } from "./SendDialog";

type Kind = Exclude<PairStatus, "waiting"> | "uncited";

/** Listedeki sıra: önce bakılması gerekenler. Renkler künye durumlarıyla aynıdır. */
const KINDS: [Kind, string, string][] = [
  ["contradicts", "Çelişiyor olabilir", "source-retracted"],
  ["partial", "Kısmen destekleniyor", "source-missing"],
  ["uncited", "Atıfsız iddia", "claim-uncited"],
  ["unchecked", "Kontrol edilemedi", "source-unchecked"],
  ["not_assessable", "Eldeki veriyle değerlendirilemiyor", "source-unchecked"],
  ["supported", "Destekleniyor", "source-active"],
];
const PAGE_SIZE = 20;

export interface ClaimRow extends TextRange {
  key: string;
  kind: Kind;
  name: string;
  color: string;
  /** Kaynağın kısa adı; atıfsız iddiada boştur. */
  source: string;
  reason: string;
  quote: string;
  url: string | null;
}

/** Denetlenmiş iddialar, bakılması gerekenler önde */
export function claimRows(claims: Claims | null): ClaimRow[] {
  if (!claims) return [];
  const found = [
    ...claims.pairs.map((item) => ({ ...item, kind: item.status, source: item.label })),
    ...claims.uncited.map((item) => ({
      ...item,
      kind: "uncited" as const,
      reference_id: 0,
      source: "",
      quote: "",
      url: null,
    })),
  ];
  return KINDS.flatMap(([kind, name, color]) =>
    found
      .filter((item) => item.kind === kind)
      .map(({ start, end, reference_id, source, reason, quote, url }) => ({
        key: `${start}-${reference_id}`,
        start,
        end,
        kind,
        name,
        color,
        source,
        reason,
        quote,
        url,
      })),
  );
}

/** Alınmış sonuçlar. `active` değilken sunucuya sorulmaz. */
export function useClaims(document: DocumentDetail | null, active: boolean) {
  const [claims, setClaims] = useState<Claims | null>(null);
  const [error, setError] = useState<string | null>(null);
  const id = document?.id;

  // Bölümler değişince atıflı cümleler de değişir.
  useEffect(() => {
    setError(null);
    if (!active || id === undefined) return;
    let current = true;
    fetchClaims(id).then(
      (value) => current && setClaims(value),
      (reason: unknown) => current && setError(messageOf(reason)),
    );
    return () => {
      current = false;
    };
  }, [active, id, document?.sections, document?.title]);

  return { claims, error, replace: setClaims };
}

export function ClaimsPanel({
  documentId,
  claims,
  error,
  focus,
  textOf,
  onFocus,
  onClaims,
}: {
  documentId: number;
  claims: Claims | null;
  error: string | null;
  /** Metinde bakılan iddia */
  focus: string | null;
  textOf: (range: TextRange) => string;
  onFocus: (row: ClaimRow) => void;
  onClaims: (claims: Claims) => void;
}) {
  const [step, setStep] = useState<"sources" | "dialog" | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const [filter, setFilter] = useState<Kind | null>(null);
  const [shown, setShown] = useState(PAGE_SIZE);
  const list = useRef<HTMLUListElement>(null);
  const rows = claimRows(claims);
  const visible = filter ? rows.filter((row) => row.kind === filter) : rows;
  const position = visible.findIndex((row) => row.key === focus);

  // Metindeki işarete basılınca iddia süzgeç veya sayfa arkasında kalmaz.
  useEffect(() => {
    if (focus && position < 0) setFilter(null);
    // Süzgeç sonradan elle değiştirilebilir; yalnızca yeni seçim onu kaldırır.
  }, [focus]);
  useEffect(() => {
    if (!focus) return;
    if (position >= shown) setShown(position + 1);
    else list.current?.querySelector("li.active")?.scrollIntoView({ block: "nearest" });
  }, [focus, position, shown]);

  async function start() {
    setFailure(null);
    setStep("sources");
    try {
      onClaims(await fetchClaimSources(documentId));
      setStep("dialog");
    } catch (reason) {
      setFailure(messageOf(reason));
      setStep(null);
    }
  }

  if (!claims) {
    return (
      <>
        <h2 tabIndex={-1}>İddialar</h2>
        {error ? (
          <p className="notice error" role="alert">
            {error}
          </p>
        ) : (
          <p role="status">Atıflı cümleler bulunuyor…</p>
        )}
      </>
    );
  }

  const { pairs, chunks, searched } = claims;
  const waiting = pairs.filter((item) => item.status === "waiting").length;
  const unchecked = pairs.some((item) => item.status === "unchecked");
  const started = rows.length > 0 || searched > 0;
  const left = waiting > 0 || unchecked || searched < chunks;

  return (
    <>
      <h2 tabIndex={-1}>Kaynaklar yazdığınızı destekliyor mu?</h2>
      {pairs.length > 0 ? (
        <p>
          {claims.cited_sentences} atıflı cümle bulundu. Bunlar kaynaklarıyla {pairs.length} eşleşme
          oluşturuyor.
        </p>
      ) : (
        <p>Kaynakçadaki bir kayıtla eşleşen atıf bulunamadı.</p>
      )}
      {claims.unmatched > 0 && (
        <p className="small">
          Kaynakçada karşılığı olmayan atıf: {claims.unmatched}. Bunlar denetlenmez, Bulgular
          sekmesinde görünür.
        </p>
      )}
      {(error || failure) && (
        <p className="notice error" role="alert">
          {error ?? failure}
        </p>
      )}
      {left && step !== "sources" && (
        <section className="card">
          <p className="small">
            Önce kaynakların özetleri OpenAlex’ten alınır; oraya yalnızca DOI veya başlık gider.
            Gemini’ye metin gitmeden önce onayınız istenir.
          </p>
          <button type="button" className="button primary" onClick={() => void start()}>
            {started ? "Kalanları denetle" : "İddiaları denetle"}
          </button>
        </section>
      )}
      {step === "sources" && (
        <SendProgress text="Kaynakların özetleri OpenAlex’ten alınıyor…" />
      )}
      {!left && rows.length === 0 && <p>Gösterilecek bir sonuç yok.</p>}
      {rows.length > 0 && (
        <>
          <div className="claim-filters" role="group" aria-label="Sonuçları süz">
            {[[null, "Tümü"] as const, ...KINDS].map(([kind, name]) => {
              const count = kind ? rows.filter((row) => row.kind === kind).length : rows.length;
              return count > 0 ? (
                <button
                  key={name}
                  type="button"
                  className="button small"
                  aria-pressed={filter === kind}
                  onClick={() => {
                    setFilter(kind);
                    setShown(PAGE_SIZE);
                  }}
                >
                  {name} {count}
                </button>
              ) : null;
            })}
          </div>
          <p className="muted small">
            Kaynakların yalnızca özeti incelendi, tam metni okunmadı. Yapay zekâ yorumu yanlış
            olabilir.
          </p>
          <ul className="claims" ref={list}>
            {visible.slice(0, shown).map((row) => (
              <li key={row.key} className={row.key === focus ? "card active" : "card"}>
                <span className={`state ${row.color}`}>{row.name}</span>
                <p>“{textOf(row)}”</p>
                {row.quote && (
                  <blockquote>
                    <span className="muted small">Kaynağın özetinden:</span> {row.quote}
                  </blockquote>
                )}
                <p>{row.reason}</p>
                {row.source && <p className="muted small">Kaynak: {row.source}</p>}
                <div className="claim-actions">
                  <button
                    type="button"
                    className="button small"
                    aria-label={`Metinde göster: ${textOf(row)}`}
                    onClick={() => onFocus(row)}
                  >
                    Metinde göster
                  </button>
                  {row.url && (
                    <a
                      className="button small"
                      href={row.url}
                      target="_blank"
                      rel="noreferrer"
                      aria-label={`Kaynağı aç: ${row.source}`}
                    >
                      Kaynağı aç
                    </a>
                  )}
                  {row.kind === "uncited" && (
                    <button
                      type="button"
                      className="button small"
                      aria-label={`Literatürde ara: ${textOf(row)}`}
                      onClick={() => openLiterature(textOf(row), documentId)}
                    >
                      Literatürde ara
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
          {visible.length > shown && (
            <button
              type="button"
              className="button"
              onClick={() => setShown(shown + PAGE_SIZE)}
            >
              Daha fazla göster ({visible.length - shown})
            </button>
          )}
        </>
      )}
      {step === "dialog" && (
        <ClaimsDialog
          documentId={documentId}
          onClaims={onClaims}
          onClose={() => setStep(null)}
        />
      )}
    </>
  );
}

/** Gidecek cümleleri, özetleri ve ana metni gösterir; onaydan sonra sırayla gönderir. */
function ClaimsDialog({
  documentId,
  onClaims,
  onClose,
}: {
  documentId: number;
  onClaims: (claims: Claims) => void;
  onClose: () => void;
}) {
  const [items, setItems] = useState<ClaimRequest[] | null>(null);
  const [configured, setConfigured] = useState(false);
  const [skipped, setSkipped] = useState({ without_abstract: 0, unchecked: 0 });
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState<string | null>(null);
  const [progress, setProgress] = useState<Progress>();
  const stopped = useRef(false);

  useEffect(() => {
    let current = true;
    previewClaims(documentId).then(
      (value) => {
        if (!current) return;
        setItems(value.items);
        setConfigured(value.configured);
        setSkipped(value);
      },
      (reason: unknown) => current && setError(messageOf(reason)),
    );
    return () => {
      current = false;
    };
  }, []);

  async function send() {
    const total = items!.length;
    let left = items!;
    stopped.current = false;
    setError(null);
    setProgress({ done: 0, total, unit: "istek" });
    try {
      while (left.length && !stopped.current) {
        const [item, ...rest] = left;
        setSending(
          item!.kind === "compare"
            ? "Cümleler kaynakların özetleriyle karşılaştırılıyor…"
            : `Atıfsız iddialar aranıyor: ${item!.label}`,
        );
        onClaims(await sendClaimRequest(documentId, item!));
        left = rest;
        // Yarıda kalırsa yalnızca kalanlar yeniden gönderilir.
        setItems(left);
        setProgress({ done: total - left.length, total, unit: "istek" });
      }
      return true;
    } catch (reason) {
      setError(`${total} istekten ${total - left.length} tanesi yanıtlandı. ${messageOf(reason)}`);
      setSending(null);
      return false;
    }
  }

  const compare = items?.filter((item) => item.kind === "compare") ?? [];
  const search = items?.filter((item) => item.kind === "uncited") ?? [];
  const pairCount = compare.reduce((sum, item) => sum + item.pairs, 0);
  return (
    <SendDialog
      title="Bu metinler Google Gemini’ye gönderilecek"
      consent="Uyarıyı okudum. Bu metinlerin Google’a gönderilmesini kabul ediyorum."
      configured={configured}
      ready={!!items?.length}
      error={error}
      sending={sending}
      progress={progress}
      onSend={send}
      onStop={() => {
        stopped.current = true;
        setSending("Şu anki istek bitince duracak…");
      }}
      onClose={onClose}
    >
      {!items && !error && <p role="status">Gönderilecek metin hazırlanıyor…</p>}
      {items?.length === 0 && <p>Gemini’ye gönderilecek bir şey kalmadı.</p>}
      {compare.length > 0 && (
        <p>
          <strong>Karşılaştırma:</strong> {pairCount} eşleşmenin cümlesi ve kaynağının özeti,{" "}
          {compare.length} istekte
        </p>
      )}
      {search.length > 0 && (
        <p>
          <strong>Atıfsız iddia arama:</strong> ana metin, {search.length} istekte. Kapak, özet,
          teşekkür, kaynakça ve ekler gönderilmez.
        </p>
      )}
      {skipped.without_abstract > 0 && (
        <p className="small">
          {skipped.without_abstract} eşleşmede kaynağın özeti bulunamadı, bunlar karşılaştırılmaz.
        </p>
      )}
      {skipped.unchecked > 0 && (
        <p className="small">
          {skipped.unchecked} eşleşmede OpenAlex’e ulaşılamadı. Bunları daha sonra yeniden
          deneyebilirsiniz.
        </p>
      )}
      {!!items?.length && (
        <ul className="general-items">
          {items.map((item) => (
            <li key={item.fingerprint}>
              <details>
                <summary>
                  <strong>
                    {item.kind === "compare" ? `${item.pairs} cümle ve özet` : item.label}
                  </strong>{" "}
                  ({item.word_count.toLocaleString("tr-TR")} kelime)
                </summary>
                <p className="ai-text">{item.text}</p>
              </details>
            </li>
          ))}
        </ul>
      )}
    </SendDialog>
  );
}
