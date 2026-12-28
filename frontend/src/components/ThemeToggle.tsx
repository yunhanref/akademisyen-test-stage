import { Moon, Sun } from "lucide-react";
import { useState } from "react";

/** Açık ve karanlık mod arasında geçer. İlk değeri index.html belirler. */
export function ThemeToggle() {
  const [dark, setDark] = useState(() => document.documentElement.dataset.theme === "dark");
  const label = dark ? "Açık mod" : "Karanlık mod";
  const Icon = dark ? Sun : Moon;

  function toggle() {
    const theme = dark ? "light" : "dark";
    document.documentElement.dataset.theme = theme;
    try {
      localStorage.setItem("theme", theme);
    } catch {
      // Tarayıcı kaydetmeye izin vermiyorsa seçim bu sayfada geçerli olur.
    }
    setDark(!dark);
  }

  return (
    <button
      type="button"
      className="nav-link theme-toggle"
      aria-label={label}
      title={label}
      onClick={toggle}
    >
      <Icon size={20} aria-hidden />
      <span>{label}</span>
    </button>
  );
}
