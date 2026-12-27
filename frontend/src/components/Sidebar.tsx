import type { ReactNode } from "react";

export function Sidebar({
  appName,
  current = false,
  children,
}: {
  appName: string;
  current?: boolean;
  children?: ReactNode;
}) {
  return (
    <div className="sidebar">
      <strong>{appName}</strong>
      <nav aria-label="Ana gezinme">
        <a className="nav-link" href="#/" aria-current={current ? "page" : undefined}>
          Belgeler
        </a>
      </nav>
      {children}
    </div>
  );
}
