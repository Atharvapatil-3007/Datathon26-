import { PropsWithChildren, useEffect, useState } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import clsx from "clsx";
import { BRAND } from "@/config/brand";
import { api } from "@/lib/api";
import type { HealthResponse } from "@/lib/types";
import { getLastDatasetId, getLastDatasetName } from "@/lib/assistantContext";

/**
 * Institutional Graphite Terminal Shell — slim 236px sidebar, compact 48px
 * command header, clean analytical canvas, and restrained footer.
 */
export default function Shell({ children }: PropsWithChildren) {
  const [open, setOpen] = useState(false);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const location = useLocation();

  useEffect(() => {
    const ctrl = new AbortController();
    api.health(ctrl.signal).then(setHealth).catch(() => setHealth(null));
    return () => ctrl.abort();
  }, []);

  useEffect(() => setOpen(false), [location.pathname]);

  return (
    <div className="min-h-full flex bg-bg text-ink">
      {/* Left rail */}
      <aside
        className={clsx(
          "fixed lg:sticky top-0 z-40 h-screen w-[236px] shrink-0 flex flex-col border-r border-line bg-bg-soft transition-transform lg:transition-none",
          open ? "translate-x-0" : "-translate-x-full lg:translate-x-0",
        )}
        aria-label="Primary navigation"
      >
        <BrandBlock />
        <SidebarNav />
        <div className="mt-auto p-3 border-t border-line">
          <BackendStatus health={health} />
        </div>
      </aside>

      {open && (
        <button
          className="fixed inset-0 z-30 bg-bg/80 backdrop-blur-sm lg:hidden"
          onClick={() => setOpen(false)}
          aria-label="Close navigation"
        />
      )}

      {/* Main terminal column */}
      <div className="flex-1 min-w-0 flex flex-col min-h-screen bg-bg">
        <TopBar onMenu={() => setOpen((v) => !v)} health={health} />
        <main className="flex-1">
          <div className="max-w-[1460px] mx-auto px-4 sm:px-6 lg:px-8 py-6">
            {children}
          </div>
        </main>
        <footer className="border-t border-line py-3 px-6 flex flex-wrap items-center justify-between gap-2 text-[11px] text-ink-faint">
          <span>{BRAND.footer}</span>
          <span className="font-mono text-[10px] text-ink-faint">
            {BRAND.name} Analytics
          </span>
        </footer>
      </div>
    </div>
  );
}

function BrandBlock() {
  return (
    <Link
      to="/datasets"
      className="px-4 h-12 border-b border-line flex items-center gap-2.5 hover:bg-bg-hover/60 transition-colors"
    >
      <span className="brand-mark">
        <BrandLogo />
      </span>
      <div className="min-w-0 flex-1 flex items-center justify-between gap-2">
        <span className="font-display text-sm font-semibold tracking-tight text-ink truncate">
          {BRAND.name}
        </span>
        <span className="rounded border border-line-strong bg-bg-card px-1.5 py-0.5 text-[9px] font-mono text-ink-muted">
          v2
        </span>
      </div>
    </Link>
  );
}

function BrandLogo() {
  return (
    <svg viewBox="0 0 32 32" aria-hidden>
      <defs>
        <linearGradient id="brandGrad" x1="0" y1="0" x2="32" y2="32" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#10b981" />
          <stop offset="1" stopColor="#14b8a6" />
        </linearGradient>
      </defs>
      <circle cx="16" cy="16" r="11" fill="none" stroke="url(#brandGrad)" strokeWidth={1.5} opacity="0.45" />
      <path
        d="M16 7v18M7 16h18"
        stroke="url(#brandGrad)"
        strokeWidth={1.25}
        strokeLinecap="round"
        opacity="0.7"
      />
      <path
        d="M10.5 20.5 14.2 16l3 2.2 5-7"
        fill="none"
        stroke="url(#brandGrad)"
        strokeWidth={2.5}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx="22.2" cy="11.2" r="2.1" fill="#f3f4f6" stroke="url(#brandGrad)" strokeWidth={1.4} />
    </svg>
  );
}

interface NavItem {
  to: string;
  label: string;
  icon: React.ReactNode;
  end?: boolean;
}

