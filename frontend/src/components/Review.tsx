import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  addSection,
  chooseProfile,
  clearTitle,
  fetchAudit,
  fetchConversion,
  fetchDocument,
  ignoreLine,
  messageOf,
  removeSection,
  restoreLine,
  saveTextView,
  setSectionRole,
  setTitle,
  startVerification,
  type Conversion,
  type DocumentDetail,
  type OverviewFinding,
  type RuleResult,
  type Section,
  type TextRange,
  type TextView,
} from "../api/client";
import { makeSlicer, ROLE_LABELS } from "../text";
import { AiPanel, isSameFocus, useAiTasks, type AiFocus } from "./AiPanel";
import {
  findingKey,
  FindingPanel,
  isRuleFinding,
  SEVERITY_LABELS,
  sourceColor,
  sourceLabel,
  SourcesPanel,
} from "./AuditPanel";
import { claimRows, ClaimsPanel, useClaims, type ClaimRow } from "./ClaimsPanel";
import { ConversionPanel, ConvertedEntry, VIEW_NAMES } from "./ConversionPanel";
import { DocumentPanel } from "./DocumentPanel";
import {
  AUTO,
  EditGuide,
  FindGuide,
  HeadingEditor,
  LineEditor,
  TitleEditor,
} from "./EditPanels";
import { GeneralAuditDialog } from "./GeneralAudit";
import { InstitutionPanel, isAiRule, useRuleReport, type RuleFocus } from "./InstitutionPanel";
import {
  applyFilter,
  NO_FILTER,
  OverviewPanel,
  useOverview,
  type FindingFilter,
} from "./OverviewPanel";
import { PanelTabs, type PanelTab } from "./PanelTabs";
import { Sidebar } from "./Sidebar";
import { UsagePanel, useUsage } from "./UsagePanel";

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
  /** `place`: kural birden çok yerde bozulduysa bakılan yer */
  | { kind: "finding"; key: string; place: number }
  | { kind: "edit" }
  | { kind: "find"; role: string }
  | { kind: "heading"; start: number }
  | { kind: "line"; range: TextRange; find: string | null }
  | { kind: "title"; value: string; from: "view" | "edit" };

