import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  addSection,
  fetchDocument,
  ignoreLine,
  messageOf,
  removeSection,
  restoreLine,
  setSectionRole,
  setTitle,
  type DocumentDetail,
  type Section,
  type TextRange,
} from "../api/client";
import { makeSlicer, ROLE_LABELS, sectionName } from "../text";
import { DocumentPanel } from "./DocumentPanel";
import {
  AUTO,
  EditGuide,
  FindGuide,
  HeadingEditor,
  LineEditor,
  TitleEditor,
} from "./EditPanels";
import { Sidebar } from "./Sidebar";

/** Bölüm başlığı olabilecek satır: kısa, cümle gibi bitmiyor ve kaynakça kaydı değil. */
const canBeHeading = (text: string) =>
  text.length <= 150 && !/[.,;:!?]$/.test(text) && !/^\[\d+\]/.test(text);

interface Notice {
  text: string;
  undo?: () => Promise<DocumentDetail>;
}

/** Sağ panelde o an yapılan iş. `find`: aranan bölümün türü. */
type Mode =
  | { kind: "view" }
  | { kind: "edit" }
  | { kind: "find"; role: string }
  | { kind: "heading"; start: number }
  | { kind: "line"; range: TextRange; find: string | null }
  | { kind: "title"; value: string; from: "view" | "edit" };