function SidebarNav() {
  const location = useLocation();
  const lastId = getLastDatasetId();
  const lastName = getLastDatasetName();

  const match = location.pathname.match(/^\/datasets\/([^/]+)/);
  const activeId = match?.[1] ?? lastId;

  const main: NavItem[] = [
    { to: "/datasets", label: "Datasets", icon: <IconFolder />, end: true },
    { to: "/upload", label: "Ingest data", icon: <IconUpload /> },
    { to: "/assistant", label: "AI Assistant", icon: <IconSparkle /> },
  ];

  const contextual: NavItem[] = activeId
    ? [
        { to: `/datasets/${activeId}`, label: "Profile dashboard", icon: <IconChart />, end: true },
        { to: `/datasets/${activeId}/analysis`, label: "Analysis hub", icon: <IconLayers />, end: true },
        { to: `/datasets/${activeId}/analysis/self`, label: "Self financial", icon: <IconTrend /> },
        { to: `/datasets/${activeId}/analysis/merger`, label: "Merger model", icon: <IconMerger /> },
        { to: `/datasets/${activeId}/analysis/benchmark`, label: "Benchmarking", icon: <IconTarget /> },
      ]
    : [];

  return (
    <nav className="sidebar-command flex-1 overflow-y-auto py-4" aria-label="Command center">
      <NavGroup label="Workspace" items={main} />
      {contextual.length > 0 && (
        <div className="mt-5 pt-4 border-t border-line">
          {lastName && (
            <div className="mx-3 mb-3 rounded-md border border-line bg-bg-card px-2.5 py-2">
              <div className="font-mono text-[10px] text-ink-faint">
                Active dataset
              </div>
              <div className="mt-0.5 text-xs font-medium text-ink truncate" title={lastName}>
                {lastName}
              </div>
            </div>
          )}
          <NavGroup label="Intelligence" items={contextual} />
        </div>
      )}
    </nav>
  );
}

function NavGroup({
  label,
  items,
  className,
}: {
  label: string;
  items: NavItem[];
  className?: string;
}) {
  return (
    <div className={className}>
      <div className="px-4 mb-1.5 font-mono text-[11px] text-ink-faint font-medium">
        {label}
      </div>
      <ul className="space-y-0.5 px-2.5">
        {items.map((item) => (
          <li key={item.to}>
            <NavLink
              to={item.to}
              end={item.end}
              className={({ isActive }) =>
                clsx(
                  "group flex items-center gap-2.5 rounded-md px-2.5 py-1.5 text-[13px] font-medium transition-colors border-l-2",
                  isActive
                    ? "bg-bg-card text-ink border-l-brand border-y border-r border-y-line border-r-line"
                    : "text-ink-muted hover:text-ink hover:bg-bg-hover/70 border-transparent",
                )
              }
            >
              {({ isActive }) => (
                <>
                  <span className={clsx("transition-colors", isActive ? "text-brand" : "text-ink-faint group-hover:text-ink-muted")}>
                    {item.icon}
                  </span>
                  <span className="truncate">{item.label}</span>
                </>
              )}
            </NavLink>
          </li>
        ))}
      </ul>
    </div>
  );
}

function TopBar({
  onMenu,
  health,
}: {
  onMenu: () => void;
  health: HealthResponse | null;
}) {
  const location = useLocation();
  const navigate = useNavigate();

  const routeLabel = routeContextLabel(location.pathname);

  function signOut() {
    window.localStorage.removeItem("finsight.authenticated");
    navigate("/login", { replace: true });
  }

  return (
    <header className="sticky top-0 z-20 h-12 border-b border-line bg-bg-soft/95 backdrop-blur-sm flex items-center">
      <div className="w-full max-w-[1460px] mx-auto flex items-center gap-3 px-4 sm:px-6 lg:px-8">
        <button
          className="lg:hidden btn-ghost -ml-2"
          onClick={onMenu}
          aria-label="Open navigation"
        >
          <IconMenu />
        </button>
        <div className="flex items-center gap-2 lg:hidden">
          <span className="brand-mark scale-90">
            <BrandLogo />
          </span>
          <span className="font-display text-sm font-semibold text-ink">{BRAND.name}</span>
        </div>

        <div className="hidden lg:flex items-center gap-2 text-xs text-ink-muted">
          <span className="h-1.5 w-1.5 rounded-full bg-brand" />
          <span className="font-mono text-[11px] text-ink-muted">{routeLabel}</span>
        </div>

        <div className="ml-auto flex items-center gap-2.5">
          <Link
            to="/upload"
            className="hidden sm:inline-flex items-center gap-1.5 rounded-md bg-brand px-2.5 py-1 text-xs font-semibold text-[#061812] hover:bg-brand-strong transition-colors"
          >
            + Ingest dataset
          </Link>
          <BackendPill health={health} />
          <UserChip onSignOut={signOut} />
        </div>
      </div>
    </header>
  );
}

function routeContextLabel(pathname: string): string {
  if (pathname === "/upload") return "Ingestion studio";
  if (pathname === "/datasets") return "Workspace / Datasets";
  if (pathname === "/assistant") return "Intelligence / Assistant";
  if (pathname.endsWith("/analysis/self")) return "Analysis / Self financial";
  if (pathname.endsWith("/analysis/merger")) return "Analysis / Merger scenario";
  if (pathname.endsWith("/analysis/benchmark")) return "Analysis / Competitive benchmark";
  if (pathname.endsWith("/analysis")) return "Analysis / Pipelines";
  if (pathname.startsWith("/datasets/")) return "Profiling / Dataset dashboard";
  return "FinSight";
}

