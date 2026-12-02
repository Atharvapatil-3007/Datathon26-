import clsx from "clsx";
import type { AnalysisPriority, MetricStatus } from "@/lib/types";

const METRIC_STATUS_COLORS: Record<MetricStatus, string> = {
  reported: "text-good border-good/40 bg-good-soft",
  calculated: "text-brand border-brand-muted/50 bg-brand-soft",
  estimated: "text-warn border-warn/40 bg-warn-soft",
  scenario: "text-info border-info/40 bg-info-soft",
  unavailable: "text-ink-faint border-line bg-bg-soft",
};

export function MetricStatusBadge({ value }: { value: MetricStatus }) {
  return (
    <span
      className={clsx(
        "inline-flex items-center rounded border px-1.5 py-0.5 text-[10px] font-mono font-medium uppercase tracking-wider",
        METRIC_STATUS_COLORS[value] ?? METRIC_STATUS_COLORS.unavailable,
      )}
    >
      {value}
    </span>
  );
}

const PRIORITY_COLORS: Record<AnalysisPriority, string> = {
  high: "text-bad border-bad/40 bg-bad-soft",
  medium: "text-warn border-warn/40 bg-warn-soft",
  low: "text-ink-muted border-line bg-bg-soft",
};

export function PriorityBadge({ value }: { value: AnalysisPriority }) {
  return (
    <span
      className={clsx(
        "inline-flex items-center rounded border px-1.5 py-0.5 text-[10px] font-mono font-semibold uppercase tracking-wider",
        PRIORITY_COLORS[value] ?? PRIORITY_COLORS.low,
      )}
    >
      {value}
    </span>
  );
}
