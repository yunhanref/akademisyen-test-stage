import { ThemeToggle } from "./ThemeToggle";

type Place = "home" | "documents" | "literature" | "institutions";

const LINKS: [Place, string, string][] = [
  ["documents", "#/belgeler", "Belgeler"],
  ["literature", "#/literatur", "Literatür"],
  ["institutions", "#/kurumlar", "Kurumlar"],
];

export function Sidebar({ appName, current }: { appName: string; current?: Place }) {
  return (
    <div className="sidebar">
      <a
        className="brand"
        href="#/"
        title="Ana menü"
        aria-current={current === "home" ? "page" : undefined}
      >
        {appName}
      </a>
      <nav aria-label="Ana gezinme">
        {LINKS.map(([place, href, name]) => (
          <a
            key={place}
            className="nav-link"
            href={href}
            aria-current={place === current ? "page" : undefined}
          >
            {name}
          </a>
        ))}
      </nav>
      <ThemeToggle />
    </div>
  );
}
