/**
 * Weaknesses / risks grouped high → low, each with a "See solutions" button
 * that opens the solutions dialog (explanation, simulated options, charts and
 * a recommendation).
 */
import { useMemo, useState } from "react";
import clsx from "clsx";
import type { AnalysisPriority, AnalysisResult, SolutionIssue } from "@/lib/types";
import { useSolutionPlans } from "./useSolutionPlans";
import { SolutionsDialog } from "./SolutionsDialog";
import { SEVERITY_META, fmtKpi } from "./format";

const ORDER: AnalysisPriority[] = ["high", "medium", "low"];

interface Props {
  result: AnalysisResult;
  source: "weakness" | "risk";
  empty: string;
}

export function IssueSolutionsList({ result, source, empty }: Props) {
  const { plans, error, loading } = useSolutionPlans(result);
  const [openId, setOpenId] = useState<string | null>(null);

  const { issues, duplicates } = useMemo(() => {
    const all = (plans?.issues ?? []).filter((i) => i.source === source);
    // A duplicate is hidden only when the item it repeats is on this same tab.
    const ids = new Set(all.map((i) => i.id));
    const hidden = (i: SolutionIssue) => !!i.duplicate_of && ids.has(i.duplicate_of);
    return { issues: all.filter((i) => !hidden(i)), duplicates: all.filter(hidden).length };
  }, [plans, source]);

  const rawCount = source === "weakness" ? result.weaknesses.length : result.risks.length;
  if (rawCount === 0) {
    return <div className="rounded-xl border border-dashed border-line bg-bg-soft px-4 py-8 text-center text-sm text-ink-muted">{empty}</div>;
  }

  if (!plans) return <FallbackList result={result} source={source} loading={loading} error={error} />;

  const open = issues.find((i) => i.id === openId) ?? null;

  return (
    <div className="space-y-6">
      <p className="text-sm text-ink-muted">
        Each {source === "risk" ? "risk" : "weakness"} comes with <span className="text-ink">up to 3 ways to fix it</span>, simulated on your own
        numbers and compared side by side. Open one to see the options, charts and the recommended choice.
      </p>

      {ORDER.map((sev) => {
        const group = issues.filter((i) => i.severity === sev);
        if (group.length === 0) return null;
        const meta = SEVERITY_META[sev];
        return (
          <section key={sev}>
            <div className="mb-3 flex items-center gap-2">
              <span className={clsx("h-2 w-2 rounded-full", meta.dot)} aria-hidden />
              <h3 className="text-sm font-semibold text-ink">{meta.label} priority</h3>
              <span className="font-mono text-xs text-ink-faint">{group.length}</span>
            </div>
            <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
              {group.map((issue) => (
                <IssueCard key={issue.id} issue={issue} onOpen={() => setOpenId(issue.id)} />
              ))}
            </div>
          </section>
        );
      })}

      {duplicates > 0 && (
        <p className="text-xs text-ink-faint">
          {duplicates} duplicate {duplicates === 1 ? "entry was" : "entries were"} merged.
        </p>
      )}

      {open && (
        <SolutionsDialog issue={open} basis={plans.basis} notes={plans.notes} disclaimer={plans.disclaimer} onClose={() => setOpenId(null)} />
      )}
    </div>
  );
}

function IssueCard({ issue, onOpen }: { issue: SolutionIssue; onOpen: () => void }) {
  const meta = SEVERITY_META[issue.severity];
  const best = issue.options.find((o) => o.id === issue.recommended);
  const k = issue.kpi;
  return (
    <article className={clsx("flex flex-col rounded-xl border border-l-2 border-line bg-bg-card p-4", meta.stripe)}>
      <div className="flex items-start justify-between gap-3">
        <h4 className="text-sm font-semibold leading-snug text-ink">{issue.title}</h4>
        <span className={clsx("shrink-0 rounded-full border px-2 py-0.5 text-[10.5px] font-medium", meta.pill)}>{meta.label}</span>
      </div>
      {issue.description && <p className="mt-1.5 text-xs leading-relaxed text-ink-muted">{issue.description}</p>}

      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs">
        <span className="text-ink-faint">{issue.category_label}</span>
        {k.current !== null && (
          <span className="text-ink-muted">
            {k.label}: <span className="font-mono text-ink">{fmtKpi(k.current, k.unit)}</span>
            {k.healthy !== null && <span className="text-ink-faint"> · healthy {k.direction === "higher" ? "≥" : "≤"} {fmtKpi(k.healthy, k.unit)}</span>}
          </span>
        )}
      </div>

      <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-3">
        {best && (
          <div className="min-w-0 text-xs">
            <span className="text-ink-faint">Recommended: </span>
            <span className="font-medium text-brand">{best.title}</span>
            {best.kpi_after !== null && k.current !== null && (
              <span className="text-ink-muted">
                {" "}
                → {fmtKpi(best.kpi_after, k.unit)}
              </span>
            )}
          </div>
        )}
        <button type="button" onClick={onOpen} className="btn-primary btn-sm shrink-0">
          See {issue.options.length} solutions <span aria-hidden>→</span>
        </button>
      </div>
    </article>
  );
}

function FallbackList({
  result,
  source,
  loading,
  error,
}: {
  result: AnalysisResult;
  source: "weakness" | "risk";
  loading: boolean;
  error: string | null;
}) {
  const items =
    source === "weakness"
      ? result.weaknesses.map((w) => ({ title: w, description: "", severity: null as AnalysisPriority | null }))
      : result.risks.map((r) => ({ title: r.title, description: r.description, severity: r.severity }));
  return (
    <div className="space-y-3">
      {error && <p className="text-xs text-warn">Solutions are unavailable right now ({error}).</p>}
      <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
        {items.map((it, i) => (
          <article key={`${it.title}-${i}`} className="rounded-xl border border-line bg-bg-card p-4">
            <h4 className="text-sm font-semibold text-ink">{it.title}</h4>
            {it.description && it.description !== it.title && <p className="mt-1.5 text-xs text-ink-muted">{it.description}</p>}
            {loading && <div className="skeleton mt-4 h-7 w-36 rounded-lg" aria-label="Preparing solutions" />}
          </article>
        ))}
      </div>
    </div>
  );
}
