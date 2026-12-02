import { ReactNode } from "react";
import clsx from "clsx";
import { Card } from "@/components/ui/Card";
import { RECHARTS_TOOLTIP } from "@/components/charts/chartTheme";
import type { ProfilingResult, SectionStatus } from "@/lib/types";

export type SectionProps = { profile: ProfilingResult };

export function SectionShell({
  eyebrow,
  title,
  subtitle,
  action,
  status,
  reason,
  className,
  bodyClassName,
  children,
}: {
  eyebrow?: string;
  title: string;
  subtitle?: ReactNode;
  action?: ReactNode;
  status?: SectionStatus;
  reason?: string | null;
  className?: string;
  bodyClassName?: string;
  children: ReactNode;
}) {
  return (
    <Card
      eyebrow={eyebrow}
      title={title}
      subtitle={subtitle}
      action={action}
      className={className}
      bodyClassName={bodyClassName}
    >
      {status && status !== "ok" ? (
        <div className="rounded-md border border-line bg-bg-soft px-4 py-3 text-[13px] text-ink-muted">
          {reason ?? "Data unavailable for this section."}
        </div>
      ) : (
        children
      )}
    </Card>
  );
}

/** Flush ledger cell used inside bordered KPI strips. */
export function Kpi({
  label,
  value,
  hint,
  tone,
}: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  tone?: "good" | "warn" | "bad" | "info" | "accent";
}) {
  return (
    <div className="px-4 py-3.5 bg-bg-card">
      <div className="text-xs font-medium text-ink-faint">{label}</div>
      <div
        className={clsx(
          "mt-1 text-xl font-mono font-medium tracking-tight tabular-nums",
          tone === "good" && "text-good",
          tone === "warn" && "text-warn",
          tone === "bad" && "text-bad",
          tone === "info" && "text-brand",
          tone === "accent" && "text-info",
          !tone && "text-ink",
        )}
      >
        {value}
      </div>
      {hint && <div className="text-[11px] text-ink-muted mt-0.5 truncate">{hint}</div>}
    </div>
  );
}

export function Bar({
  ratio,
  tone = "warn",
}: {
  ratio: number;
  tone?: "good" | "warn" | "bad" | "info";
}) {
  const pct = Math.max(0, Math.min(1, ratio));
  const color =
    tone === "good"
      ? "bg-good"
      : tone === "bad"
        ? "bg-bad"
        : tone === "info"
          ? "bg-brand"
          : "bg-warn";
  return (
    <div className="h-1.5 w-full rounded-full bg-bg-hover overflow-hidden">
      <div
        className={clsx("h-full rounded-full transition-all duration-300", color)}
        style={{ width: `${pct * 100}%` }}
      />
    </div>
  );
}

export const CHART_TOOLTIP_STYLE = RECHARTS_TOOLTIP;
