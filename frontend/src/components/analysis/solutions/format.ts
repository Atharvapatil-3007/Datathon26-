import { fmtCompactCurrency, fmtPercentValue } from "@/lib/format";
import type { AnalysisPriority, SolutionKpi, SolutionLevel } from "@/lib/types";

/** Distinct, colour-blind-friendly hues for up to three options. */
export const OPTION_COLORS = ["#10b981", "#f59e0b", "#60a5fa"];
export const TODAY_COLOR = "#71717a";
export const HEALTHY_COLOR = "#22c55e";
export const COMBINED_COLOR = "#e5e7eb";

export function fmtKpi(value: number | null | undefined, unit: SolutionKpi["unit"]): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  if (unit === "percent") return fmtPercentValue(value, 1);
  if (unit === "ratio") return `${value.toFixed(2)}x`;
  return fmtCompactCurrency(value);
}

export function fmtMoney(value: number | null | undefined, signed = false): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  const s = fmtCompactCurrency(value);
  return signed && value > 0 ? `+${s}` : s;
}

export const LEVEL_LABEL: Record<SolutionLevel, string> = { low: "Low", medium: "Medium", high: "High" };

/** For effort / cost / risk, "low" is good. */
export const LEVEL_TONE: Record<SolutionLevel, string> = {
  low: "border-good/40 bg-good-soft text-good",
  medium: "border-warn/40 bg-warn-soft text-warn",
  high: "border-bad/40 bg-bad-soft text-bad",
};

export const SEVERITY_META: Record<AnalysisPriority, { label: string; pill: string; stripe: string; dot: string }> = {
  high: { label: "High", pill: "border-bad/40 bg-bad-soft text-bad", stripe: "border-l-bad", dot: "bg-bad" },
  medium: { label: "Medium", pill: "border-warn/40 bg-warn-soft text-warn", stripe: "border-l-warn", dot: "bg-warn" },
  low: { label: "Low", pill: "border-line-strong bg-bg-hover text-ink-muted", stripe: "border-l-line-strong", dot: "bg-ink-faint" },
};

export function months(n: number | null | undefined): string {
  if (n === null || n === undefined) return "—";
  if (n === 0) return "Immediate";
  return `${n} month${n === 1 ? "" : "s"}`;
}
