import type { KeyboardEvent } from "react";

export type PanelTab = "findings" | "sources" | "claims" | "style" | "institution" | "ai" | "usage" | "document";

const TABS: [PanelTab, string][] = [
  ["findings", "Bulgular"],
  ["sources", "Kaynaklar"],
  ["claims", "İddialar"],
  ["style", "Stil"],
  ["institution", "Kurum"],
  ["ai", "Yapay zekâ"],
  ["usage", "YZ analizi"],
  ["document", "Belge"],
];

/** Sağ panelin bölümleri. Ok tuşlarıyla da gezilir. */
export function PanelTabs({
  value,
  findingCount,
  ruleCount,
  documentNeedsAttention,
  onChange,
}: {
  value: PanelTab;
  findingCount: number;
  /** Uyulmayan kurum kuralları */
  ruleCount: number;
  documentNeedsAttention: boolean;
  onChange: (tab: PanelTab) => void;
}) {
  function move(event: KeyboardEvent<HTMLDivElement>) {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (!step) return;
    event.preventDefault();
    const index = TABS.findIndex(([tab]) => tab === value);
    const next = (index + step + TABS.length) % TABS.length;
    onChange(TABS[next]![0]);
    (event.currentTarget.children[next] as HTMLElement).focus();
  }

  return (
    <div className="tabs" role="tablist" aria-label="Panel bölümleri" onKeyDown={move}>
      {TABS.map(([tab, name]) => (
        <button
          key={tab}
          type="button"
          role="tab"
          id={`sekme-${tab}`}
          aria-selected={tab === value}
          aria-controls="panel-icerigi"
          tabIndex={tab === value ? 0 : -1}
          onClick={() => onChange(tab)}
        >
          {name}
          {tab === "findings" && findingCount > 0 && <span className="count">{findingCount}</span>}
          {tab === "institution" && ruleCount > 0 && <span className="count">{ruleCount}</span>}
          {tab === "document" && documentNeedsAttention && (
            <span className="count">
              <span aria-hidden>!</span>
              <span className="visually-hidden">uyarı var</span>
            </span>
          )}
        </button>
      ))}
    </div>
  );
}
