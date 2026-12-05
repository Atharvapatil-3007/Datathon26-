import { ReactNode } from "react";
import clsx from "clsx";
import {
  PolarAngleAxis,
  PolarGrid,
  PolarRadiusAxis,
  Radar,
  RadarChart,
  ResponsiveContainer,
  Tooltip,
} from "recharts";
import { Card } from "@/components/ui/Card";
import { MetricStatusBadge } from "@/components/ui/StatusBadges";
import { ScoreRing, scoreLabel } from "@/components/ui/ScoreRing";
import { AXIS_TICK, CHART_COLORS, RECHARTS_TOOLTIP } from "@/components/charts/chartTheme";
import {
  fmtCompactCurrency,
  fmtDecimal,
  fmtInt,
  fmtPercent,
} from "@/lib/format";
import type {
  AnalysisHealthScore,
  LabeledMetric,
  MetricUnit,
} from "@/lib/types";

export function formatMetricValue(
  value: number | null | undefined,
  unit: MetricUnit,
): string {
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

export function HealthCard({
  health,
  title = "Financial Health",
  subtitle,
}: {
  health: AnalysisHealthScore;
  title?: string;
  subtitle?: string;
}) {
  const entries = Object.entries(health.dimensions).filter(
    ([, v]) => typeof v === "number" && Number.isFinite(v),
  );
  const radarData = entries.map(([name, value]) => ({
    dimension: name.replace(/_/g, " "),
    score: Number(value.toFixed(1)),
    fullMark: 100,
  }));

  return (
    <Card
      eyebrow="Executive score"
      title={title}
      subtitle={
        subtitle ??
        "Composite health from profitability, liquidity, growth, leverage and efficiency."
      }
      bodyClassName="p-0"
    >
      <div className="grid grid-cols-1 lg:grid-cols-12 divide-y lg:divide-y-0 lg:divide-x divide-line items-stretch">
        <div className="lg:col-span-3 flex flex-col items-center justify-center gap-3 p-6">
          <ScoreRing
            score={health.overall_score}
            grade={health.grade}
            size="lg"
            label="/ 100"
          />
          <div className="rounded-md border border-line bg-bg-soft px-3 py-1 text-xs font-medium text-ink">
            {scoreLabel(health.overall_score)}
          </div>
        </div>

        <div className="lg:col-span-4 p-5 flex flex-col justify-between">
          <div className="text-xs font-medium text-ink-faint mb-1">Dimension profile</div>
          {radarData.length >= 3 ? (
            <div className="h-56">
              <ResponsiveContainer>
                <RadarChart data={radarData} cx="50%" cy="52%" outerRadius="70%">
                  <PolarGrid stroke={CHART_COLORS.grid} />
                  <PolarAngleAxis
                    dataKey="dimension"
                    tick={AXIS_TICK}
                  />
                  <PolarRadiusAxis
                    domain={[0, 100]}
                    tick={{ fill: CHART_COLORS.tickFaint, fontSize: 9, fontFamily: "'IBM Plex Mono', monospace" }}
                    axisLine={false}
                  />
                  <Radar
                    name="Health"
                    dataKey="score"
                    stroke={CHART_COLORS.brand}
                    fill={CHART_COLORS.brand}
                    fillOpacity={0.24}
                    strokeWidth={2}
                  />
                  <Tooltip
                    {...RECHARTS_TOOLTIP}
                    formatter={(val: unknown) => [
                      typeof val === "number" ? `${val} / 100` : "Data unavailable",
                      "Score",
                    ]}
                  />
                </RadarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="flex h-48 items-center justify-center text-xs text-ink-faint">
              Data unavailable — need 3+ scored dimensions.
            </div>
          )}
        </div>

        <div className="lg:col-span-5 p-5 space-y-3">
          <div className="text-xs font-medium text-ink-faint">Scored pillars</div>
          {entries.map(([name, value]) => (
            <DimensionBar key={name} name={name.replace(/_/g, " ")} value={value} />
          ))}
          {entries.length === 0 && (
            <p className="text-sm text-ink-muted">
              Data unavailable — no dimensions could be scored.
            </p>
          )}
        </div>
      </div>

      {health.notes.length > 0 && (
        <details className="border-t border-line bg-bg-soft/60 px-5 py-3 group">
          <summary className="cursor-pointer inline-flex items-center gap-1.5 text-xs font-medium text-brand hover:text-brand-strong">
            <span className="group-open:rotate-90 transition-transform" aria-hidden>
              ▶
            </span>
            Why this score? ({health.notes.length} diagnostic notes)
          </summary>
          <ul className="mt-3 space-y-1.5 text-xs text-ink-muted">
            {health.notes.map((n) => (
              <li key={n} className="flex items-start gap-2">
                <span className="text-warn mt-0.5">·</span>
                <span>{n}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </Card>
  );
}

function DimensionBar({ name, value }: { name: string; value: number }) {
  const tone =
    value >= 90 ? "bg-good" : value >= 70 ? "bg-info" : value >= 60 ? "bg-warn" : "bg-bad";
  const toneText =
    value >= 90
      ? "text-good"
      : value >= 70
        ? "text-info"
        : value >= 60
          ? "text-warn"
          : "text-bad";
  return (
    <div>
      <div className="flex items-center justify-between text-xs">
        <span className="text-ink font-medium capitalize">{name}</span>
        <span className={clsx("font-mono tabular-nums font-semibold", toneText)}>
          {fmtDecimal(value, 1)}
        </span>
      </div>
      <div className="mt-1.5 h-1.5 rounded-full bg-bg-hover overflow-hidden">
        <div
          className={clsx("h-full rounded-full transition-all duration-400", tone)}
          style={{ width: `${Math.max(0, Math.min(100, value))}%` }}
        />
      </div>
    </div>
  );
}

export function RatiosTable({
  ratios,
  title = "Ratios",
  subtitle,
}: {
  ratios: LabeledMetric[];
  title?: string;
  subtitle?: string;
}) {
  const rows = ratios.filter((r) => r.status !== "unavailable" && r.value !== null);
  if (rows.length === 0) {
    return (
      <Card eyebrow="Efficiency & leverage" title={title} subtitle={subtitle}>
        <p className="text-sm text-ink-muted">
          Data unavailable — no ratios could be computed from the available metrics.
        </p>
      </Card>
    );
  }
  return (
    <Card eyebrow="Efficiency & leverage" title={title} subtitle={subtitle} bodyClassName="p-0">
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-bg-soft/70 border-b border-line">
            <tr className="text-left text-[11px] font-medium text-ink-faint">
              <th className="px-5 py-2.5 font-medium">Ratio</th>
              <th className="px-5 py-2.5 font-medium text-right">Value</th>
              <th className="px-5 py-2.5 font-medium">Status</th>
              <th className="px-5 py-2.5 font-medium">Formula &amp; provenance</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {rows.map((r) => (
              <tr key={r.metric_id} className="hover:bg-bg-soft/50 transition-colors">
                <td className="px-5 py-2.5 text-ink font-medium">
                  {r.display_name}
                </td>
                <td className="px-5 py-2.5 num font-semibold text-ink">
                  {formatMetricValue(r.value, r.unit)}
                </td>
                <td className="px-5 py-2.5">
                  <MetricStatusBadge value={r.status} />
                </td>
                <td className="px-5 py-2.5 text-xs text-ink-muted font-mono">
                  {r.notes[0] ?? "Derived from reported components"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

export function ConfidenceFooter({
  overall,
  coverage,
  notes,
}: {
  overall: number;
  coverage: number;
  notes: string[];
}) {
  return (
    <Card eyebrow="Trust & provenance" title="Analysis confidence telemetry" bodyClassName="p-0">
      <div className="grid grid-cols-1 sm:grid-cols-2 divide-y sm:divide-y-0 sm:divide-x divide-line">
        <div className="p-4">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-ink-muted">Overall confidence</span>
            <span className="font-mono text-lg font-medium text-ink tabular-nums">
              {fmtPercent(overall)}
            </span>
          </div>
          <div className="mt-2 h-1.5 rounded-full bg-bg-hover overflow-hidden">
            <div
              className="h-full rounded-full bg-brand"
              style={{ width: `${Math.min(100, Math.max(0, overall * 100))}%` }}
            />
          </div>
        </div>
        <div className="p-4">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-ink-muted">Metric coverage</span>
            <span className="font-mono text-lg font-medium text-ink tabular-nums">
              {fmtPercent(coverage)}
            </span>
          </div>
          <div className="mt-2 h-1.5 rounded-full bg-bg-hover overflow-hidden">
            <div
              className="h-full rounded-full bg-info"
              style={{ width: `${Math.min(100, Math.max(0, coverage * 100))}%` }}
            />
          </div>
        </div>
      </div>
      {notes.length > 0 && (
        <ul className="border-t border-line bg-bg-soft/50 px-5 py-3 space-y-1 text-xs text-ink-muted">
          {notes.map((n) => (
            <li key={n} className="flex items-start gap-2">
              <span className="text-ink-faint mt-0.5">·</span>
              <span>{n}</span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

export function Section({
  title,
  subtitle,
  action,
  eyebrow,
  children,
}: {
  title: string;
  subtitle?: string;
  action?: ReactNode;
  eyebrow?: string;
  children: ReactNode;
}) {
  return (
    <Card title={title} subtitle={subtitle} action={action} eyebrow={eyebrow}>
      {children}
    </Card>
  );
}
