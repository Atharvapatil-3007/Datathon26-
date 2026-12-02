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
import {
  MetricStatusBadge,
  PriorityBadge,
} from "@/components/ui/StatusBadges";
import { ScoreRing, scoreLabel } from "@/components/ui/ScoreRing";
import { InsightCard } from "@/components/ui/InsightCard";
import { AXIS_TICK, CHART_COLORS, RECHARTS_TOOLTIP } from "@/components/charts/chartTheme";
import {
  fmtCompactCurrency,
  fmtDecimal,
  fmtInt,
  fmtPercent,
} from "@/lib/format";
import type {
  AnalysisHealthScore,
  AnalysisInsight,
  AnalysisPriority,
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

export function MetricTile({
  metric,
  compact = false,
  emphasise,
}: {
  metric: LabeledMetric;
  compact?: boolean;
  emphasise?: boolean;
}) {
  return (
    <div
      className={clsx(
        "p-4 transition-colors",
        emphasise
          ? "bg-bg-elev border-t-2 border-t-brand"
          : "bg-bg-card hover:bg-bg-elev/60",
      )}
    >
      <div className="flex items-center justify-between gap-2">
        <div className="text-xs font-medium text-ink-muted truncate">{metric.display_name}</div>
        <MetricStatusBadge value={metric.status} />
      </div>
      <div
        className={clsx(
          "mt-1.5 font-mono font-medium tracking-tight text-ink tabular-nums",
          compact ? "text-lg" : "text-2xl",
        )}
      >
        {formatMetricValue(metric.value, metric.unit)}
      </div>
      {metric.notes.length > 0 && !compact && (
        <div className="text-[11px] text-ink-faint mt-1 line-clamp-2 leading-snug">
          {metric.notes[0]}
        </div>
      )}
    </div>
  );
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

export function InsightsCard({
  insights,
  recommendations,
}: {
  insights: AnalysisInsight[];
  recommendations: AnalysisInsight[];
}) {
  const observations = insights.filter((i) => i.kind === "observation");
  const analyses = insights.filter((i) => i.kind === "analysis");

  if (
    observations.length === 0 &&
    analyses.length === 0 &&
    recommendations.length === 0
  ) {
    return (
      <Card eyebrow="Insight engine" title="Insights & recommendations">
        <p className="text-sm text-ink-muted">
          The insight engine had nothing material to flag for this dataset.
        </p>
      </Card>
    );
  }

  return (
    <Card
      eyebrow="Insight engine"
      title="Insights & recommendations"
      subtitle="What the data shows, what it implies, and prioritized next actions."
      bodyClassName="p-0"
    >
      <div className="grid grid-cols-1 md:grid-cols-3 divide-y md:divide-y-0 md:divide-x divide-line">
        <InsightColumn
          heading="Observations"
          hint="What the data directly shows."
          items={observations}
          kind="observation"
        />
        <InsightColumn
          heading="Analysis"
          hint="What the numbers imply."
          items={analyses}
          kind="analysis"
        />
        <InsightColumn
          heading="Recommendations"
          hint="What to investigate or improve."
          items={recommendations}
          kind="recommendation"
        />
      </div>
    </Card>
  );
}

function InsightColumn({
  heading,
  hint,
  items,
  kind,
}: {
  heading: string;
  hint: string;
  items: AnalysisInsight[];
  kind: "observation" | "analysis" | "recommendation";
}) {
  return (
    <div className="p-5">
      <div className="mb-3 flex items-baseline justify-between">
        <div>
          <div className="text-sm font-display font-semibold text-ink">{heading}</div>
          <div className="text-[11px] text-ink-faint mt-0.5">{hint}</div>
        </div>
        <span className="font-mono text-[11px] text-ink-faint tabular-nums">{items.length}</span>
      </div>
      {items.length === 0 ? (
        <p className="text-xs text-ink-faint">Nothing to flag.</p>
      ) : (
        <div className="space-y-2.5">
          {items.map((i, idx) => (
            <InsightCard
              key={`${i.text}-${idx}`}
              kind={kind}
              title={i.text}
              priority={i.priority}
            />
          ))}
        </div>
      )}
    </div>
  );
}

export function SwotBoard({
  strengths,
  weaknesses,
  opportunities,
  risks,
}: {
  strengths: string[];
  weaknesses: string[];
  opportunities: string[];
  risks: string[];
}) {
  return (
    <Card
      eyebrow="Strategic matrix"
      title="SWOT & risk posture"
      subtitle="Structured scan surfaced directly from underlying metrics and ratios."
      bodyClassName="p-0"
    >
      <div className="grid grid-cols-1 md:grid-cols-2 divide-y md:divide-x divide-line">
        <SwotList title="Strengths" items={strengths} tone="good" />
        <SwotList title="Weaknesses" items={weaknesses} tone="warn" />
        <SwotList title="Opportunities" items={opportunities} tone="info" />
        <SwotList title="Risks" items={risks} tone="bad" />
      </div>
    </Card>
  );
}

function SwotList({
  title,
  items,
  tone,
}: {
  title: string;
  items: string[];
  tone: "good" | "warn" | "info" | "bad";
}) {
  const toneMap = {
    good: { text: "text-good", dot: "bg-good", top: "border-t-2 border-t-good" },
    warn: { text: "text-warn", dot: "bg-warn", top: "border-t-2 border-t-warn" },
    info: { text: "text-info", dot: "bg-info", top: "border-t-2 border-t-info" },
    bad: { text: "text-bad", dot: "bg-bad", top: "border-t-2 border-t-bad" },
  } as const;
  const t = toneMap[tone];
  return (
    <div className={clsx("p-5 bg-bg-card", t.top)}>
      <div className="flex items-center justify-between mb-2.5">
        <span className={clsx("text-xs font-display font-semibold", t.text)}>
          {title}
        </span>
        <span className="font-mono text-xs text-ink-faint tabular-nums">{items.length}</span>
      </div>
      {items.length === 0 ? (
        <p className="text-xs text-ink-faint">None identified.</p>
      ) : (
        <ul className="space-y-1.5 text-sm text-ink-muted">
          {items.map((s, i) => (
            <li key={`${s}-${i}`} className="flex items-start gap-2 leading-snug">
              <span className={clsx("mt-1.5 h-1.5 w-1.5 rounded-full shrink-0", t.dot)} />
              <span>{s}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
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

export function PriorityChip({ value }: { value: AnalysisPriority }) {
  return <PriorityBadge value={value} />;
}
