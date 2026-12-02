import { ReactNode } from "react";
import clsx from "clsx";
import { MetricStatusBadge } from "./StatusBadges";
import type { MetricStatus, MetricUnit } from "@/lib/types";
import { fmtCompactCurrency, fmtDecimal, fmtInt } from "@/lib/format";

export interface MetricCardProps {
  label: ReactNode;
  value: number | null | undefined;
  unit?: MetricUnit;
  status?: MetricStatus;
  changePct?: number | null;
  comparisonLabel?: ReactNode;
  trend?: number[];
  hint?: ReactNode;
  emphasise?: boolean;
  compact?: boolean;
  className?: string;
}

export function MetricCard({
  label,
  value,
  unit = "unknown",
  status,
  changePct,
  comparisonLabel,
  trend,
  hint,
  emphasise,
  compact,
  className,
}: MetricCardProps) {
  const change =
    changePct === null || changePct === undefined || !Number.isFinite(changePct)
      ? null
      : { value: changePct, positive: changePct >= 0 };

  return (
    <div
      className={clsx(
        "relative flex flex-col justify-between p-4 transition-colors",
        emphasise
          ? "bg-bg-elev border-t-2 border-t-brand"
          : "bg-bg-card hover:bg-bg-elev/60",
        className,
      )}
    >
      <div>
        <div className="flex items-start justify-between gap-2">
          <div
            className="text-xs font-medium text-ink-muted truncate"
            title={typeof label === "string" ? label : undefined}
          >
            {label}
          </div>
          {status && <MetricStatusBadge value={status} />}
        </div>
        <div
          className={clsx(
            "mt-1.5 font-mono font-medium tracking-tight text-ink tabular-nums",
            compact ? "text-lg" : "text-2xl",
          )}
        >
          {formatValue(value, unit)}
        </div>
      </div>

      <div className="mt-2.5">
        {(change || comparisonLabel) && !compact && (
          <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
            {change && (
              <span
                className={clsx(
                  "inline-flex items-center gap-0.5 rounded px-1.5 py-0.5 font-mono font-medium tabular-nums",
                  change.positive ? "bg-good-soft text-good" : "bg-bad-soft text-bad",
                )}
              >
                <span aria-hidden>{change.positive ? "▲" : "▼"}</span>
                {Math.abs(change.value).toFixed(1)}%
              </span>
            )}
            {comparisonLabel && (
              <span className="text-ink-faint truncate">{comparisonLabel}</span>
            )}
          </div>
        )}

        {trend && trend.length > 1 && !compact && (
          <div className="mt-2.5 h-8">
            <Sparkline points={trend} positive={change?.positive ?? true} />
          </div>
        )}

        {hint && !compact && (
          <div className="mt-2 text-[11px] text-ink-faint line-clamp-2 leading-snug">
            {hint}
          </div>
        )}
      </div>
    </div>
  );
}

function formatValue(value: number | null | undefined, unit: MetricUnit): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  switch (unit) {
    case "percent":
      return `${fmtDecimal(value, 2)}%`;
    case "ratio":
      return `${fmtDecimal(value, 2)}x`;
    case "count":
      return fmtInt(value);
    case "days":
      return `${fmtInt(value)}d`;
    case "currency":
      return fmtCompactCurrency(value);
    default:
      return fmtDecimal(value, 2);
  }
}

function Sparkline({ points, positive }: { points: number[]; positive: boolean }) {
  const min = Math.min(...points);
  const max = Math.max(...points);
  const range = max - min || 1;
  const w = 120;
  const h = 30;
  const pad = 3;
  const step = points.length > 1 ? w / (points.length - 1) : 0;
  const coords = points.map((p, i) => {
    const x = i * step;
    const y = h - pad - ((p - min) / range) * (h - pad * 2);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  });
  const path = `M ${coords.join(" L ")}`;
  const areaPath = `${path} L ${w},${h} L 0,${h} Z`;
  const stroke = positive ? "#10b981" : "#ef4444";
  const fill = positive ? "rgba(16,185,129,0.12)" : "rgba(239,68,68,0.10)";
  const last = coords[coords.length - 1]?.split(",") ?? ["0", "0"];

  return (
    <svg
      viewBox={`0 0 ${w} ${h}`}
      className="w-full h-full overflow-visible"
      preserveAspectRatio="none"
      aria-hidden
    >
      <path d={areaPath} fill={fill} />
      <path d={path} fill="none" stroke={stroke} strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx={last[0]} cy={last[1]} r="2" fill={stroke} />
    </svg>
  );
}
