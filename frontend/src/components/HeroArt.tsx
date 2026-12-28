import { Pause, Play } from "lucide-react";
import { useState, type CSSProperties } from "react";

const GREEN = "#c9e6bb";
const YELLOW = "#ffd23e";
const RED = "#f9c4ba";
const CHECK = "m-7 0 5 5 9-10";
const WARNING = "M0-8V2M0 7.5v.5";
const CROSS = "m-6-6 12 12M6-6-6 6";

const ROWS: [color: string, icon: string, width: number][] = [
  [GREEN, CHECK, 218],
  [YELLOW, WARNING, 190],
  [RED, CROSS, 210],
  [GREEN, CHECK, 176],
];

/**
 * Sayfayı satır satır denetleyen büyüteç; hareketleri home.css içindedir.
 * İşletim sisteminde animasyonlar kapalıyken de oynar, bu yüzden durdurma düğmesi vardır.
 */
export function HeroArt() {
  const [paused, setPaused] = useState(false);
  return (
    <div className={paused ? "hero-art paused" : "hero-art"}>
      <svg viewBox="0 0 560 600" aria-hidden focusable="false">
        <g transform="rotate(2.5 280 300)">
          <rect x="92" y="52" width="400" height="510" rx="3" fill="#e8b23a" />
          <rect x="76" y="36" width="400" height="510" rx="3" fill="#fbf8ef" stroke="#1b1712" strokeWidth="2.5" />
          <path d="M116 88h210" stroke="#1b1712" strokeWidth="18" />
          <path d="M116 124h316M116 146h292M116 168h232" stroke="#cfc4ac" strokeWidth="8" />
          {ROWS.map(([color, icon, width], index) => {
            const y = 232 + index * 78;
            return (
              <g key={y} style={{ "--row": index } as CSSProperties}>
                <rect className="art-mark" x="108" y={y - 16} width={width + 16} height="32" fill={color} />
                <path d={`M116 ${y}h${width}`} stroke="#1b1712" strokeWidth="8" />
                <path d={`M116 ${y + 28}h${width - 60}`} stroke="#cfc4ac" strokeWidth="8" />
                <g transform={`translate(424 ${y})`}>
                  <g className="art-badge">
                    <circle r="18" fill={color} stroke="#1b1712" strokeWidth="2.5" />
                    <path d={icon} fill="none" stroke="#1b1712" strokeWidth="3.5" strokeLinecap="round" />
                  </g>
                </g>
              </g>
            );
          })}
          <g className="art-lens">
            <path d="m27 27 50 50" stroke="#1b1712" strokeWidth="19" strokeLinecap="round" />
            <path d="m36 36 41 41" stroke="#e8b23a" strokeWidth="12" strokeLinecap="round" />
            <circle r="36" fill="#fff" fillOpacity=".35" stroke="#1b1712" strokeWidth="7" />
            <path d="M-20-8A22 22 0 0 1-6-21" fill="none" stroke="#fff" strokeWidth="5" strokeLinecap="round" />
          </g>
        </g>
      </svg>
      <button
        type="button"
        aria-label={paused ? "Animasyonu oynat" : "Animasyonu durdur"}
        title={paused ? "Animasyonu oynat" : "Animasyonu durdur"}
        onClick={() => setPaused(!paused)}
      >
        {paused ? <Play size={18} aria-hidden /> : <Pause size={18} aria-hidden />}
      </button>
    </div>
  );
}
