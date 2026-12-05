/**
 * Sectioned navigation for analysis reports.
 *
 * Instead of one long scrolling page, each report is split into focused
 * sections (Overview, Strengths, Weaknesses, Risks, Suggestions, ...).
 * A sticky horizontal section bar shows every section with an item count, only the
 * active section is rendered, and Previous / Next buttons guide the reader
 * through the report in order.
 */
import { ReactNode, useCallback, useEffect, useMemo, useRef, useState } from "react";
import clsx from "clsx";
import type { AnalysisInsight, AnalysisPriority } from "@/lib/types";

export type SectionTone = "neutral" | "brand" | "good" | "warn" | "bad" | "info";

export interface AnalysisSection {
  id: string;
  label: string;
  /** One-line explanation shown under the section title. */
  description: string;
  /** Group label; sections sharing a group sit together in the bar. */
  group: string;
  count?: number;
  tone?: SectionTone;
  /** Drop the section entirely (e.g. no industry data). */
  hidden?: boolean;
  render: (go: (id: string) => void) => ReactNode;
}

const TONE: Record<SectionTone, { text: string; dot: string; badge: string; stripe: string }> = {
  neutral: { text: "text-ink", dot: "bg-ink-faint", badge: "bg-bg-hover text-ink-muted border-line-strong", stripe: "border-l-line-strong" },
  brand: { text: "text-brand", dot: "bg-brand", badge: "bg-brand-soft text-brand border-brand/40", stripe: "border-l-brand" },
  good: { text: "text-good", dot: "bg-good", badge: "bg-good-soft text-good border-good/40", stripe: "border-l-good" },
  warn: { text: "text-warn", dot: "bg-warn", badge: "bg-warn-soft text-warn border-warn/40", stripe: "border-l-warn" },
  bad: { text: "text-bad", dot: "bg-bad", badge: "bg-bad-soft text-bad border-bad/40", stripe: "border-l-bad" },
  info: { text: "text-info", dot: "bg-info", badge: "bg-info-soft text-info border-info/40", stripe: "border-l-info" },
};

const HASH_PREFIX = "#section-";

function readHash(): string | null {
  if (typeof window === "undefined") return null;
  const h = window.location.hash;
  return h.startsWith(HASH_PREFIX) ? h.slice(HASH_PREFIX.length) : null;
}

