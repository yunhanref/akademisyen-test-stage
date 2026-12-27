export function Sidebar({ appName, current = false }: { appName: string; current?: boolean }) {
  return (
    <div className="sidebar">
      <strong>{appName}</strong>
      <nav aria-label="Ana gezinme">
        <a className="nav-link" href="#/" aria-current={current ? "page" : undefined}>
          Belgeler
        </a>
      </nav>
    </div>
  );
}
