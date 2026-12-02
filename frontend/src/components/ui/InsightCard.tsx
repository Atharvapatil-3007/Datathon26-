import { ReactNode } from "react";
import clsx from "clsx";
import type { AnalysisPriority } from "@/lib/types";

export type InsightKind =
  | "observation"
  | "analysis"
  | "recommendation"
  | "risk"
  | "opportunity"
  | "warning";

interface KindStyle {
  icon: string;
  label: string;
  accent: string;
  stripe: string;
}

const KIND: Record<InsightKind, KindStyle> = {
  observation: {
    icon: "◆",
    label: "Observation",
    accent: "text-ink-muted",
    stripe: "border-l-line-strong",
  },
  analysis: {
    icon: "◈",
    label: "Analysis",
    accent: "text-info",
    stripe: "border-l-info",
  },
  recommendation: {
    icon: "→",
    label: "Recommendation",
    accent: "text-brand",
    stripe: "border-l-brand",
  },
  risk: {
    icon: "⚠",
    label: "Risk",
    accent: "text-bad",
    stripe: "border-l-bad",
  },
  opportunity: {
    icon: "↑",
    label: "Opportunity",
    accent: "text-good",
    stripe: "border-l-good",
  },
  warning: {
    icon: "⚠",
    label: "Warning",
    accent: "text-warn",
    stripe: "border-l-warn",
  },
};

export function InsightCard({
  kind,
  title,
  body,
  whyItMatters,
  priority,
  confidence,
  className,
}: {
  kind: InsightKind;
  title: ReactNode;
  body?: ReactNode;
  whyItMatters?: ReactNode;
  priority?: AnalysisPriority;
  confidence?: string;
  className?: string;
}) {
  const style = KIND[kind];
  return (
    <article
      className={clsx(
        "rounded-lg border border-line border-l-2 bg-bg-soft p-3.5",
        style.stripe,
        className,
      )}
    >
      <div className="flex items-center gap-2">
        <span className={clsx("text-xs font-semibold", style.accent)} aria-hidden>
          {style.icon}
        </span>
        <span
          className={clsx(
            "text-[10px] uppercase tracking-[0.14em] font-semibold",
            style.accent,
          )}
        >
          {style.label}
        </span>
        {priority && (
          <span
            className={clsx(
              "ml-auto rounded border px-1.5 py-0.5 text-[10px] font-mono font-semibold uppercase tracking-wider",
              priority === "high"
                ? "border-bad/40 bg-bad-soft text-bad"
                : priority === "medium"
                  ? "border-warn/40 bg-warn-soft text-warn"
                  : "border-line bg-bg-card text-ink-muted",
            )}
          >
            {priority}
          </span>
        )}
      </div>
      <h4 className="mt-1.5 text-sm font-medium text-ink leading-snug">
        {title}
      </h4>
      {body && (
        <div className="mt-1.5 text-xs text-ink-muted leading-relaxed">
          {body}
        </div>
      )}
      {whyItMatters && (
        <div className="mt-2.5 border-t border-line pt-2.5">
          <div className="label mb-1">Why it matters</div>
          <div className="text-xs text-ink-muted leading-relaxed">
            {whyItMatters}
          </div>
        </div>
      )}
      {confidence && (
        <div className="mt-2.5 text-[10px] uppercase tracking-widest text-ink-faint">
          Confidence · {confidence}
        </div>
      )}
    </article>
  );
}