export function AnalysisSections({ sections }: { sections: AnalysisSection[] }) {
  const visible = useMemo(() => sections.filter((s) => !s.hidden), [sections]);
  const [active, setActive] = useState<string>(() => {
    const fromHash = readHash();
    return fromHash && visible.some((s) => s.id === fromHash) ? fromHash : visible[0]?.id;
  });
  const navRef = useRef<HTMLDivElement>(null);
  const barRef = useRef<HTMLDivElement>(null);

  // Keep the active tab visible when the bar scrolls horizontally.
  useEffect(() => {
    const el = barRef.current?.querySelector<HTMLElement>(`[data-section="${active}"]`);
    if (el && typeof el.scrollIntoView === "function") el.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [active]);

  // If the active section disappears (new result), fall back to the first one.
  useEffect(() => {
    if (!visible.some((s) => s.id === active) && visible[0]) setActive(visible[0].id);
  }, [visible, active]);

  const go = useCallback((id: string) => {
    setActive(id);
    if (typeof window !== "undefined") {
      window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}${HASH_PREFIX}${id}`);
      // Bring the section bar back into view when the reader is further down.
      const nav = navRef.current;
      if (nav && nav.getBoundingClientRect().top < 0 && typeof nav.scrollIntoView === "function") {
        nav.scrollIntoView({ behavior: "smooth", block: "start" });
      }
    }
  }, []);

  const index = Math.max(0, visible.findIndex((s) => s.id === active));
  const current = visible[index];
  const prev = visible[index - 1];
  const next = visible[index + 1];

  const groups = useMemo(() => {
    const out: { name: string; items: AnalysisSection[] }[] = [];
    for (const s of visible) {
      const last = out[out.length - 1];
      if (last && last.name === s.group) last.items.push(s);
      else out.push({ name: s.group, items: [s] });
    }
    return out;
  }, [visible]);

  if (!current) return null;
  const tone = TONE[current.tone ?? "neutral"];
  const progress = ((index + 1) / visible.length) * 100;

  return (
    <div ref={navRef} className="scroll-mt-16">
      {/* Horizontal sticky section bar (all screen sizes) */}
      <div className="sticky top-12 z-10 mb-6">
        <nav
          aria-label="Report sections"
          className="overflow-hidden rounded-xl border border-line bg-bg-soft/95 shadow-elev backdrop-blur-sm"
        >
          <div ref={barRef} role="tablist" aria-orientation="horizontal" className="flex items-center gap-0.5 overflow-x-auto p-1.5 no-scrollbar">
            {groups.map((g, gi) => (
              <div key={g.name} className="flex shrink-0 items-center gap-0.5">
                {gi > 0 && <span className="mx-1 h-4 w-px shrink-0 bg-line-strong" aria-hidden />}
                {g.items.map((s) => {
                  const isActive = s.id === current.id;
                  const t = TONE[s.tone ?? "neutral"];
                  return (
                    <button
                      key={s.id}
                      type="button"
                      role="tab"
                      id={`section-tab-${s.id}`}
                      data-section={s.id}
                      title={`${g.name} · ${s.label}`}
                      aria-selected={isActive}
                      aria-controls={`section-panel-${s.id}`}
                      onClick={() => go(s.id)}
                      className={clsx(
                        "inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-lg px-2.5 py-1.5 text-[13px] transition-colors",
                        isActive ? "bg-bg-elev font-semibold text-ink ring-1 ring-line-strong" : "font-medium text-ink-muted hover:bg-bg-hover hover:text-ink",
                      )}
                    >
                      {isActive && <span className={clsx("h-1.5 w-1.5 shrink-0 rounded-full", t.dot)} aria-hidden />}
                      {s.label}
                      {s.count !== undefined && (
                        <span
                          className={clsx(
                            "rounded border px-1 font-mono text-[10.5px] leading-[16px] tabular-nums",
                            isActive ? t.badge : "border-line bg-bg-card text-ink-faint",
                          )}
                        >
                          {s.count}
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>
            ))}
          </div>
          <div className="h-0.5 bg-bg-hover" aria-hidden>
            <div className="h-full bg-brand transition-all duration-300" style={{ width: `${progress}%` }} />
          </div>
        </nav>
      </div>

      <section
        key={current.id}
        role="tabpanel"
        id={`section-panel-${current.id}`}
        aria-labelledby={`section-tab-${current.id}`}
        className="min-w-0 animate-fadeIn space-y-6"
      >
        <header className="border-b border-line pb-4">
          <div className="text-[11px] font-medium uppercase tracking-[0.12em] text-ink-faint">
            {current.group} · {index + 1} of {visible.length}
          </div>
          <h2 className={clsx("mt-1 font-display text-[26px] font-semibold leading-tight tracking-tight", tone.text)}>
            {current.label}
            {current.count !== undefined && (
              <span className="ml-2 align-middle font-mono text-sm font-normal text-ink-faint tabular-nums">({current.count})</span>
            )}
          </h2>
          <p className="mt-1.5 max-w-3xl text-sm text-ink-muted">{current.description}</p>
        </header>

        {current.render(go)}

        <footer className="flex items-center justify-between gap-3 border-t border-line pt-4">
          {prev ? (
            <button type="button" className="btn btn-sm" onClick={() => go(prev.id)}>
              <span aria-hidden>←</span> {prev.label}
            </button>
          ) : (
            <span />
          )}
          {next && (
            <button type="button" className="btn-primary btn-sm" onClick={() => go(next.id)}>
              Next: {next.label} <span aria-hidden>→</span>
            </button>
          )}
        </footer>
      </section>
    </div>
  );
}

/* ==========================================================================
   At-a-glance tiles — overview entry points into each section
   ========================================================================== */

export interface GlanceItem {
  id: string;
  label: string;
  count: number;
  tone: SectionTone;
  hint: string;
}

export function AtAGlance({ items, go }: { items: GlanceItem[]; go: (id: string) => void }) {
  if (items.length === 0) return null;
  return (
    <div>
      <div className="mb-3">
        <div className="eyebrow">At a glance</div>
        <h3 className="heading-2 mt-1">What the analysis found</h3>
      </div>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        {items.map((it) => {
          const t = TONE[it.tone];
          return (
            <button
              key={it.id}
              type="button"
              onClick={() => go(it.id)}
              className={clsx(
                "group rounded-xl border bg-bg-card p-4 text-left transition-colors hover:bg-bg-hover",
                "border-line hover:border-line-strong",
              )}
            >
              <div className="flex items-center gap-2">
                <span className={clsx("h-2 w-2 rounded-full", t.dot)} aria-hidden />
                <span className="text-xs font-medium text-ink-muted">{it.label}</span>
              </div>
              <div className={clsx("mt-2 font-display text-2xl font-semibold tabular-nums", it.count > 0 ? t.text : "text-ink-faint")}>
                {it.count}
              </div>
              <div className="mt-1 text-[11px] leading-snug text-ink-faint">{it.hint}</div>
              <div className="mt-2 text-[11px] font-medium text-ink-faint transition-colors group-hover:text-ink">
                View <span aria-hidden>→</span>
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
}

/* ==========================================================================
   Section bodies
   ========================================================================== */

function EmptyState({ text }: { text: string }) {
  return (
    <div className="rounded-xl border border-dashed border-line-strong bg-bg-soft/50 px-6 py-10 text-center text-sm text-ink-muted">
      {text}
    </div>
  );
}

/** Numbered cards for plain-text findings (strengths, weaknesses, opportunities). */
export function PointList({ items, tone, empty }: { items: string[]; tone: SectionTone; empty: string }) {
  if (items.length === 0) return <EmptyState text={empty} />;
  const t = TONE[tone];
  return (
    <ol className="grid grid-cols-1 gap-3 lg:grid-cols-2">
      {items.map((text, i) => (
        <li key={`${text}-${i}`} className="flex gap-3.5 rounded-xl border border-line bg-bg-card p-4">
          <span
            className={clsx(
              "grid h-7 w-7 shrink-0 place-items-center rounded-lg border font-mono text-xs font-semibold",
              t.badge,
            )}
          >
            {i + 1}
          </span>
          <p className="pt-0.5 text-sm leading-relaxed text-ink">{text}</p>
        </li>
      ))}
    </ol>
  );
}

const PRIORITY_ORDER: AnalysisPriority[] = ["high", "medium", "low"];

const PRIORITY_META: Record<AnalysisPriority, { tone: SectionTone; riskLabel: string; actionLabel: string; actionHint: string }> = {
  high: { tone: "bad", riskLabel: "High severity", actionLabel: "Do first", actionHint: "Highest expected impact — act on these now." },
  medium: { tone: "warn", riskLabel: "Medium severity", actionLabel: "Plan next", actionHint: "Worth scheduling in the near term." },
  low: { tone: "neutral", riskLabel: "Low severity", actionLabel: "Consider", actionHint: "Lower priority, keep on the radar." },
};

function PriorityGroup({
  title,
  hint,
  tone,
  count,
  children,
}: {
  title: string;
  hint?: string;
  tone: SectionTone;
  count: number;
  children: ReactNode;
}) {
  const t = TONE[tone];
  return (
    <div>
      <div className="mb-3 flex items-center gap-2.5">
        <span className={clsx("h-2 w-2 rounded-full", t.dot)} aria-hidden />
        <h3 className={clsx("text-sm font-display font-semibold", t.text)}>{title}</h3>
        <span className="font-mono text-xs text-ink-faint tabular-nums">{count}</span>
        {hint && <span className="hidden text-xs text-ink-faint sm:inline">· {hint}</span>}
      </div>
      {children}
    </div>
  );
}

/** Risks grouped by severity, highest first. */

/** Recommendations as an action plan grouped by priority. */
export function SuggestionList({ items, empty }: { items: AnalysisInsight[]; empty: string }) {
  if (items.length === 0) return <EmptyState text={empty} />;
  let n = 0;
  return (
    <div className="space-y-6">
      {PRIORITY_ORDER.map((p) => {
        const group = items.filter((r) => r.priority === p);
        if (group.length === 0) return null;
        const meta = PRIORITY_META[p];
        return (
          <PriorityGroup key={p} title={meta.actionLabel} hint={meta.actionHint} tone={meta.tone === "neutral" ? "info" : meta.tone} count={group.length}>
            <ol className="space-y-2.5">
              {group.map((r, i) => {
                n += 1;
                return (
                  <li key={`${r.text}-${i}`} className="flex gap-3.5 rounded-xl border border-line bg-bg-card p-4">
                    <span className="grid h-7 w-7 shrink-0 place-items-center rounded-full border border-brand/40 bg-brand-soft font-mono text-xs font-semibold text-brand">
                      {n}
                    </span>
                    <div className="min-w-0 pt-0.5">
                      <p className="text-sm leading-relaxed text-ink">{r.text}</p>
                      <RelatedMetrics metrics={r.related_metrics} />
                    </div>
                  </li>
                );
              })}
            </ol>
          </PriorityGroup>
        );
      })}
    </div>
  );
}

/** Observations ("what the data shows") and analysis ("what it implies"). */
export function FindingsList({ insights, empty }: { insights: AnalysisInsight[]; empty: string }) {
  const observations = insights.filter((i) => i.kind === "observation");
  const analyses = insights.filter((i) => i.kind === "analysis");
  if (observations.length === 0 && analyses.length === 0) return <EmptyState text={empty} />;
  const col = (title: string, hint: string, items: AnalysisInsight[], tone: SectionTone) => (
    <div className="rounded-xl border border-line bg-bg-card p-5">
      <div className="mb-3 flex items-baseline justify-between">
        <div>
          <h3 className={clsx("text-sm font-display font-semibold", TONE[tone].text)}>{title}</h3>
          <p className="mt-0.5 text-[11px] text-ink-faint">{hint}</p>
        </div>
        <span className="font-mono text-xs text-ink-faint tabular-nums">{items.length}</span>
      </div>
      {items.length === 0 ? (
        <p className="text-xs text-ink-faint">Nothing to flag.</p>
      ) : (
        <ul className="divide-y divide-line">
          {items.map((i, idx) => (
            <li key={`${i.text}-${idx}`} className="py-2.5 first:pt-0 last:pb-0">
              <p className="text-sm leading-relaxed text-ink-muted">{i.text}</p>
              <RelatedMetrics metrics={i.related_metrics} />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
      {col("What the data shows", "Direct observations from your figures.", observations, "info")}
      {col("What it implies", "Interpretation of the numbers.", analyses, "brand")}
    </div>
  );
}

function RelatedMetrics({ metrics }: { metrics: string[] }) {
  if (!metrics || metrics.length === 0) return null;
  return (
    <div className="mt-2 flex flex-wrap gap-1.5">
      {metrics.slice(0, 5).map((m) => (
        <span key={m} className="rounded border border-line bg-bg-soft px-1.5 py-0.5 font-mono text-[10.5px] text-ink-faint">
          {m}
        </span>
      ))}
    </div>
  );
}

/** Shared summary card used at the top of every report's Overview. */
export function SummaryBlock({ text, warnings, action }: { text: string; warnings: string[]; action?: ReactNode }) {
  return (
    <div className="rounded-xl border border-line bg-bg-card p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="eyebrow">Executive summary</div>
        {action}
      </div>
      <p className="mt-2 text-[15px] leading-relaxed text-ink text-pretty">{text || "Summary unavailable."}</p>
      {warnings.length > 0 && (
        <details className="group mt-3 rounded-lg border border-warn/30 bg-warn-soft/40">
          <summary className="flex cursor-pointer list-none items-center gap-2 px-3 py-2 text-xs text-warn">
            <span aria-hidden>⚠</span>
            <span className="font-medium">
              {warnings.length} data note{warnings.length > 1 ? "s" : ""} to review
            </span>
            <span className="text-warn/70">— e.g. {truncate(warnings[0], 70)}</span>
            <span className="ml-auto transition-transform group-open:rotate-90" aria-hidden>›</span>
          </summary>
          <ul className="space-y-1.5 border-t border-warn/20 px-3 py-2.5 text-xs leading-relaxed text-warn/90">
            {warnings.slice(0, 6).map((w) => (
              <li key={w}>· {w}</li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

function truncate(text: string, max: number): string {
  return text.length > max ? `${text.slice(0, max - 1).trimEnd()}…` : text;
}

/** Helpers for building the counts shown in the bar and the glance tiles. */
export function countHigh(items: { severity?: AnalysisPriority; priority?: AnalysisPriority }[]): number {
  return items.filter((i) => (i.severity ?? i.priority) === "high").length;
}