function BackendPill({ health }: { health: HealthResponse | null }) {
  if (!health) {
    return (
      <span className="chip">
        <span className="inline-block h-1.5 w-1.5 rounded-full bg-bad animate-pulseSoft" />
        <span className="hidden sm:inline">Backend offline</span>
        <span className="sm:hidden">Offline</span>
      </span>
    );
  }
  if (health.supabase_configured) {
    return (
      <span className="chip text-good border-good/30 bg-good-soft">
        <span className="inline-block h-1.5 w-1.5 rounded-full bg-good" />
        <span className="hidden sm:inline">Supabase connected</span>
        <span className="sm:hidden">Connected</span>
      </span>
    );
  }
  return (
    <span className="chip text-warn border-warn/30 bg-warn-soft">
      <span className="inline-block h-1.5 w-1.5 rounded-full bg-warn" />
      <span className="hidden sm:inline">Local storage</span>
      <span className="sm:hidden">Local</span>
    </span>
  );
}

function BackendStatus({ health }: { health: HealthResponse | null }) {
  return (
    <div className="rounded-md border border-line bg-bg-card px-3 py-2">
      <div className="flex items-center justify-between font-mono text-[10px] text-ink-faint">
        <span>Backend status</span>
        <span>API</span>
      </div>
      <div className="mt-1 flex items-center gap-2 text-xs text-ink-muted">
        <span
          className={clsx(
            "inline-block h-1.5 w-1.5 rounded-full",
            !health ? "bg-bad animate-pulseSoft" : health.supabase_configured ? "bg-good" : "bg-warn",
          )}
        />
        <span className="truncate">
          {!health
            ? "Offline"
            : health.supabase_configured
              ? "Supabase active"
              : "Local fallback"}
        </span>
      </div>
    </div>
  );
}

function UserChip({ onSignOut }: { onSignOut: () => void }) {
  return (
    <div className="flex items-center gap-1.5 rounded-md border border-line bg-bg-card pl-1.5 pr-2 py-0.5">
      <span className="inline-flex h-5 w-5 items-center justify-center rounded bg-brand-soft border border-brand-muted/50 text-brand text-[10px] font-semibold">
        A
      </span>
      <span className="hidden sm:inline text-xs text-ink-muted">Analyst</span>
      <button
        type="button"
        onClick={onSignOut}
        title="Sign out"
        className="ml-0.5 rounded px-1.5 py-0.5 text-[11px] text-ink-faint hover:text-ink hover:bg-bg-hover transition-colors"
      >
        Exit
      </button>
    </div>
  );
}

function IconFolder() {
  return (
    <svg viewBox="0 0 24 24" fill="none" className="h-4 w-4">
      <path
        d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Z"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function IconUpload() {
  return (
    <svg viewBox="0 0 24 24" fill="none" className="h-4 w-4">
      <path
        d="M12 15V3m0 0-4 4m4-4 4 4M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function IconChart() {
  return (
    <svg viewBox="0 0 24 24" fill="none" className="h-4 w-4">
      <path
        d="M4 20V4M4 20h16M8 16V9M12 16V6M16 16v-3M20 16v-5"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </svg>
  );
}

function IconLayers() {
  return (
    <svg viewBox="0 0 24 24" fill="none" className="h-4 w-4">
      <path
        d="M12 4 3 9l9 5 9-5-9-5Zm-9 10 9 5 9-5M3 19l9 5 9-5"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function IconTrend() {
  return (
    <svg viewBox="0 0 24 24" fill="none" className="h-4 w-4">
      <path
        d="M3 17l6-6 4 4 8-8m0 0h-5m5 0v5"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function IconMerger() {
  return (
    <svg viewBox="0 0 24 24" fill="none" className="h-4 w-4">
      <circle cx="9" cy="12" r="4.5" stroke="currentColor" strokeWidth="1.5" />
      <circle cx="15" cy="12" r="4.5" stroke="currentColor" strokeWidth="1.5" />
    </svg>
  );
}

function IconTarget() {
  return (
    <svg viewBox="0 0 24 24" fill="none" className="h-4 w-4">
      <circle cx="12" cy="12" r="7" stroke="currentColor" strokeWidth="1.5" />
      <circle cx="12" cy="12" r="3" stroke="currentColor" strokeWidth="1.5" />
    </svg>
  );
}

function IconSparkle() {
  return (
    <svg viewBox="0 0 24 24" fill="none" className="h-4 w-4">
      <path
        d="M12 3v4m0 10v4M3 12h4m10 0h4M6 6l2.5 2.5M15.5 15.5 18 18M6 18l2.5-2.5M15.5 8.5 18 6"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </svg>
  );
}

function IconMenu() {
  return (
    <svg viewBox="0 0 24 24" fill="none" className="h-5 w-5">
      <path
        d="M4 6h16M4 12h16M4 18h16"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </svg>
  );
}
