import { useEffect, useState } from "react";
import {
  fetchUsage,
  messageOf,
  type DocumentDetail,
  type SectionUsage,
  type TextRange,
  type Usage,
  type UsageSign,
} from "../api/client";

/** Renkler künye durumlarıyla aynıdır. */
export const LEVELS = {
  high: { name: "Yüksek benzerlik", color: "source-retracted" },
  medium: { name: "Orta benzerlik", color: "source-missing" },
  low: { name: "Düşük benzerlik", color: "source-active" },
  none: { name: "Yetersiz metin", color: "source-unchecked" },
};

const number = (value: number) => value.toLocaleString("tr-TR", { maximumFractionDigits: 2 });

/** Göstergenin adı ve ölçülen değerin düz yazıyla anlamı */
function explain({ key, flagged, value, limit }: UsageSign, section: SectionUsage) {
  const [low, high] = section.usual_length;
  const range = low === high ? `${low}` : `${low}-${high}`;
  switch (key) {
    case "variation":
      return {
        title: flagged ? "Cümle uzunlukları birbirine yakın" : "Cümle uzunlukları değişken",
        text: `Cümlelerin yarısı ${range} kelime. Değişkenlik ${number(value)}; ${number(limit)} altı dikkat çeker.`,
      };
    case "variety":
      return {
        title: flagged ? "Kelime çeşitliliği alışılmadık yüksek" : "Kelime çeşitliliği olağan",
        text: `Her 100 kelimede ortalama ${number(value)} farklı kelime var; ${number(limit)} üstü dikkat çeker.`,
      };
    case "phrases":
      return {
        title: flagged ? "Kalıp ifade çok" : "Kalıp ifade olağan",
        text: `Her 1000 kelimede ${number(value)} kalıp ifade var; ${number(limit)} üstü dikkat çeker.`,
      };
  }
}

/** Ölçüm sunucuda, bu bilgisayarda yapılır. `active` değilken sorulmaz. */
export function useUsage(document: DocumentDetail | null, active: boolean) {
  const [usage, setUsage] = useState<Usage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [chosen, setChosen] = useState<number | null>(null);
  const id = document?.id;

  // Bölümler değişince ölçülen metin de değişir.
  useEffect(() => {
    setError(null);
    if (!active || id === undefined) return;
    let current = true;
    fetchUsage(id).then(
      (value) => current && setUsage(value),
      (reason: unknown) => current && setError(messageOf(reason)),
    );
    return () => {
      current = false;
    };
  }, [active, id, document?.sections, document?.title]);

  const sections = usage?.sections ?? [];
  // Açılışta düzeyi en yüksek bölüm gösterilir.
  const section =
    sections.find((item) => item.start === chosen) ??
    (["high", "medium", "low", null] as const)
      .map((level) => sections.find((item) => item.level === level))
      .find(Boolean);
  return { usage, error, section, choose: setChosen };
}

export function UsagePanel({
  usage,
  error,
  section,
  focus,
  onChoose,
  onFocus,
}: {
  usage: Usage | null;
  error: string | null;
  section: SectionUsage | undefined;
  /** Metinde bakılan kalıbın yeri */
  focus: number | null;
  onChoose: (start: number) => void;
  onFocus: (place: TextRange) => void;
}) {
  const flagged = section?.signs.filter((sign) => sign.flagged).length ?? 0;
  return (
    <>
      <h2 tabIndex={-1}>Yazım biçimi yapay zekâ metnine ne kadar benziyor?</h2>
      <div className="notice">
        <p>
          <strong>Bu deneysel bir tahmindir, kanıt değildir.</strong> İnsan yazısı yüksek, yapay
          zekâ yazısı düşük çıkabilir. Kimseyi suçlamak için kullanılamaz.
        </p>
      </div>
      {error && (
        <p className="notice error" role="alert">
          {error}
        </p>
      )}
      {!usage && !error && <p role="status">Bölümler ölçülüyor…</p>}
      {usage && !usage.supported && (
        <p>Ölçüm yalnızca Türkçe belgelerde yapılır, çünkü sınırlar Türkçe metinlerle belirlendi.</p>
      )}
      {usage?.supported && !section && <p>Belgede ölçülecek bölüm bulunamadı.</p>}
      {usage && section && (
        <>
          <ul className="card card-list" aria-label="Bölümler">
            {usage.sections.map((item) => {
              const { name, color } = LEVELS[item.level ?? "none"];
              return (
                <li key={item.start}>
                  <button
                    type="button"
                    aria-pressed={item === section}
                    onClick={() => onChoose(item.start)}
                  >
                    <span>
                      {item.heading}
                      <small className="muted">
                        {" "}
                        {item.words.toLocaleString("tr-TR")} kelime
                      </small>
                    </span>
                    <span className={`state ${color}`}>{name}</span>
                  </button>
                </li>
              );
            })}
          </ul>
          <section className="card usage-signs" aria-live="polite">
            <h3>{section.heading}</h3>
            {section.level === null ? (
              <p>
                Bölümde ölçülebilen {section.words} kelime var. {usage.min_words} kelimeden kısa
                metinde ölçüm güvenilir olmadığı için düzey üretilmedi.
              </p>
            ) : (
              <>
                <p>
                  3 göstergeden {flagged} tanesi dikkat çekiyor.
                </p>
                <ul>
                  {section.signs.map((sign) => {
                    const { title, text } = explain(sign, section);
                    return (
                      <li key={sign.key}>
                        <span className={`state ${sign.flagged ? "source-missing" : "source-active"}`}>
                          {sign.flagged ? "Dikkat" : "Olağan"}
                        </span>{" "}
                        <strong>{title}</strong>
                        <p className="small">{text}</p>
                        {sign.key === "phrases" && section.phrases.length > 0 && (
                          <details open={sign.flagged}>
                            <summary>Kalıpları gör</summary>
                            <div className="claim-actions">
                              {section.phrases.map(({ phrase, places }) => {
                                const now = places.findIndex((place) => place.start === focus);
                                return (
                                  <button
                                    key={phrase}
                                    type="button"
                                    className="button small"
                                    aria-pressed={now >= 0}
                                    title="Metinde sırayla gösterir"
                                    onClick={() => onFocus(places[(now + 1) % places.length]!)}
                                  >
                                    {phrase}{" "}
                                    {now >= 0 ? `${now + 1} / ${places.length}` : places.length}
                                  </button>
                                );
                              })}
                            </div>
                          </details>
                        )}
                      </li>
                    );
                  })}
                </ul>
              </>
            )}
          </section>
          {flagged > 0 && (
            <section className="card">
              <h3>Ne yapmalı?</h3>
              <p>
                Bölümü yeniden okuyun, kalıpları kendi sözlerinizle yazın. Yapay zekâ kullandıysanız
                bunu kurumunuzun istediği biçimde belirtin.
              </p>
            </section>
          )}
          <p className="muted small">
            Ölçüm bu bilgisayarda yapıldı, metin hiçbir yere gönderilmedi. Özet, kaynakça, ekler ve
            doğrudan alıntılar ölçülmedi. Sınırlar 2020-2021 tarihli altı Türkçe makaleyle
            belirlendi.
          </p>
        </>
      )}
    </>
  );
}