export function Review({
  id,
  appName,
  initialTab = "findings",
}: {
  id: number;
  appName: string;
  initialTab?: PanelTab;
}) {
  const [detail, setDetail] = useState<DocumentDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [mode, setMode] = useState<Mode>({ kind: "view" });
  const [tab, setTab] = useState(initialTab);
  const [filter, setFilter] = useState<FindingFilter>(NO_FILTER);
  /** Eksik denetimlerin onay penceresi açık */
  const [running, setRunning] = useState(false);
  const [ruleFocus, setRuleFocus] = useState<RuleFocus | null>(null);
  const [aiFocus, setAiFocus] = useState<AiFocus | null>(null);
  /** Metinde bakılan iddia */
  const [claimFocus, setClaimFocus] = useState<string | null>(null);
  /** YZ analizinde bakılan kalıp ifadenin yeri */
  const [phraseFocus, setPhraseFocus] = useState<number | null>(null);
  const [conversion, setConversion] = useState<Conversion | null>(null);
  const [conversionError, setConversionError] = useState<string | null>(null);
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
  const step =
    mode.kind === "heading"
      ? `heading-${mode.start}`
      : mode.kind === "finding"
        ? mode.key
        : mode.kind;
  const lastStep = useRef(step);
  useEffect(() => {
    if (step !== lastStep.current) {
      lastStep.current = step;
      panel.current?.querySelector<HTMLElement>("h2")?.focus({ preventScroll: true });
      panel.current?.scrollTo?.({ top: 0 });
    }
  }, [step]);

  // Doğrulama sunucuda sürer; bitene kadar durumu sorulur.
  const verifying = detail?.audit.verification?.status === "running";
  useEffect(() => {
    if (!verifying) return;
    let current = true;
    let timer: ReturnType<typeof setTimeout>;
    const poll = () => {
      timer = setTimeout(() => {
        fetchAudit(id).then(
          (audit) => {
            if (!current) return;
            setDetail((old) => old && { ...old, audit });
            poll();
          },
          (reason: unknown) => {
            if (!current) return;
            setError(messageOf(reason));
            poll();
          },
        );
      }, 1000);
    };
    poll();
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [id, verifying]);

  // Bulgular ve bölümler özgün metne göredir; IEEE'de numaralar değişmiş olabilir.
  const textView =
    mode.kind === "view" && !ruleFocus && !aiFocus && !claimFocus && phraseFocus === null && detail?.audit.references.length
      ? detail.text_view
      : "original";

  // Bölümler değişince kaynakça da değişmiş olabilir; dönüşüm yeniden istenir.
  const sections = detail?.sections;
  useEffect(() => {
    setConversionError(null);
    if (textView === "original" || !sections) return;
    let current = true;
    fetchConversion(id, textView).then(
      (value) => current && setConversion(value),
      (reason: unknown) => current && setConversionError(messageOf(reason)),
    );
    return () => {
      current = false;
    };
  }, [id, textView, sections]);

  const rules = useRuleReport(detail, tab === "institution" || tab === "ai");
  const ai = useAiTasks(detail, tab === "ai");
  const claims = useClaims(detail, tab === "claims");
  const usage = useUsage(detail, tab === "usage");
  const { overview, error: overviewError, reload } = useOverview(detail, tab === "findings");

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
              <a href="#/belgeler">Belgelere dön</a>
            </div>
          ) : (
            <p role="status">Belge açılıyor…</p>
          )}
        </main>
      </div>
    );
  }

  const ruleFindings = detail.audit.findings.filter(isRuleFinding);
  const { audit } = detail;
  // Süzgeç hem listeyi hem metindeki işaretleri hem de "Sonraki bulgu" sırasını belirler.
  const findings = applyFilter(overview?.findings ?? [], filter);
  const selected =
    mode.kind === "finding"
      ? findings.find((item) => findingKey(item) === mode.key)
      : undefined;
  // Yeniden denetimde kaybolan bulgu listeye döndürür.
  const viewing = mode.kind === "view" || (mode.kind === "finding" && !selected);
  const editing = !viewing && mode.kind !== "finding";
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

  const converted = conversion?.style === textView ? conversion : null;

  function open(next: Mode) {
    setNotice(null);
    setError(null);
    setRuleFocus(null);
    setAiFocus(null);
    setClaimFocus(null);
    setPhraseFocus(null);
    setMode(next);
  }

  function showPlace(focus: RuleFocus) {
    setAiFocus(null);
    setRuleFocus(focus);
    scrollToMark(focus.places[focus.index]!.start);
  }

  /** Seçimi hemen gösterir, belgeyle birlikte saklar. */
  function chooseView(text_view: TextView) {
    setError(null);
    setDetail((old) => old && { ...old, text_view });
    saveTextView(id, text_view).catch((reason: unknown) => setError(messageOf(reason)));
  }

  function openTab(next: PanelTab) {
    open({ kind: "view" });
    setTab(next);
    panel.current?.scrollTo?.({ top: 0 });
  }

  function goTo(item: Section) {
    setActive(item.start);
    document.getElementById(`bolum-${item.start}`)?.scrollIntoView();
  }

  function showFinding(finding: OverviewFinding, place = 0) {
    setTab("findings");
    open({ kind: "finding", key: findingKey(finding), place });
  }

  function openFinding(finding: OverviewFinding, place = 0) {
    showFinding(finding, place);
    const start = finding.evidence.places?.[place]?.[0] ?? finding.start;
    if (start !== null) scrollToMark(start);
  }

  /** Görünüm özgüne dönüyorsa hedef ancak yeniden çizilince oluşur. */
  function scrollToMark(start: number) {
    setTimeout(() => {
      const target = document.querySelector(`[data-start="${start}"]`);
      target?.scrollIntoView({ block: "center" });
    });
  }

  /** Metni atıfların seçilen stildeki hâliyle gösterir. */
  function restyled(range: TextRange, result: Conversion) {
    const pieces = [];
    let position = range.start;
    for (const item of result.citations) {
      if (item.start < position || item.end > range.end) continue;
      pieces.push(slice({ start: position, end: item.start }));
      pieces.push(
        item.converted ? (
          <span key={item.start} className="restyled" title={`Özgün metinde: ${item.original}`}>
            {item.text}
          </span>
        ) : (
          // Not görünür: IEEE'de eski numara yeni bir kaynağın numarasıyla aynı olabilir.
          <span key={item.start} className="not-restyled">
            {item.original}
            <small> (dönüştürülmedi)</small>
          </span>
        ),
      );
      position = item.end;
    }
    pieces.push(slice({ start: position, end: range.end }));
    return pieces;
  }

  /** Kaynaklar sekmesinde her kayıt durumunun rengini alır. */
  const checked = !!audit.verification && !verifying;
  const sources =
    tab === "sources" && !editing
      ? audit.references.map((item) => ({
          start: item.start,
          end: item.end,
          selected: false,
          className: `source ${sourceColor(item)}`,
          title: sourceLabel(item, checked),
          onSelect: () => document.getElementById(`kaynak-${item.start}`)?.focus(),
        }))
      : [];

  // Kaynakçanın sırası değiştiği için kayıtlar tek liste olarak ilk kaydın yerine konur.
  let listed = false;
  function renderRestyled(range: TextRange, result: Conversion) {
    const isEntry = result.references.some(
      (item) => item.start < range.end && item.end > range.start,
    );
    if (!isEntry) {
      return (
        <p key={range.start} data-start={range.start}>
          {restyled(range, result)}
        </p>
      );
    }
    if (listed) return null;
    listed = true;
    return (
      <div key={range.start} className="restyled-list">
        {result.references.map((item) => {
          const source = sources.find((mark) => mark.start === item.start);
          return (
            <p
              key={item.start}
              data-start={item.start}
              className={source?.className ?? (item.converted ? "converted" : "not-converted")}
              title={source?.title}
            >
              <ConvertedEntry item={item} />
            </p>
          );
        })}
      </div>
    );
  }

  /** Seçilen kuruma uymayan yerler; seçili kuralın yerleri önceliklidir. */
  function ruleMarks(included: (item: RuleResult) => boolean = () => true) {
    const isHeading = ({ start }: TextRange) =>
      start === detail!.title_range?.start ||
      detail!.sections.some((item) => item.heading !== null && item.start === start);
    const all = (rules.report?.results ?? [])
      .filter((item) => item.status === "failed" && included(item))
      .flatMap((item) =>
        item.places.map((place, index) => ({
          ...place,
          active: ruleFocus?.ruleId === item.rule_id,
          selected: ruleFocus?.ruleId === item.rule_id && ruleFocus.index === index,
          // Paragraf biçimi bütün metni boyardı; yalnızca kural seçilince işaretlenir.
          wide: item.rule_type === "paragraph_format" && !isHeading(place),
          title: item.message,
          onSelect: () => {
            setAiFocus(null);
            setRuleFocus({ ruleId: item.rule_id!, places: item.places, index });
          },
        })),
      );
    const chosen = all.filter((item) => item.active);
    const others = all.filter(
      (item) =>
        !item.active &&
        !item.wide &&
        !chosen.some((other) => other.start < item.end && other.end > item.start),
    );
    return [...chosen, ...others].sort((a, b) => a.start - b.start);
  }

  /** Bulguların yerleri. Çakışan yerlerde seçilen, yoksa daha önemli olan işaretlenir. */
  const findingMarks = () => {
    const current = selected && findingKey(selected);
    const chosen = findings.filter((item) => findingKey(item) === current);
    const others = findings.filter(
      // Paragraf biçimi bütün metni boyardı; yalnızca seçilince işaretlenir.
      (item) => findingKey(item) !== current && item.code !== "rule_paragraph_format",
    );
    const marks: Mark[] = [];
    for (const finding of [...chosen, ...others]) {
      const active = finding === selected;
      const { start, end } = finding;
      const places = finding.evidence.places ?? (start !== null && end !== null ? [[start, end]] : []);
      places.forEach(([from, to], index) => {
        const mark = {
          start: from!,
          end: to!,
          selected: active && mode.kind === "finding" && mode.place === index,
          severity: finding.severity,
          title: `${SEVERITY_LABELS[finding.severity]}: ${finding.message}`,
          onSelect: () => showFinding(finding, index),
        };
        if (!marks.some((other) => other.start < mark.end && other.end > mark.start)) {
          marks.push(mark);
        }
      });
    }
    return marks.sort((a, b) => a.start - b.start);
  };

  function chooseAi(focus: AiFocus) {
    setRuleFocus(null);
    setAiFocus(focus);
  }

  /** Hazır soruların ve kurumun yapay zekâ kurallarının bulduğu yerler */
  const aiMarks = () =>
    [
      ...(ai.tasks ?? [])
      .flatMap(({ key, options }) =>
        options.flatMap(({ section, items }) =>
          (items ?? []).flatMap((item, index) => {
            const focus = { key, section, index };
            const chosen = isSameFocus(aiFocus, focus);
            if (!item.place || (item.status === "good" && !chosen)) return [];
            const title = `Yapay zekâ yorumu: ${item.note}`;
            return { ...item.place, selected: chosen, title, onSelect: () => chooseAi(focus) };
          }),
        ),
      ),
      ...ruleMarks(isAiRule),
    ]
      // Çakışan yerlerde seçilen öğe görünür.
      .filter(
        (item, _, all) =>
          item.selected ||
          !all.some((other) => other.selected && other.start < item.end && other.end > item.start),
      )
      .sort((a, b) => a.start - b.start);

  /** Bakılması gereken iddialar; destekleniyorsa veya sonuç yoksa yalnızca seçilince işaretlenir. */
  const claimMarks = () => {
    const all = claimRows(claims.claims)
      .filter(
        ({ key, kind }) =>
          key === claimFocus || ["contradicts", "partial", "uncited"].includes(kind),
      )
      .map((row) => ({
        start: row.start,
        end: row.end,
        selected: row.key === claimFocus,
        title: `${row.name}: ${row.reason}`,
        onSelect: () => setClaimFocus(row.key),
      }));
    // Aynı cümlenin birkaç kaynağı varsa seçilen, yoksa en önemli sonuç görünür.
    return all.sort((a, b) => a.start - b.start || Number(b.selected) - Number(a.selected));
  };

  function showClaim(row: ClaimRow) {
    setClaimFocus(row.key);
    scrollToMark(row.start);
  }

  /** Seçilen bölümün kalıp ifadeleri; olağan sayıdaysa yalnızca bakılan işaretlenir. */
  const phraseMarks = () => {
    const many = usage.section?.signs.some((sign) => sign.key === "phrases" && sign.flagged);
    return (usage.section?.phrases ?? [])
      .flatMap(({ phrase, places }) => places.map((place) => ({ ...place, phrase })))
      .filter(({ start }) => many || start === phraseFocus)
      .map(({ start, end, phrase }) => ({
        start,
        end,
        selected: start === phraseFocus,
        title: `Kalıp ifade: ${phrase}`,
        onSelect: () => setPhraseFocus(start),
      }))
      .sort((a, b) => a.start - b.start);
  };

  interface Mark extends TextRange {
    selected: boolean;
    className?: string;
    /** Bulgunun önem derecesi; zemin rengini belirler */
    severity?: OverviewFinding["severity"];
    title: string;
    onSelect: () => void;
  }

  // Her sekme kendi hatalarını, Kaynaklar ise kayıtların durumunu işaretler.
  const marks: Mark[] = editing
    ? []
    : tab === "findings"
      ? findingMarks()
      : tab === "institution"
        ? ruleMarks()
        : tab === "ai"
          ? aiMarks()
          : tab === "claims"
            ? claimMarks()
            : tab === "usage"
              ? phraseMarks()
              : sources;

  /** Metni işaretleriyle birlikte gösterir. */
  function marked(range: TextRange) {
    if (converted) return restyled(range, converted);
    const pieces = [];
    let position = range.start;
    for (const mark of marks) {
      const start = Math.max(mark.start, range.start);
      const end = Math.min(mark.end, range.end);
      // Aynı yerdeki ikinci bulgu yeni işaret eklemez; "Sonraki bulgu" ile görülür.
      if (start < position || end <= start) continue;
      pieces.push(slice({ start: position, end: start }));
      pieces.push(
        <mark
          key={start}
          data-start={mark.start}
          className={
            mark.className ??
            ([mark.severity, mark.selected && "selected"]
              .filter(Boolean)
              .join(" ") ||
              undefined)
          }
          role="button"
          tabIndex={0}
          aria-pressed={mark.className ? undefined : mark.selected}
          title={mark.title}
          onClick={mark.onSelect}
          onKeyDown={(event) => {
            if (event.key !== "Enter" && event.key !== " ") return;
            event.preventDefault();
            mark.onSelect();
          }}
        >
          {slice({ start, end })}
        </mark>,
      );
      position = end;
    }
    pieces.push(slice({ start: position, end: range.end }));
    return pieces;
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

  /** Yanlış ad seçilmişse satırı bırakır; `then` satıra yeni görevini verir. */
  const releaseTitle = (
    range: TextRange,
    text: string,
    next: Mode,
    then?: () => Promise<DocumentDetail>,
    undoThen?: () => Promise<DocumentDetail>,
  ) =>
    apply(
      async () => {
        const cleared = await clearTitle(id);
        return then ? then() : cleared;
      },
      {
        text: `“${slice(range)}” ${text}`,
        undo: async () => {
          await undoThen?.();
          return setTitle(id, detail.title);
        },
      },
      next,
    );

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
      <h1>{detail.title_range ? marked(detail.title_range) : detail.title}</h1>
      {editing && mode.kind !== "title" && (
        <button
          type="button"
          className="button small"
          aria-label={`Düzenle: ${detail.title}`}
          onClick={() => open({ kind: "title", value: detail.title, from: "edit" })}
        >
          Düzenle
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
    if (!editing || !isCandidate(item, range)) {
      if (converted) return renderRestyled(range, converted);
      return (
        <p key={range.start} data-start={range.start}>
          {marked(range)}
        </p>
      );
    }
    const chosen =
      (mode.kind === "line" && mode.range.start === range.start) ||
      (mode.kind === "title" && mode.value === text);
    const label = mode.kind === "find" || mode.kind === "title" ? "Bu satır" : "Seç";
    return (
      <div key={range.start} className={`line choice${chosen ? " selected" : ""}`}>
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

  /** Bölüm başlığını bulgu işaretiyle birlikte gösterir. */
  const markedHeading = (item: Section) => {
    const end = item.start + Array.from(item.heading ?? "").length;
    return marked({ start: item.start, end });
  };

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
      <Sidebar appName={appName} />
      <main className="review">
        {/* Dönüşüm renkleri yalnızca Stil sekmesinde: Kaynaklar'da yeşil ve kırmızı başka şey anlatır. */}
        <article
          className={tab === "style" ? "paper show-conversion" : "paper"}
          lang={detail.language ?? undefined}
        >
          {converted && textView !== "original" ? (
            <div className="view-bar" lang="tr">
              <span>
                <strong>{VIEW_NAMES[textView]} görünümü.</strong> Hatalar özgün metinde işaretlenir.
              </span>
              <button
                type="button"
                className="button small"
                onClick={() => chooseView("original")}
              >
                Özgün metne dön
              </button>
            </div>
          ) : (
            <p className="muted" lang="tr">
              Burada belgenin metni gösterilir, özgün biçimi değil.
            </p>
          )}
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
                      <strong>{marked(inlineHeading(item)!)}</strong>
                      {marked(item.paragraphs[0]!)}
                    </p>
                  ) : (
                    <h2>{markedHeading(item)}</h2>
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
          aria-label={editing ? "Düzenleme" : "Bulgular ve belge bilgileri"}
        >
          {!editing && (
            <PanelTabs
              value={tab}
              findingCount={(overview ?? audit).findings.length}
              ruleCount={ruleFindings.length}
              documentNeedsAttention={!detail.title_found || detail.warnings.length > 0}
              onChange={openTab}
            />
          )}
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
              line={detail.title_range && slice(detail.title_range)}
              hasLines={hasLines}
              busy={busy}
              onChange={(value) => setMode({ ...mode, value })}
              onSave={(title) => void saveTitle(title, mode.from)}
              onHeading={() => {
                const range = detail.title_range!;
                void releaseTitle(range, "artık belgenin adı değil. Bölümün türünü seçin.", {
                  kind: "line",
                  range,
                  find: null,
                });
              }}
              onText={() =>
                void releaseTitle(detail.title_range!, "artık normal metin.", { kind: "edit" })
              }
              onIgnore={() => {
                const range = detail.title_range!;
                void releaseTitle(
                  range,
                  "yok sayılıyor.",
                  { kind: "edit" },
                  () => ignoreLine(id, range.start),
                  () => restoreLine(id, range.start),
                );
              }}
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
          {!editing && (
            <div id="panel-icerigi" role="tabpanel" aria-labelledby={`sekme-${tab}`}>
              {selected && (
                <FindingPanel
                  finding={selected}
                  reference={audit.references.find((item) => item.start === selected.start)}
                  position={findings.indexOf(selected) + 1}
                  total={findings.length}
                  place={mode.kind === "finding" ? mode.place : 0}
                  onPlace={(index) => openFinding(selected, index)}
                  onTab={openTab}
                  onBack={() => open({ kind: "view" })}
                  onEditHeading={() => open({ kind: "edit" })}
                  onNext={() =>
                    openFinding(findings[(findings.indexOf(selected) + 1) % findings.length]!)
                  }
                />
              )}
              {viewing && tab === "findings" && (
                <OverviewPanel
                  document={detail}
                  overview={overview}
                  error={overviewError}
                  filter={filter}
                  textOf={slice}
                  onFilter={setFilter}
                  onSelect={(finding) => openFinding(finding)}
                  onRun={() => setRunning(true)}
                  onTab={openTab}
                  onFindBibliography={() => open({ kind: "find", role: "references" })}
                />
              )}
              {viewing && tab === "sources" && (
                <SourcesPanel
                  audit={audit}
                  busy={busy}
                  textOf={slice}
                  onReference={(reference) => scrollToMark(reference.start)}
                  onVerify={() =>
                    void run(async () => ({ ...detail, audit: await startVerification(id) }))
                  }
                />
              )}
              {viewing && tab === "claims" && (
                <ClaimsPanel
                  documentId={id}
                  claims={claims.claims}
                  error={claims.error}
                  focus={claimFocus}
                  textOf={slice}
                  onFocus={showClaim}
                  onClaims={claims.replace}
                />
              )}
              {viewing &&
                tab === "style" &&
                (audit.references.length ? (
                  <ConversionPanel
                    view={textView}
                    result={converted}
                    error={conversionError}
                    onView={chooseView}
                    onBibliography={() => {
                      const first = converted?.references[0];
                      if (first) scrollToMark(first.start);
                    }}
                  />
                ) : (
                  <>
                    <h2 tabIndex={-1}>Atıf stili</h2>
                    <p>Kaynakça kaydı bulunamadığı için dönüştürme yapılamıyor.</p>
                  </>
                ))}
              {viewing && tab === "institution" && (
                <InstitutionPanel
                  document={detail}
                  report={rules.report}
                  error={rules.error}
                  busy={busy}
                  focus={ruleFocus}
                  onChoose={(profileId) => {
                    setRuleFocus(null);
                    void run(() => chooseProfile(id, profileId));
                  }}
                  onFocus={showPlace}
                  onDocument={setDetail}
                  onError={setError}
                />
              )}
              {viewing && tab === "ai" && (
                <AiPanel
                  document={detail}
                  tasks={ai.tasks}
                  error={ai.error}
                  focus={aiFocus}
                  onFocus={(focus, start) => {
                    chooseAi(focus);
                    scrollToMark(start);
                  }}
                  onAnswer={ai.replace}
                  report={rules.report}
                  reportError={rules.error}
                  ruleFocus={ruleFocus}
                  onRuleFocus={showPlace}
                  onDocument={setDetail}
                />
              )}
              {viewing && tab === "usage" && (
                <UsagePanel
                  usage={usage.usage}
                  error={usage.error}
                  section={usage.section}
                  focus={phraseFocus}
                  onChoose={(start) => {
                    setPhraseFocus(null);
                    usage.choose(start);
                    document.getElementById(`bolum-${start}`)?.scrollIntoView();
                  }}
                  onFocus={({ start }) => {
                    setPhraseFocus(start);
                    scrollToMark(start);
                  }}
                />
              )}
              {viewing && tab === "document" && (
                <DocumentPanel
                  document={detail}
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
            </div>
          )}
          {running && (
            <GeneralAuditDialog
              document={detail}
              onAnswer={ai.replace}
              onDocument={setDetail}
              onAudit={(audit) => setDetail((old) => old && { ...old, audit })}
              onDone={() => setNotice({ text: "Eksik denetimler çalıştırıldı." })}
              onClose={() => {
                setRunning(false);
                // Yarıda kesilse de alınan yanıtlar görünsün.
                reload();
              }}
            />
          )}
        </aside>
      </main>
    </div>
  );
}
