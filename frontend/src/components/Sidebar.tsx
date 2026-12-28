import { ThemeToggle } from "./ThemeToggle";

type Place = "documents" | "institutions";

const LINKS: [Place, string, string][] = [
  ["documents", "#/", "Belgeler"],
  ["institutions", "#/kurumlar", "Kurumlar"],
];

export function Sidebar({ appName, current }: { appName: string; current?: Place }) {
  return (
    <div className="sidebar">
      <strong>{appName}</strong>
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