export function Review({ id, appName }: { id: number; appName: string }) {
  const [detail, setDetail] = useState<DocumentDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [mode, setMode] = useState<Mode>({ kind: "view" });
  const [active, setActive] = useState<number | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const panel = useRef<HTMLElement>(null);

  /** Sunucudaki değişikliği uygular ve dönen belgeyi gösterir. */
  const run = useCallback(async (action: () => Promise<DocumentDetail>) => {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      setDetail(await action());
      return true;
    } catch (reason) {
      setError(messageOf(reason));
      return false;
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    void run(() => fetchDocument(id));
  }, [id, run]);

  // Basılan düğme kaybolabildiği için odak yeni adımın başlığına taşınır.
  const step = mode.kind === "heading" ? `heading-${mode.start}` : mode.kind;
  useEffect(() => {
    if (step !== "view") {
      panel.current?.querySelector<HTMLElement>("h2")?.focus({ preventScroll: true });
      panel.current?.scrollTo?.({ top: 0 });
    }
  }, [step]);

  const slice = useMemo(() => makeSlicer(detail?.text ?? ""), [detail?.text]);

  if (!detail) {
    return (
      <div className="layout">
        <Sidebar appName={appName} />
        <main className="page">
          {error ? (
            <div role="alert">
              <h1>Belge açılamadı</h1>
              <p>{error}</p>
              <a href="#/">Belgelere dön</a>
            </div>
          ) : (
            <p role="status">Belge açılıyor…</p>
          )}
        </main>
      </div>
    );
  }

  const longest = Math.max(1, ...detail.sections.map((item) => item.word_count));
  const editing = mode.kind !== "view";
  const isTitle = (range: TextRange) => range.start === detail.title_range?.start;

  /** Başlıkla aynı satırda başlayan paragraf ayrıca başlık olamaz. */
  const isCandidate = (item: Section, range: TextRange) =>
    (range !== item.paragraphs[0] ||
      item.heading === null ||
      slice({ start: range.start - 1, end: range.start }) === "\n") &&
    !isTitle(range) &&
    canBeHeading(slice(range));
  const hasLines = detail.sections.some((item) =>
    item.paragraphs.some((range) => isCandidate(item, range)),
  );

  function open(next: Mode) {
    setNotice(null);
    setError(null);
    setMode(next);
  }

  function goTo(item: Section) {
    setActive(item.start);
    document.getElementById(`bolum-${item.start}`)?.scrollIntoView();
  }

  /** Değişikliği kaydeder, ne olduğunu söyler ve sonraki adıma geçer. */
  async function apply(action: () => Promise<DocumentDetail>, done: Notice, next: Mode) {
    if (await run(action)) {
      setMode(next);
      setNotice(done);
    }
  }

  function selectLine(range: TextRange) {
    if (mode.kind === "title") setMode({ ...mode, value: slice(range) });
    else {
      const find = mode.kind === "find" ? mode.role : mode.kind === "line" ? mode.find : null;
      open({ kind: "line", range, find });
    }
  }

  const saveTitle = (title: string, from: "view" | "edit") =>
    apply(
      () => setTitle(id, title),
      { text: "Belgenin adı kaydedildi.", undo: () => setTitle(id, detail.title) },
      { kind: from },
    );

  const saveRole = (item: Section, role: string) =>
    apply(
      () => setSectionRole(id, item.start, role || null),
      {
        text: `“${item.heading}” bölümünün türü “${ROLE_LABELS[role] ?? "Diğer"}” olarak kaydedildi.`,
        undo: () => setSectionRole(id, item.start, item.role),
      },
      { kind: "edit" },
    );

  const makeHeading = (range: TextRange, role: string, find: string | null) =>
    apply(
      async () => {
        const added = await addSection(id, {
          start: range.start,
          role: role === AUTO ? null : role || null,
        });
        // Sunucu boş türü başlıktan çıkarır; "Diğer" ayrıca kaydedilir.
        return role === "" ? setSectionRole(id, range.start, null) : added;
      },
      {
        text: `“${slice(range)}” bölüm başlığı oldu.`,
        undo: () => removeSection(id, range.start),
      },
      { kind: find ? "view" : "edit" },
    );

  const removeHeading = (item: Section) => {
    const heading = item.heading ?? "";
    const end = item.start + Array.from(heading).length;
    // "Özet: ..." gibi metinle aynı satırdaki başlık tek başına geri eklenemez.
    const wholeLine = end === item.end || slice({ start: end, end: end + 1 }) === "\n";
    return apply(
      () => removeSection(id, item.start),
      {
        text: `“${heading}” artık normal metin.`,
        undo: wholeLine
          ? async () => {
              await addSection(id, { start: item.start, level: item.level });
              return setSectionRole(id, item.start, item.role);
            }
          : undefined,
      },
      { kind: "edit" },
    );
  };

  const ignore = (range: TextRange) =>
    apply(
      () => ignoreLine(id, range.start),
      { text: `“${slice(range)}” yok sayılıyor.`, undo: () => restoreLine(id, range.start) },
      { kind: "edit" },
    );

  const restore = (range: TextRange) =>
    apply(
      () => restoreLine(id, range.start),
      { text: `“${slice(range)}” geri getirildi.`, undo: () => ignoreLine(id, range.start) },
      { kind: "edit" },
    );

  async function undo(action: () => Promise<DocumentDetail>) {
    if (await run(action)) {
      setMode(editing ? { kind: "edit" } : { kind: "view" });
      setNotice({ text: "Değişiklik geri alındı." });
    }
  }

  // Ad metinde bulunduysa kendi yerinde, bulunmadıysa en üstte gösterilir.
  const titleRow = (
    <div key="title" className={`line title${mode.kind === "title" ? " selected" : ""}`}>
      <h1>{detail.title}</h1>
      {editing && mode.kind !== "title" && (
        <button
          type="button"
          className="button small"
          onClick={() => open({ kind: "title", value: detail.title, from: "edit" })}
        >
          Adı değiştir
        </button>
      )}
    </div>
  );

  function renderLine(item: Section, range: TextRange, ignored: boolean) {
    const text = slice(range);
    if (isTitle(range)) return titleRow;
    if (ignored) {
      return (
        <div key={range.start} className="line ignored">
          <span>{text}</span>
          {editing ? (
            <button
              type="button"
              className="button small"
              aria-label={`Geri getir: ${text}`}
              disabled={busy}
              onClick={() => void restore(range)}
            >
              Geri getir
            </button>
          ) : (
            <span className="visually-hidden">(yok sayılıyor)</span>
          )}
        </div>
      );
    }
    if (!editing || !isCandidate(item, range)) return <p key={range.start}>{text}</p>;
    const selected =
      (mode.kind === "line" && mode.range.start === range.start) ||
      (mode.kind === "title" && mode.value === text);
    const label = mode.kind === "find" || mode.kind === "title" ? "Bu satır" : "Seç";
    return (
      <div key={range.start} className={`line choice${selected ? " selected" : ""}`}>
        <span>{text}</span>
        <button
          type="button"
          className="button small"
          aria-label={`${label}: ${text}`}
          disabled={busy}
          onClick={() => selectLine(range)}
        >
          {label}
        </button>
      </div>
    );
  }

  /** "Anahtar Kelimeler: ..." gibi, metniyle aynı satırda duran başlığın uzunluğu kadar aralık */
  const inlineHeading = (item: Section): TextRange | null => {
    const first = item.paragraphs[0];
    if (item.heading === null || !first) return null;
    return slice({ start: first.start - 1, end: first.start }) === "\n"
      ? null
      : { start: item.start, end: first.start };
  };

  const edited =
    mode.kind === "heading" ? detail.sections.find((item) => item.start === mode.start) : undefined;

  return (
    <div className="layout">
      <Sidebar appName={appName}>
        <nav className="map" aria-label="Belge haritası">
          {detail.sections.map((item) => (
            <button
              key={item.start}
              type="button"
              className={`level-${Math.min(item.level, 3)}`}
              aria-pressed={item.start === active}
              onClick={() => goTo(item)}
            >
              {sectionName(item)}
              <span
                className="bar"
                style={{ width: `${Math.max(4, (item.word_count / longest) * 100)}%` }}
              />
            </button>
          ))}
        </nav>
      </Sidebar>
      <main className="review">
        <article className="paper" lang={detail.language ?? undefined}>
          <p className="muted" lang="tr">
            Burada belgenin metni gösterilir, özgün biçimi değil.
          </p>
          {!detail.title_range && titleRow}
          {detail.sections.map((item) => (
            <section key={item.start} id={`bolum-${item.start}`}>
              {item.heading !== null && (
                <div
                  className={`line heading${
                    (editing ? edited === item : active === item.start) ? " selected" : ""
                  }`}
                >
                  {inlineHeading(item) ? (
                    <p>
                      <strong>{slice(inlineHeading(item)!)}</strong>
                      {slice(item.paragraphs[0]!)}
                    </p>
                  ) : (
                    <h2>{item.heading}</h2>
                  )}
                  {editing && (
                    <button
                      type="button"
                      className="button small"
                      aria-label={`Düzenle: ${item.heading}`}
                      onClick={() => open({ kind: "heading", start: item.start })}
                    >
                      Düzenle
                    </button>
                  )}
                </div>
              )}
              {[
                ...item.paragraphs.slice(inlineHeading(item) ? 1 : 0).map((range) => ({ range, ignored: false })),
                ...item.ignored.map((range) => ({ range, ignored: true })),
              ]
                .sort((a, b) => a.range.start - b.range.start)
                .map(({ range, ignored }) => renderLine(item, range, ignored))}
            </section>
          ))}
        </article>
        <aside
          ref={panel}
          className="evidence"
          aria-label={editing ? "Düzenleme" : "Belge bilgileri"}
        >
          {error && (
            <p className="notice error" role="alert">
              {error}
            </p>
          )}
          <div role="status">
            {notice && (
              <p className="notice done">
                <span>{notice.text}</span>
                {notice.undo && (
                  <button type="button" disabled={busy} onClick={() => void undo(notice.undo!)}>
                    Geri al
                  </button>
                )}
              </p>
            )}
          </div>
          {mode.kind === "edit" && <EditGuide onDone={() => open({ kind: "view" })} />}
          {mode.kind === "find" && (
            <FindGuide
              role={mode.role}
              hasLines={hasLines}
              onCancel={() => open({ kind: "view" })}
            />
          )}
          {mode.kind === "title" && (
            <TitleEditor
              value={mode.value}
              hasLines={hasLines}
              busy={busy}
              onChange={(value) => setMode({ ...mode, value })}
              onSave={(title) => void saveTitle(title, mode.from)}
              onCancel={() => open({ kind: mode.from })}
            />
          )}
          {edited && (
            <HeadingEditor
              key={edited.start}
              section={edited}
              busy={busy}
              onSave={(role) => void saveRole(edited, role)}
              onRemove={() => void removeHeading(edited)}
              onCancel={() => open({ kind: "edit" })}
            />
          )}
          {mode.kind === "line" && (
            <LineEditor
              key={mode.range.start}
              line={slice(mode.range)}
              wantedRole={mode.find}
              busy={busy}
              onAdd={(role) => void makeHeading(mode.range, role, mode.find)}
              onIgnore={() => void ignore(mode.range)}
              onCancel={() =>
                open(mode.find ? { kind: "find", role: mode.find } : { kind: "edit" })
              }
            />
          )}
          {mode.kind === "view" && (
            <DocumentPanel
              document={detail}
              busy={busy}
              run={run}
              onEdit={() => open({ kind: "edit" })}
              onFind={(role) => open({ kind: "find", role })}
              onTitle={() =>
                open({
                  kind: "title",
                  value: detail.title_found ? detail.title : "",
                  from: "view",
                })
              }
              onSelect={goTo}
              onError={setError}
            />
          )}
        </aside>
      </main>
    </div>
  );
}
