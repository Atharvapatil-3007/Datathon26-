import { useEffect, useMemo, useState } from "react";
import clsx from "clsx";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from "recharts";
import { Card } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { PriorityBadge } from "@/components/ui/StatusBadges";
import {
  AXIS_TICK,
  AXIS_TICK_TEXT,
  CHART_COLORS,
  RECHARTS_TOOLTIP,
} from "@/components/charts/chartTheme";
import { fmtCompactCurrency } from "@/lib/format";
import {
  formatMetricValue,
  ConfidenceFooter,
} from "./_shared";
import { BenchmarkDomainSection } from "./BenchmarkDomainSection";
import { AnalystBriefing, prefetchBriefing } from "./AnalystBriefing";
import { IssueSolutionsList } from "./solutions/IssueSolutionsList";
import {
  AnalysisSections,
  AtAGlance,
  FindingsList,
  PointList,
  SuggestionList,
  SummaryBlock,
  countHigh,
  type AnalysisSection,
} from "./AnalysisSections";
import type {
  AnalysisResult,
  BenchmarkDomainAnalysisPayload,
  ComparisonRow,
  GapItem,
} from "@/lib/types";

export function BenchmarkAnalysisView({
  result,
  onReset,
}: {
  result: AnalysisResult;
  onReset: () => void;
}) {
  // Start the AI briefing right away, whichever section the reader opens first.
  useEffect(() => prefetchBriefing(result), [result]);

  const primaryName = result.primary_entity?.display_name ?? "Your company";
  const competitorName = result.secondary_entity?.display_name ?? "Competitor";
  const marketName = result.market_entity?.display_name;
  const benchmarkDomain =
    result.domain_analysis &&
    "analysis_mode" in result.domain_analysis &&
    result.domain_analysis.analysis_mode === "competitor_market_benchmark"
      ? (result.domain_analysis as BenchmarkDomainAnalysisPayload)
      : null;

  const aheadCount = result.comparisons.filter((c) => c.status === "ahead").length;
  const behindCount = result.comparisons.filter((c) => c.status === "behind").length;
  const levelCount = result.comparisons.filter((c) => c.status === "level").length;

  const [gapFilter, setGapFilter] = useState<"all" | "behind">("all");
  const [compareScale, setCompareScale] = useState<"currency" | "percent">("currency");

  const gapChartData = useMemo(
    () =>
      result.comparisons
        .filter((r) => {
          if (r.percentage_gap === null || r.percentage_gap === undefined || !Number.isFinite(r.percentage_gap)) {
            return false;
          }
          if (gapFilter === "behind" && r.status !== "behind") return false;
          return true;
        })
        .slice(0, 12)
        .map((r) => ({
          metric: r.display_name,
          gap: Number((r.percentage_gap as number).toFixed(2)),
          status: r.status,
        })),
    [result.comparisons, gapFilter],
  );

  const currencyCompareData = useMemo(
    () =>
      result.comparisons
        .filter((r) => r.unit === "currency" && (r.primary_value !== null || r.secondary_value !== null))
        .slice(0, 6)
        .map((r) => ({
          metric: r.display_name,
          primary: r.primary_value ?? null,
          competitor: r.secondary_value ?? null,
          market: r.market_value ?? null,
        })),
    [result.comparisons],
  );

  const percentCompareData = useMemo(
    () =>
      result.comparisons
        .filter((r) => r.unit === "percent" && (r.primary_value !== null || r.secondary_value !== null))
        .slice(0, 6)
        .map((r) => ({
          metric: r.display_name,
          primary: r.primary_value ?? null,
          competitor: r.secondary_value ?? null,
          market: r.market_value ?? null,
        })),
    [result.comparisons],
  );

  const activeScale =
    compareScale === "percent" && percentCompareData.length > 0
      ? "percent"
      : currencyCompareData.length > 0
        ? "currency"
        : "percent";
  const rightChartData = activeScale === "currency" ? currencyCompareData : percentCompareData;

  const summaryAction = (
    <div className="flex items-center gap-2">
      {benchmarkDomain && (
        <span className="chip text-[11px] font-medium text-brand border-brand-muted/60 bg-brand-soft">
          Domain: {benchmarkDomain.domain_display_name}
        </span>
      )}
      <Button size="sm" onClick={onReset}>
        Change inputs
      </Button>
    </div>
  );

  const comparisonBlock = (
    <>
      {(gapChartData.length > 0 || rightChartData.length > 0) && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          <Card
            eyebrow="Relative variance"
            title="Percentage gap vs benchmark"
            subtitle="Positive values indicate outperformance; negative values indicate trailing gaps."
            className={rightChartData.length > 0 ? "lg:col-span-6" : "lg:col-span-12"}
            action={
              <div className="inline-flex rounded-md border border-line bg-bg-soft divide-x divide-line text-xs">
                <button
                  type="button"
                  onClick={() => setGapFilter("all")}
                  className={clsx(
                    "px-2.5 py-1 transition-colors",
                    gapFilter === "all" ? "bg-bg-elev text-ink font-medium" : "text-ink-muted hover:text-ink",
                  )}
                >
                  All
                </button>
                <button
                  type="button"
                  onClick={() => setGapFilter("behind")}
                  className={clsx(
                    "px-2.5 py-1 transition-colors",
                    gapFilter === "behind" ? "bg-bg-elev text-ink font-medium" : "text-ink-muted hover:text-ink",
                  )}
                >
                  Trailing ({behindCount})
                </button>
              </div>
            }
          >
            {gapChartData.length === 0 ? (
              <p className="text-sm text-ink-muted py-8 text-center">
                No trailing percentage gaps in this filter.
              </p>
            ) : (
              <div className="h-72">
                <ResponsiveContainer>
                  <BarChart data={gapChartData} layout="vertical" margin={{ top: 4, right: 20, left: 10, bottom: 4 }}>
                    <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="2 4" horizontal={false} />
                    <XAxis
                      type="number"
                      unit="%"
                      tick={AXIS_TICK}
                      stroke={CHART_COLORS.axis}
                    />
                    <YAxis
                      type="category"
                      dataKey="metric"
                      width={135}
                      tick={AXIS_TICK_TEXT}
                      stroke={CHART_COLORS.axis}
                    />
                    <ReferenceLine x={0} stroke={CHART_COLORS.axis} />
                    <Tooltip
                      {...RECHARTS_TOOLTIP}
                      formatter={(val: unknown) => [
                        typeof val === "number"
                          ? `${val >= 0 ? "+" : ""}${val.toFixed(2)}%`
                          : "Data unavailable",
                        "Gap",
                      ]}
                    />
                    <Bar dataKey="gap" radius={[3, 3, 3, 3]} maxBarSize={20} isAnimationActive={false}>
                      {gapChartData.map((row) => (
                        <Cell
                          key={row.metric}
                          fill={
                            row.status === "ahead"
                              ? CHART_COLORS.good
                              : row.status === "behind"
                                ? CHART_COLORS.bad
                                : CHART_COLORS.brand
                          }
                        />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </Card>

          {rightChartData.length > 0 && (
            <Card
              eyebrow={activeScale === "currency" ? "Scale comparison" : "Efficiency comparison"}
              title="Competitor & market comparison"
              subtitle="Direct peer comparison across your company, competitor and optional market baseline."
              className="lg:col-span-6"
              action={
                currencyCompareData.length > 0 &&
                percentCompareData.length > 0 && (
                  <div className="inline-flex rounded-md border border-line bg-bg-soft divide-x divide-line text-xs">
                    <button
                      type="button"
                      onClick={() => setCompareScale("currency")}
                      className={clsx(
                        "px-2.5 py-1 transition-colors",
                        activeScale === "currency" ? "bg-bg-elev text-ink font-medium" : "text-ink-muted hover:text-ink",
                      )}
                    >
                      Scale ($)
                    </button>
                    <button
                      type="button"
                      onClick={() => setCompareScale("percent")}
                      className={clsx(
                        "px-2.5 py-1 transition-colors",
                        activeScale === "percent" ? "bg-bg-elev text-ink font-medium" : "text-ink-muted hover:text-ink",
                      )}
                    >
                      Rates (%)
                    </button>
                  </div>
                )
              }
            >
              <div className="h-72">
                <ResponsiveContainer>
                  <BarChart data={rightChartData} margin={{ top: 8, right: 12, left: 4, bottom: 4 }}>
                    <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="2 4" vertical={false} />
                    <XAxis
                      dataKey="metric"
                      tick={AXIS_TICK_TEXT}
                      stroke={CHART_COLORS.axis}
                    />
                    <YAxis
                      tick={AXIS_TICK}
                      stroke={CHART_COLORS.axis}
                      tickFormatter={(v) =>
                        activeScale === "currency" ? fmtCompactCurrency(v) : `${v}%`
                      }
                      width={52}
                    />
                    <ReferenceLine y={0} stroke={CHART_COLORS.axis} />
                    <Tooltip
                      {...RECHARTS_TOOLTIP}
                      formatter={(val: unknown, name: string) => [
                        typeof val === "number"
                          ? activeScale === "currency"
                            ? fmtCompactCurrency(val)
                            : `${val.toFixed(2)}%`
                          : "Data unavailable",
                        name,
                      ]}
                    />
                    <Legend wrapperStyle={{ fontSize: 11, color: CHART_COLORS.tick }} />
                    <Bar dataKey="primary" name={primaryName} fill={CHART_COLORS.brand} radius={[3, 3, 0, 0]} isAnimationActive={false} />
                    <Bar dataKey="competitor" name={competitorName} fill={CHART_COLORS.slate} radius={[3, 3, 0, 0]} isAnimationActive={false} />
                    {marketName && (
                      <Bar dataKey="market" name={marketName} fill={CHART_COLORS.info} radius={[3, 3, 0, 0]} isAnimationActive={false} />
                    )}
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
          )}
        </div>
      )}

      <ComparisonTable
        rows={result.comparisons}
        primaryLabel={primaryName}
        secondaryLabel={competitorName}
        marketLabel={marketName}
      />
    </>
  );

  const findingsCount = result.insights.filter((i) => i.kind === "observation" || i.kind === "analysis").length;

  const sections: AnalysisSection[] = [
    {
      id: "briefing",
      group: "Summary",
      label: "AI analyst",
      description: "A plain-language briefing from AI agents that studied your data like a human analyst — what's happening, why, and what to do.",
      tone: "brand",
      render: () => <AnalystBriefing result={result} />,
    },
    {
      id: "overview",
      group: "Summary",
      label: "Overview",
      description: "Who you're compared against and where you stand overall.",
      tone: "brand",
      render: (go) => (
        <>
          <SummaryBlock text={result.summary_text} warnings={result.warnings} action={summaryAction} />
          <BenchmarkHero
            primaryName={primaryName}
            competitorName={competitorName}
            marketName={marketName}
            ahead={aheadCount}
            behind={behindCount}
            level={levelCount}
          />
          <AtAGlance
            go={go}
            items={[
              { id: "gaps", label: "Gaps to close", count: result.gaps.length, tone: "warn", hint: `${countHigh(result.gaps)} high priority` },
              { id: "strengths", label: "Strengths", count: result.strengths.length, tone: "good", hint: "Where you lead" },
              { id: "weaknesses", label: "Weaknesses", count: result.weaknesses.length, tone: "warn", hint: "Where you lag" },
              { id: "opportunities", label: "Opportunities", count: result.opportunities.length, tone: "info", hint: "Where to grow" },
              { id: "findings", label: "Key findings", count: findingsCount, tone: "neutral", hint: "Observations & analysis" },
              { id: "suggestions", label: "Suggestions", count: result.recommendations.length, tone: "brand", hint: `${countHigh(result.recommendations)} to do first` },
            ]}
          />
          {result.confidence && (
            <ConfidenceFooter
              overall={result.confidence.overall}
              coverage={result.confidence.metric_coverage}
              notes={result.confidence.notes}
            />
          )}
        </>
      ),
    },
    {
      id: "comparison",
      group: "Numbers",
      label: "Comparison",
      description: "Metric-by-metric comparison with the competitor and market.",
      count: result.comparisons.length,
      tone: "info",
      render: () => comparisonBlock,
    },
    {
      id: "gaps",
      group: "Numbers",
      label: "Gaps to close",
      description: "Where you trail the benchmark, ranked by impact, with targets to reach it.",
      count: result.gaps.length,
      tone: "warn",
      render: () => (
        <>
          <PriorityMatrix gaps={result.gaps} />
          <ReachTheBenchmark gaps={result.gaps.slice(0, 6)} />
        </>
      ),
    },
    {
      id: "strengths",
      group: "Assessment",
      label: "Strengths",
      description: "Where you outperform the competitor or market.",
      count: result.strengths.length,
      tone: "good",
      render: () => <PointList items={result.strengths} tone="good" empty="No areas of clear outperformance were identified." />,
    },
    {
      id: "weaknesses",
      group: "Assessment",
      label: "Weaknesses",
      description: "Where you fall behind the benchmark.",
      count: result.weaknesses.length,
      tone: "warn",
      render: () => <IssueSolutionsList result={result} source="weakness" empty="No material weaknesses versus the benchmark." />,
    },
    {
      id: "risks",
      group: "Assessment",
      label: "Risks",
      description: "Competitive risks surfaced by the comparison, grouped by severity.",
      count: result.risks.length,
      tone: "bad",
      hidden: result.risks.length === 0,
      render: () => <IssueSolutionsList result={result} source="risk" empty="No material risks were flagged." />,
    },
    {
      id: "opportunities",
      group: "Assessment",
      label: "Opportunities",
      description: "Openings the comparison suggests you can capture.",
      count: result.opportunities.length,
      tone: "info",
      render: () => <PointList items={result.opportunities} tone="info" empty="No specific opportunities were identified." />,
    },
    {
      id: "findings",
      group: "Action",
      label: "Key findings",
      description: "What the comparison shows, and what it implies.",
      count: findingsCount,
      tone: "neutral",
      render: () => <FindingsList insights={result.insights} empty="The insight engine had nothing material to flag." />,
    },
    {
      id: "suggestions",
      group: "Action",
      label: "Suggestions",
      description: "Recommended actions to reach the benchmark, ordered by priority.",
      count: result.recommendations.length,
      tone: "brand",
      render: () => <SuggestionList items={result.recommendations} empty="No recommendations were generated for this benchmark." />,
    },
    {
      id: "industry",
      group: "Action",
      label: "Industry view",
      description: "Industry-specific benchmark metrics for the detected business domain.",
      tone: "brand",
      hidden: !benchmarkDomain,
      render: () =>
        benchmarkDomain && (
          <BenchmarkDomainSection
            domainData={benchmarkDomain}
            primaryName={primaryName}
            competitorName={competitorName}
            marketName={marketName}
          />
        ),
    },
  ];

  return <AnalysisSections sections={sections} />;
}

function BenchmarkHero({
  primaryName,
  competitorName,
  marketName,
  ahead,
  behind,
  level,
}: {
  primaryName: string;
  competitorName: string;
  marketName?: string;
  ahead: number;
  behind: number;
  level: number;
}) {
  const total = ahead + behind + level;
  const aheadPct = total > 0 ? (ahead / total) * 100 : 0;
  const levelPct = total > 0 ? (level / total) * 100 : 0;
  const behindPct = total > 0 ? (behind / total) * 100 : 0;

  return (
    <div className="panel-strip overflow-hidden">
      <div className="grid grid-cols-1 md:grid-cols-3 divide-y md:divide-y-0 md:divide-x divide-line">
        <HeroTile tone="brand" label="Your company" name={primaryName} />
        <HeroTile tone="info" label="Competitor" name={competitorName} />
        {marketName ? (
          <HeroTile tone="slate" label="Market benchmark" name={marketName} />
        ) : (
          <div className="px-5 py-4 flex flex-col justify-center">
            <div className="text-xs font-medium text-ink-faint">Market benchmark</div>
            <div className="mt-1 text-sm text-ink-muted">Not provided</div>
            <div className="text-[11px] text-ink-faint mt-1">
              Optional third baseline for industry context.
            </div>
          </div>
        )}
      </div>

      <div className="px-5 py-3.5 border-t border-line bg-bg-soft/60 space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <span className="text-ink-muted font-medium">Head-to-head scorecard</span>
          <div className="flex flex-wrap items-center gap-2 font-mono tabular-nums">
            <span className="chip text-good border-good/30 bg-good-soft/60">
              <span className="inline-block h-1.5 w-1.5 rounded-full bg-good" />
              {ahead} ahead
            </span>
            <span className="chip text-ink-muted">
              <span className="inline-block h-1.5 w-1.5 rounded-full bg-ink-muted" />
              {level} at parity
            </span>
            <span className="chip text-bad border-bad/30 bg-bad-soft/60">
              <span className="inline-block h-1.5 w-1.5 rounded-full bg-bad" />
              {behind} behind
            </span>
          </div>
        </div>
        {total > 0 && (
          <div className="h-1.5 w-full rounded-full bg-bg-hover overflow-hidden flex">
            <div className="bg-good h-full" style={{ width: `${aheadPct}%` }} />
            <div className="bg-ink-muted/60 h-full" style={{ width: `${levelPct}%` }} />
            <div className="bg-bad h-full" style={{ width: `${behindPct}%` }} />
          </div>
        )}
      </div>
    </div>
  );
}

function HeroTile({
  tone,
  label,
  name,
}: {
  tone: "brand" | "info" | "slate";
  label: string;
  name: string;
}) {
  const accent =
    tone === "brand"
      ? "border-t-2 border-t-brand"
      : tone === "info"
        ? "border-t-2 border-t-info"
        : "border-t-2 border-t-slate-500";
  return (
    <div className={clsx("px-5 py-4 flex flex-col justify-center", accent)}>
      <div className="text-xs font-medium text-ink-faint">{label}</div>
      <div className="mt-1 text-base font-display font-semibold text-ink truncate" title={name}>
        {name}
      </div>
    </div>
  );
}

function ComparisonTable({
  rows,
  primaryLabel,
  secondaryLabel,
  marketLabel,
}: {
  rows: ComparisonRow[];
  primaryLabel: string;
  secondaryLabel: string;
  marketLabel?: string;
}) {
  if (rows.length === 0) {
    return (
      <Card eyebrow="Comparison" title="Head-to-head comparison">
        <p className="text-sm text-ink-muted">
          Data unavailable — no comparable metrics were found across the datasets.
        </p>
      </Card>
    );
  }

  return (
    <Card
      eyebrow="Comparison matrix"
      title="Head-to-head metric table"
      subtitle="Direction-aware — 'ahead' or 'behind' reflects whether higher or lower is favorable."
      bodyClassName="p-0"
    >
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-bg-soft/70 border-b border-line">
            <tr className="text-left text-[11px] font-medium text-ink-faint">
              <th className="px-5 py-2.5 font-medium">Metric</th>
              <th className="px-5 py-2.5 font-medium text-right">{primaryLabel}</th>
              <th className="px-5 py-2.5 font-medium text-right">{secondaryLabel}</th>
              {marketLabel && (
                <th className="px-5 py-2.5 font-medium text-right">{marketLabel}</th>
              )}
              <th className="px-5 py-2.5 font-medium text-right">Gap</th>
              <th className="px-5 py-2.5 font-medium">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {rows.map((r) => (
              <tr key={r.metric_id} className="hover:bg-bg-soft/50 transition-colors">
                <td className="px-5 py-2.5 text-ink font-medium">
                  {r.display_name}
                </td>
                <td className="px-5 py-2.5 num text-ink font-semibold">
                  {formatMetricValue(r.primary_value, r.unit)}
                </td>
                <td className="px-5 py-2.5 num text-ink-muted">
                  {formatMetricValue(r.secondary_value, r.unit)}
                </td>
                {marketLabel && (
                  <td className="px-5 py-2.5 num text-ink-faint">
                    {formatMetricValue(r.market_value, r.unit)}
                  </td>
                )}
                <td
                  className={clsx(
                    "px-5 py-2.5 num font-semibold",
                    r.status === "ahead"
                      ? "text-good"
                      : r.status === "behind"
                        ? "text-bad"
                        : "text-ink-muted",
                  )}
                >
                  {r.percentage_gap === null
                    ? "—"
                    : `${r.percentage_gap >= 0 ? "+" : ""}${r.percentage_gap.toFixed(2)}%`}
                </td>
                <td className="px-5 py-2.5">
                  <StatusPill status={r.status} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

function StatusPill({ status }: { status: ComparisonRow["status"] }) {
  const cls =
    status === "ahead"
      ? "text-good border-good/40 bg-good-soft"
      : status === "behind"
        ? "text-bad border-bad/40 bg-bad-soft"
        : status === "level"
          ? "text-ink-muted border-line bg-bg-hover"
          : "text-ink-faint border-line bg-bg-hover";
  const label =
    status === "ahead"
      ? "Ahead"
      : status === "behind"
        ? "Behind"
        : status === "level"
          ? "At benchmark"
          : "Review";
  return (
    <span
      className={clsx(
        "inline-flex items-center rounded-md border px-2 py-0.5 text-[11px] font-medium",
        cls,
      )}
    >
      {label}
    </span>
  );
}

function PriorityMatrix({ gaps }: { gaps: GapItem[] }) {
  const scatterPoints = useMemo(
    () =>
      gaps
        .filter((g) => g.percentage_gap !== null && Number.isFinite(g.percentage_gap))
        .map((g) => ({
          metric: g.display_name,
          absGap: Number(Math.abs(g.percentage_gap as number).toFixed(2)),
          signedGap: Number((g.percentage_gap as number).toFixed(2)),
          impactScore: g.priority === "high" ? 3 : g.priority === "medium" ? 2 : 1,
          priority: g.priority,
        })),
    [gaps],
  );

  if (gaps.length === 0) {
    return (
      <Card
        eyebrow="Where to focus"
        title="Priority gap matrix"
        subtitle="Impact × gap size. Nothing to close — primary is at or above parity."
      >
        <p className="text-sm text-ink-muted">
          No behind-benchmark gaps detected.
        </p>
      </Card>
    );
  }

  const midGap =
    scatterPoints.length > 0
      ? scatterPoints.reduce((acc, p) => Math.max(acc, p.absGap), 0) / 2
      : 10;

  return (
    <Card
      eyebrow="Where to focus"
      title="Priority gap matrix"
      subtitle="Scatter of absolute benchmark deficit versus priority tier — top-right flags urgent action."
      bodyClassName="p-0"
    >
      <div className="grid grid-cols-1 lg:grid-cols-12 divide-y lg:divide-y-0 lg:divide-x divide-line">
        <div className="lg:col-span-6 p-5">
          <div className="mb-2 flex items-center justify-between text-xs">
            <span className="font-medium text-ink-muted">Priority × absolute gap %</span>
            <div className="flex items-center gap-3 text-[11px] text-ink-faint">
              <span className="inline-flex items-center gap-1">
                <span className="inline-block h-2 w-2 rounded-full bg-bad" /> High
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="inline-block h-2 w-2 rounded-full bg-warn" /> Med
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="inline-block h-2 w-2 rounded-full bg-info" /> Low
              </span>
            </div>
          </div>

          {scatterPoints.length > 0 ? (
            <div className="h-64">
              <ResponsiveContainer>
                <ScatterChart margin={{ top: 12, right: 18, left: 4, bottom: 8 }}>
                  <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="3 3" />
                  <XAxis
                    type="number"
                    dataKey="absGap"
                    name="Gap"
                    unit="%"
                    tick={AXIS_TICK}
                    stroke={CHART_COLORS.axis}
                  />
                  <YAxis
                    type="number"
                    dataKey="impactScore"
                    name="Priority"
                    domain={[0.5, 3.5]}
                    ticks={[1, 2, 3]}
                    tickFormatter={(v) => (v === 3 ? "High" : v === 2 ? "Med" : v === 1 ? "Low" : "")}
                    tick={AXIS_TICK_TEXT}
                    stroke={CHART_COLORS.axis}
                    width={46}
                  />
                  <ZAxis range={[70, 120]} />
                  <ReferenceLine x={midGap} stroke={CHART_COLORS.axis} strokeDasharray="3 3" />
                  <ReferenceLine y={2} stroke={CHART_COLORS.axis} strokeDasharray="3 3" />
                  <Tooltip
                    {...RECHARTS_TOOLTIP}
                    cursor={{ strokeDasharray: "3 3", stroke: CHART_COLORS.brand }}
                    formatter={(_val: unknown, _name: string, item: any) => {
                      const p = item?.payload;
                      if (!p) return ["—", ""];
                      return [
                        `${p.signedGap.toFixed(1)}% (${p.priority} priority)`,
                        p.metric,
                      ];
                    }}
                  />
                  <Scatter name="Benchmark gaps" data={scatterPoints}>
                    {scatterPoints.map((pt) => (
                      <Cell
                        key={pt.metric}
                        fill={
                          pt.priority === "high"
                            ? CHART_COLORS.bad
                            : pt.priority === "medium"
                              ? CHART_COLORS.warn
                              : CHART_COLORS.info
                        }
                      />
                    ))}
                  </Scatter>
                </ScatterChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="h-64 flex items-center justify-center text-xs text-ink-faint">
              Percentage gaps unavailable for scatter plot.
            </div>
          )}
        </div>

        <div className="lg:col-span-6 grid grid-cols-1 sm:grid-cols-3 divide-y sm:divide-y-0 sm:divide-x divide-line">
          <PriorityBucket
            title="High priority"
            tone="bad"
            items={gaps.filter((g) => g.priority === "high")}
          />
          <PriorityBucket
            title="Medium priority"
            tone="warn"
            items={gaps.filter((g) => g.priority === "medium")}
          />
          <PriorityBucket
            title="Low priority"
            tone="info"
            items={gaps.filter((g) => g.priority === "low")}
          />
        </div>
      </div>
    </Card>
  );
}

function PriorityBucket({
  title,
  tone,
  items,
}: {
  title: string;
  tone: "bad" | "warn" | "info";
  items: GapItem[];
}) {
  const topBorder =
    tone === "bad"
      ? "border-t-2 border-t-bad"
      : tone === "warn"
        ? "border-t-2 border-t-warn"
        : "border-t-2 border-t-info";
  const textCls =
    tone === "bad" ? "text-bad" : tone === "warn" ? "text-warn" : "text-info";
  return (
    <div className={clsx("p-4", topBorder)}>
      <div className="flex items-center justify-between mb-3">
        <span className={clsx("text-xs font-display font-semibold", textCls)}>
          {title}
        </span>
        <span className="font-mono text-xs text-ink-faint tabular-nums">{items.length}</span>
      </div>
      {items.length === 0 ? (
        <p className="text-xs text-ink-faint">—</p>
      ) : (
        <ul className="space-y-2">
          {items.map((g) => (
            <li
              key={g.metric_id}
              className="text-xs text-ink flex items-center justify-between gap-2"
            >
              <span className="truncate font-medium">{g.display_name}</span>
              <span className="font-mono tabular-nums text-[11px] text-ink-muted shrink-0">
                {g.percentage_gap !== null
                  ? `${g.percentage_gap.toFixed(1)}%`
                  : "—"}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function ReachTheBenchmark({ gaps }: { gaps: GapItem[] }) {
  if (gaps.length === 0) return null;
  return (
    <Card
      eyebrow="Improvement priorities"
      title="How to close the gap"
      subtitle="Near-term milestones and long-term benchmark targets for highest-priority metrics."
    >
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {gaps.map((g) => (
          <GapCard key={g.metric_id} gap={g} />
        ))}
      </div>
    </Card>
  );
}

function GapCard({ gap }: { gap: GapItem }) {
  const hasTrack =
    gap.current_value !== null &&
    gap.long_term_target !== null &&
    gap.long_term_target !== 0;
  const attainment = hasTrack
    ? gap.direction === "lower_better" && gap.current_value! > 0
      ? Math.min(100, Math.max(0, (gap.long_term_target! / gap.current_value!) * 100))
      : Math.min(100, Math.max(0, (gap.current_value! / gap.long_term_target!) * 100))
    : null;

  return (
    <div className="rounded-lg border border-line bg-bg-soft/50 p-4">
      <div className="flex items-center justify-between gap-3">
        <div>
          <div className="text-sm font-display font-semibold text-ink">{gap.display_name}</div>
          <div className="text-[11px] text-ink-faint">
            {gap.direction === "higher_better"
              ? "Higher is better"
              : gap.direction === "lower_better"
                ? "Lower is better"
                : "Neutral direction"}
          </div>
        </div>
        <PriorityBadge value={gap.priority} />
      </div>

      {attainment !== null && (
        <div className="mt-3">
          <div className="flex items-center justify-between text-[11px] font-mono text-ink-faint mb-1">
            <span>Attainment toward benchmark</span>
            <span className="text-ink tabular-nums">{attainment.toFixed(0)}%</span>
          </div>
          <div className="h-1.5 w-full rounded-full bg-bg-hover overflow-hidden">
            <div
              className="h-full rounded-full bg-brand"
              style={{ width: `${attainment}%` }}
            />
          </div>
        </div>
      )}

      <div className="mt-3 space-y-1.5 text-sm">
        <StepRow label="Current" value={gap.current_value} unit={gap.unit} tone="bad" />
        <StepRow
          label="Near-term target"
          value={gap.near_term_target}
          unit={gap.unit}
          tone="warn"
        />
        <StepRow
          label="Benchmark"
          value={gap.long_term_target}
          unit={gap.unit}
          tone="good"
        />
      </div>

      {gap.required_improvement && (
        <div className="mt-3 rounded-md border border-line bg-bg-card px-3 py-2 text-xs text-ink-muted">
          <span className="text-brand font-medium">Required:</span>{" "}
          {gap.required_improvement}
        </div>
      )}
    </div>
  );
}

function StepRow({
  label,
  value,
  unit,
  tone,
}: {
  label: string;
  value: number | null;
  unit: GapItem["unit"];
  tone: "bad" | "warn" | "good";
}) {
  const toneCls =
    tone === "bad" ? "text-bad" : tone === "warn" ? "text-warn" : "text-good";
  const dotCls =
    tone === "bad" ? "bg-bad" : tone === "warn" ? "bg-warn" : "bg-good";
  return (
    <div className="flex items-center justify-between">
      <span className="flex items-center gap-2 text-xs text-ink-muted">
        <span className={clsx("inline-block h-1.5 w-1.5 rounded-full", dotCls)} />
        {label}
      </span>
      <span className={clsx("font-mono text-xs tabular-nums font-medium", toneCls)}>
        {formatMetricValue(value, unit)}
      </span>
    </div>
  );
}

export type { GapItem };
