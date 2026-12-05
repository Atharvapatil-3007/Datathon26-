import { useEffect, useMemo, useState } from "react";
import clsx from "clsx";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Card } from "@/components/ui/Card";
import { MetricCard } from "@/components/ui/MetricCard";
import {
  AXIS_TICK,
  AXIS_TICK_TEXT,
  CHART_COLORS,
  RECHARTS_TOOLTIP,
  SERIES_PALETTE,
} from "@/components/charts/chartTheme";
import {
  ConfidenceFooter,
  HealthCard,
  RatiosTable,
  formatMetricValue,
} from "./_shared";
import { fmtCompactCurrency } from "@/lib/format";
import { DomainIntelligenceSection } from "./DomainIntelligenceSection";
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
import type { AnalysisResult, DomainAnalysisPayload, LabeledMetric } from "@/lib/types";

const KPI_ORDER = [
  "revenue",
  "net_profit",
  "operating_profit",
  "ebitda",
  "net_margin",
  "operating_margin",
  "gross_margin",
  "cash",
  "debt",
  "equity",
  "assets",
  "customers",
  "deposits",
  "loans",
  "net_interest_income",
];

const TREND_CANDIDATES = ["revenue", "net_profit", "ebitda", "operating_profit", "cash"];
const MARGIN_SERIES_IDS = ["gross_margin", "operating_margin", "net_margin", "roe", "roa"];

export function SelfAnalysisView({
  result,
  datasetId,
}: {
  result: AnalysisResult;
  datasetId?: string;
}) {
  // Start the AI briefing right away, whichever section the reader opens first.
  useEffect(() => prefetchBriefing(result), [result]);

  const rankedMetrics = useMemo(
    () => [...result.metrics].sort((a, b) => rank(a.metric_id) - rank(b.metric_id)),
    [result.metrics],
  );

  const kpiMetrics = useMemo(
    () =>
      rankedMetrics
        .filter((m) => m.value !== null && m.status !== "unavailable")
        .slice(0, 6),
    [rankedMetrics],
  );

  const trendMetrics = useMemo(
    () =>
      rankedMetrics.filter(
        (m) =>
          TREND_CANDIDATES.includes(m.metric_id) &&
          m.period_series &&
          Object.keys(m.period_series).length > 1,
      ),
    [rankedMetrics],
  );

  const revVsProfitData = useMemo(() => {
    const rev = rankedMetrics.find((m) => m.metric_id === "revenue");
    const net = rankedMetrics.find((m) => m.metric_id === "net_profit");
    const op = rankedMetrics.find((m) => m.metric_id === "operating_profit" || m.metric_id === "ebitda");
    if (!rev?.period_series && !net?.period_series) return [];

    const periodSet = new Set<string>([
      ...Object.keys(rev?.period_series ?? {}),
      ...Object.keys(net?.period_series ?? {}),
      ...Object.keys(op?.period_series ?? {}),
    ]);
    const periods = Array.from(periodSet).sort((a, b) => a.localeCompare(b));
    if (periods.length < 2) return [];

    return periods.map((period) => ({
      period,
      revenue: rev?.period_series?.[period] ?? null,
      operating: op?.period_series?.[period] ?? null,
      netProfit: net?.period_series?.[period] ?? null,
    }));
  }, [rankedMetrics]);

  // Multi-series profitability margin trajectory across periods
  const marginSeriesInfo = useMemo(() => {
    const allSources = [...rankedMetrics, ...result.ratios];
    const available = MARGIN_SERIES_IDS.map((id) =>
      allSources.find(
        (m) =>
          m.metric_id === id &&
          m.period_series &&
          Object.keys(m.period_series).length > 1,
      ),
    ).filter((m): m is LabeledMetric => Boolean(m));

    if (available.length === 0) return { data: [], series: [] as LabeledMetric[] };

    const periods = Array.from(
      new Set(available.flatMap((m) => Object.keys(m.period_series ?? {}))),
    ).sort((a, b) => a.localeCompare(b));

    if (periods.length < 2) return { data: [], series: [] as LabeledMetric[] };

    const data = periods.map((period) => {
      const point: Record<string, string | number | null> = { period };
      for (const m of available) {
        const val = m.period_series?.[period];
        point[m.metric_id] = typeof val === "number" && Number.isFinite(val) ? Number(val.toFixed(2)) : null;
      }
      return point;
    });

    return { data, series: available };
  }, [rankedMetrics, result.ratios]);

  const currencySnapshot = useMemo(
    () =>
      rankedMetrics
        .filter(
          (m) =>
            m.unit === "currency" &&
            m.value !== null &&
            Number.isFinite(m.value) &&
            m.status !== "unavailable" &&
            ["revenue", "gross_profit", "operating_profit", "ebitda", "net_profit", "cash", "debt", "equity"].includes(
              m.metric_id,
            ),
        )
        .map((m) => ({
          name: m.display_name,
          value: m.value as number,
        })),
    [rankedMetrics],
  );

  // Percent & multiple ratio bars for visual scanning alongside the ratio table
  const percentRatios = useMemo(
    () =>
      result.ratios
        .filter(
          (r) =>
            r.unit === "percent" &&
            r.value !== null &&
            Number.isFinite(r.value) &&
            r.status !== "unavailable",
        )
        .map((r) => ({
          name: r.display_name,
          value: Number((r.value as number).toFixed(2)),
        })),
    [result.ratios],
  );

  const multipleRatios = useMemo(
    () =>
      result.ratios
        .filter(
          (r) =>
            r.unit === "ratio" &&
            r.value !== null &&
            Number.isFinite(r.value) &&
            r.status !== "unavailable",
        )
        .map((r) => ({
          name: r.display_name,
          value: Number((r.value as number).toFixed(2)),
        })),
    [result.ratios],
  );

  const [revVisible, setRevVisible] = useState({
    revenue: true,
    operating: true,
    netProfit: true,
  });
  const [ratioView, setRatioView] = useState<"percent" | "ratio">(
    percentRatios.length > 0 ? "percent" : "ratio",
  );

  const toggleRevSeries = (key: keyof typeof revVisible) => {
    setRevVisible((prev) => {
      const next = { ...prev, [key]: !prev[key] };
      if (!next.revenue && !next.operating && !next.netProfit) return prev;
      return next;
    });
  };

  const risks = result.risks;
  const strengths = result.strengths;
  const opportunities = result.opportunities;

  const weaknesses = result.weaknesses;
  const findingsCount = result.insights.filter((i) => i.kind === "observation" || i.kind === "analysis").length;
  const hasDomain = Boolean(result.domain_analysis && "industry_kpis" in result.domain_analysis);

  const kpiBlock = kpiMetrics.length > 0 && (
        <section>
          <div className="mb-3 flex items-baseline justify-between">
            <div>
              <div className="eyebrow">Financial overview</div>
              <h2 className="heading-2 mt-1">Key financial KPIs</h2>
            </div>
            <div className="text-[11px] text-ink-faint font-mono tabular-nums">
              {kpiMetrics.length} of {rankedMetrics.length} shown
            </div>
          </div>
          <div className="panel-strip grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 divide-x divide-y divide-line overflow-hidden">
            {kpiMetrics.map((m, i) => (
              <ExecMetric key={m.metric_id} metric={m} emphasise={i === 0} />
            ))}
          </div>
        </section>
      );

  const performanceBlock = (
    <>
      {(revVsProfitData.length > 0 || marginSeriesInfo.data.length > 0) && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          {revVsProfitData.length > 0 && (
            <Card
              eyebrow="Performance trajectory"
              title="Revenue & profit performance"
              subtitle="Multi-period progression comparing top-line revenue against operating and net earnings."
              className={marginSeriesInfo.data.length > 0 ? "lg:col-span-7" : "lg:col-span-12"}
              action={
                <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                  <SeriesToggleBtn
                    active={revVisible.revenue}
                    color={CHART_COLORS.brand}
                    label="Revenue"
                    onClick={() => toggleRevSeries("revenue")}
                  />
                  <SeriesToggleBtn
                    active={revVisible.operating}
                    color={CHART_COLORS.info}
                    label="Operating"
                    onClick={() => toggleRevSeries("operating")}
                  />
                  <SeriesToggleBtn
                    active={revVisible.netProfit}
                    color={CHART_COLORS.good}
                    label="Net Profit"
                    onClick={() => toggleRevSeries("netProfit")}
                  />
                </div>
              }
            >
              <div className="h-72">
                <ResponsiveContainer>
                  <ComposedChart data={revVsProfitData} margin={{ top: 8, right: 16, left: 4, bottom: 4 }}>
                    <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="2 4" vertical={false} />
                    <XAxis
                      dataKey="period"
                      tick={AXIS_TICK}
                      stroke={CHART_COLORS.axis}
                    />
                    <YAxis
                      tick={AXIS_TICK}
                      stroke={CHART_COLORS.axis}
                      tickFormatter={(v) => fmtCompactCurrency(v)}
                      width={58}
                    />
                    <ReferenceLine y={0} stroke={CHART_COLORS.axis} />
                    <Tooltip
                      {...RECHARTS_TOOLTIP}
                      formatter={(val: unknown, name: string) => [
                        typeof val === "number" ? fmtCompactCurrency(val) : "Data unavailable",
                        name,
                      ]}
                    />
                    {revVisible.revenue && (
                      <Bar
                        dataKey="revenue"
                        name="Revenue"
                        fill={CHART_COLORS.brand}
                        radius={[3, 3, 0, 0]}
                        maxBarSize={38}
                        isAnimationActive={false}
                      />
                    )}
                    {revVisible.operating && (
                      <Line
                        type="monotone"
                        dataKey="operating"
                        name="Operating / EBITDA"
                        stroke={CHART_COLORS.info}
                        strokeWidth={2}
                        dot={{ r: 3 }}
                        connectNulls={false}
                        isAnimationActive={false}
                      />
                    )}
                    {revVisible.netProfit && (
                      <Line
                        type="monotone"
                        dataKey="netProfit"
                        name="Net Profit"
                        stroke={CHART_COLORS.good}
                        strokeWidth={2.5}
                        dot={{ r: 3.5 }}
                        connectNulls={false}
                        isAnimationActive={false}
                      />
                    )}
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            </Card>
          )}

          {marginSeriesInfo.data.length > 0 && (
            <Card
              eyebrow="Profitability efficiency"
              title="Margin & return trends"
              subtitle="Multi-series percentage trajectory across reported fiscal periods."
              className={revVsProfitData.length > 0 ? "lg:col-span-5" : "lg:col-span-12"}
            >
              <div className="h-72">
                <ResponsiveContainer>
                  <LineChart data={marginSeriesInfo.data} margin={{ top: 8, right: 16, left: -4, bottom: 4 }}>
                    <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="2 4" vertical={false} />
                    <XAxis dataKey="period" tick={AXIS_TICK} stroke={CHART_COLORS.axis} />
                    <YAxis unit="%" tick={AXIS_TICK} stroke={CHART_COLORS.axis} width={44} />
                    <ReferenceLine y={0} stroke={CHART_COLORS.axis} />
                    <Tooltip
                      {...RECHARTS_TOOLTIP}
                      formatter={(val: unknown, name: string) => [
                        typeof val === "number" ? `${val.toFixed(2)}%` : "Data unavailable",
                        name,
                      ]}
                    />
                    <Legend wrapperStyle={{ fontSize: 11, color: CHART_COLORS.tick }} />
                    {marginSeriesInfo.series.map((m, idx) => (
                      <Line
                        key={m.metric_id}
                        type="monotone"
                        dataKey={m.metric_id}
                        name={m.display_name}
                        stroke={SERIES_PALETTE[idx % SERIES_PALETTE.length]}
                        strokeWidth={2}
                        dot={{ r: 3 }}
                        connectNulls={false}
                        isAnimationActive={false}
                      />
                    ))}
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </Card>
          )}
        </div>
      )}

      {trendMetrics.length > 0 && (
        <section>
          <div className="mb-3">
            <div className="eyebrow">Metric trends</div>
            <h2 className="heading-2 mt-1">Period-by-period series</h2>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {trendMetrics.slice(0, 4).map((m) => (
              <TrendCard key={m.metric_id} metric={m} />
            ))}
          </div>
        </section>
      )}

      {revVsProfitData.length === 0 && currencySnapshot.length >= 2 && (
        <Card
          eyebrow="Financial scale"
          title="Key monetary metrics comparison"
          subtitle="Side-by-side magnitude of reported and derived monetary figures."
        >
          <div className="h-64">
            <ResponsiveContainer>
              <BarChart data={currencySnapshot} margin={{ top: 8, right: 16, left: 8, bottom: 4 }}>
                <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="3 3" vertical={false} />
                <XAxis
                  dataKey="name"
                  tick={AXIS_TICK_TEXT}
                  stroke={CHART_COLORS.axis}
                />
                <YAxis
                  tick={AXIS_TICK}
                  stroke={CHART_COLORS.axis}
                  tickFormatter={(v) => fmtCompactCurrency(v)}
                  width={56}
                />
                <Tooltip
                  {...RECHARTS_TOOLTIP}
                  formatter={(v: unknown) => [
                    typeof v === "number" ? fmtCompactCurrency(v) : "Data unavailable",
                    "Value",
                  ]}
                />
                <Bar dataKey="value" radius={[3, 3, 0, 0]} maxBarSize={44}>
                  {currencySnapshot.map((_, i) => (
                    <Cell key={i} fill={SERIES_PALETTE[i % SERIES_PALETTE.length]} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      )}

      {revVsProfitData.length === 0 &&
        marginSeriesInfo.data.length === 0 &&
        trendMetrics.length === 0 &&
        currencySnapshot.length < 2 && (
          <p className="rounded-xl border border-dashed border-line-strong px-6 py-10 text-center text-sm text-ink-muted">
            The dataset doesn't contain multi-period figures, so there are no performance trends to chart.
          </p>
        )}
    </>
  );

  const ratiosBlock = (
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        <div
          className={
            percentRatios.length >= 2 || multipleRatios.length >= 2
              ? "lg:col-span-7"
              : "lg:col-span-12"
          }
        >
          <RatiosTable
            ratios={result.ratios}
            title="Financial ratios"
            subtitle="Only ratios whose input metrics were present in the dataset are shown."
          />
        </div>
        {(percentRatios.length >= 2 || multipleRatios.length >= 2) && (
          <Card
            eyebrow="Ratio distribution"
            title={
              ratioView === "ratio" && multipleRatios.length >= 2
                ? "Leverage & solvency multiples"
                : "Margin & return profile"
            }
            subtitle={
              ratioView === "ratio" && multipleRatios.length >= 2
                ? "Ratio multiples (x) derived from balance sheet & income statements."
                : "Percentage-denominated efficiency & return benchmarks."
            }
            className="lg:col-span-5"
            action={
              percentRatios.length >= 2 &&
              multipleRatios.length >= 2 && (
                <div className="inline-flex rounded-md border border-line bg-bg-soft divide-x divide-line text-xs">
                  <button
                    type="button"
                    onClick={() => setRatioView("percent")}
                    className={clsx(
                      "px-2 py-1 transition-colors",
                      ratioView === "percent" ? "bg-bg-elev text-ink font-medium" : "text-ink-muted hover:text-ink",
                    )}
                  >
                    Rates %
                  </button>
                  <button
                    type="button"
                    onClick={() => setRatioView("ratio")}
                    className={clsx(
                      "px-2 py-1 transition-colors",
                      ratioView === "ratio" ? "bg-bg-elev text-ink font-medium" : "text-ink-muted hover:text-ink",
                    )}
                  >
                    Multiples (x)
                  </button>
                </div>
              )
            }
          >
            {(() => {
              const isMult = ratioView === "ratio" && multipleRatios.length >= 2;
              const chartItems = isMult ? multipleRatios : percentRatios;
              return (
                <div className="h-64">
                  <ResponsiveContainer>
                    <BarChart
                      data={chartItems}
                      layout="vertical"
                      margin={{ top: 4, right: 20, left: 6, bottom: 4 }}
                    >
                      <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="2 4" horizontal={false} />
                      <XAxis
                        type="number"
                        unit={isMult ? "x" : "%"}
                        tick={AXIS_TICK}
                        stroke={CHART_COLORS.axis}
                      />
                      <YAxis
                        type="category"
                        dataKey="name"
                        width={130}
                        tick={AXIS_TICK_TEXT}
                        stroke={CHART_COLORS.axis}
                      />
                      <ReferenceLine x={0} stroke={CHART_COLORS.axis} />
                      <Tooltip
                        {...RECHARTS_TOOLTIP}
                        formatter={(v: unknown) => [
                          typeof v === "number"
                            ? isMult
                              ? `${v.toFixed(2)}x`
                              : `${v.toFixed(2)}%`
                            : "Data unavailable",
                          isMult ? "Multiple" : "Rate",
                        ]}
                      />
                      <Bar
                        dataKey="value"
                        fill={isMult ? CHART_COLORS.brand : CHART_COLORS.info}
                        radius={[0, 3, 3, 0]}
                        maxBarSize={18}
                        isAnimationActive={false}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              );
            })()}
          </Card>
        )}
      </div>
  );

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
      description: "The headline story: summary, key KPIs, overall financial health and what the analysis found.",
      tone: "brand",
      render: (go) => (
        <>
          <SummaryBlock text={result.summary_text} warnings={result.warnings} />
          {kpiBlock}
          <AtAGlance
            go={go}
            items={[
              { id: "strengths", label: "Strengths", count: strengths.length, tone: "good", hint: "What's working well" },
              { id: "weaknesses", label: "Weaknesses", count: weaknesses.length, tone: "warn", hint: "Areas to improve" },
              { id: "risks", label: "Risks", count: risks.length, tone: "bad", hint: `${countHigh(risks)} high severity` },
              { id: "opportunities", label: "Opportunities", count: opportunities.length, tone: "info", hint: "Where to grow" },
              { id: "findings", label: "Key findings", count: findingsCount, tone: "neutral", hint: "Observations & analysis" },
              { id: "suggestions", label: "Suggestions", count: result.recommendations.length, tone: "brand", hint: `${countHigh(result.recommendations)} to do first` },
            ]}
          />
          {result.financial_health && <HealthCard health={result.financial_health} />}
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
      id: "performance",
      group: "Numbers",
      label: "Performance",
      description: "How revenue, profit and margins have moved across periods.",
      tone: "info",
      render: () => performanceBlock,
    },
    {
      id: "ratios",
      group: "Numbers",
      label: "Ratios",
      description: "Profitability, efficiency, liquidity and leverage ratios computed from your data.",
      count: result.ratios.filter((r) => r.value !== null && r.status !== "unavailable").length,
      tone: "info",
      render: () => ratiosBlock,
    },
    {
      id: "strengths",
      group: "Assessment",
      label: "Strengths",
      description: "What the business is doing well, according to its own figures.",
      count: strengths.length,
      tone: "good",
      render: () => <PointList items={strengths} tone="good" empty="No clear strengths were identified in the current data." />,
    },
    {
      id: "weaknesses",
      group: "Assessment",
      label: "Weaknesses",
      description: "Areas that are underperforming and are worth improving.",
      count: weaknesses.length,
      tone: "warn",
      render: () => <IssueSolutionsList result={result} source="weakness" empty="No material weaknesses were identified." />,
    },
    {
      id: "risks",
      group: "Assessment",
      label: "Risks",
      description: "Signals that could hurt performance, grouped by severity.",
      count: risks.length,
      tone: "bad",
      render: () => <IssueSolutionsList result={result} source="risk" empty="No material risks were flagged." />,
    },
    {
      id: "opportunities",
      group: "Assessment",
      label: "Opportunities",
      description: "Where the data suggests room to grow or improve returns.",
      count: opportunities.length,
      tone: "info",
      render: () => <PointList items={opportunities} tone="info" empty="No specific opportunities were identified in the current data." />,
    },
    {
      id: "findings",
      group: "Action",
      label: "Key findings",
      description: "What the data directly shows, and what those numbers imply.",
      count: findingsCount,
      tone: "neutral",
      render: () => <FindingsList insights={result.insights} empty="The insight engine had nothing material to flag." />,
    },
    {
      id: "suggestions",
      group: "Action",
      label: "Suggestions",
      description: "Recommended next steps, ordered by priority.",
      count: result.recommendations.length,
      tone: "brand",
      render: () => <SuggestionList items={result.recommendations} empty="No recommendations were generated for this dataset." />,
    },
    {
      id: "industry",
      group: "Action",
      label: "Industry view",
      description: "Industry-specific KPIs, forecasts and scenarios for the detected business domain.",
      tone: "brand",
      hidden: !hasDomain,
      render: () =>
        hasDomain && (
          <DomainIntelligenceSection
            datasetId={datasetId ?? result.primary_entity?.entity_id}
            domainData={result.domain_analysis as DomainAnalysisPayload}
          />
        ),
    },
  ];

  return <AnalysisSections sections={sections} />;
}

function ExecMetric({
  metric,
  emphasise,
}: {
  metric: LabeledMetric;
  emphasise?: boolean;
}) {
  const series = seriesToArray(metric.period_series);
  const prev = series.length > 1 ? series[series.length - 2].value : null;
  const curr = series.length > 1 ? series[series.length - 1].value : null;
  const change =
    prev !== null && curr !== null && prev !== 0
      ? ((curr - prev) / Math.abs(prev)) * 100
      : null;
  const comparisonLabel =
    series.length > 1
      ? `vs ${series[series.length - 2].period}`
      : undefined;

  return (
    <MetricCard
      label={metric.display_name}
      value={metric.value}
      unit={metric.unit}
      status={metric.status}
      changePct={change}
      comparisonLabel={comparisonLabel}
      trend={series.length > 1 ? series.map((p) => p.value) : undefined}
      hint={metric.notes[0]}
      emphasise={emphasise}
    />
  );
}

function TrendCard({ metric }: { metric: LabeledMetric }) {
  const series = seriesToArray(metric.period_series).map((p) => ({
    period: p.period,
    value: p.value,
  }));
  const min = Math.min(...series.map((p) => p.value));
  const max = Math.max(...series.map((p) => p.value));
  const span = max - min || Math.abs(max) * 0.1 || 1;
  const domain: [number, number] = [min - span * 0.1, max + span * 0.1];

  const first = series[0]?.value;
  const last = series[series.length - 1]?.value;
  const delta =
    series.length > 1 && first !== undefined && first !== 0 && last !== undefined
      ? ((last - first) / Math.abs(first)) * 100
      : null;

  return (
    <Card>
      <div className="flex items-start justify-between gap-4">
        <div>
          <div className="text-xs font-medium text-ink-muted">{metric.display_name}</div>
          <div className="mt-1 text-2xl font-mono font-medium text-ink tabular-nums">
            {formatMetricValue(metric.value, metric.unit)}
          </div>
        </div>
        <div className="text-right">
          <div className="text-[11px] font-mono text-ink-faint">
            {series[0]?.period} – {series[series.length - 1]?.period}
          </div>
          {delta !== null && (
            <div
              className={
                delta >= 0
                  ? "mt-0.5 text-xs font-mono text-good tabular-nums"
                  : "mt-0.5 text-xs font-mono text-bad tabular-nums"
              }
            >
              {delta >= 0 ? "+" : ""}
              {delta.toFixed(1)}% overall
            </div>
          )}
        </div>
      </div>
      <div className="mt-3 h-44">
        <ResponsiveContainer>
          <AreaChart data={series} margin={{ top: 6, right: 6, left: 0, bottom: 0 }}>
            <defs>
              <linearGradient id={`grad-${metric.metric_id}`} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={CHART_COLORS.brand} stopOpacity={0.28} />
                <stop offset="100%" stopColor={CHART_COLORS.brand} stopOpacity={0} />
              </linearGradient>
            </defs>
            <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="3 3" vertical={false} />
            <XAxis
              dataKey="period"
              tick={AXIS_TICK}
              stroke={CHART_COLORS.axis}
            />
            <YAxis
              tick={AXIS_TICK}
              stroke={CHART_COLORS.axis}
              domain={domain}
              tickFormatter={(v) => shortNumber(v)}
              width={48}
            />
            <Tooltip
              {...RECHARTS_TOOLTIP}
              formatter={(v: unknown) => [
                typeof v === "number" ? formatMetricValue(v, metric.unit) : "Data unavailable",
                metric.display_name,
              ]}
            />
            <Area
              type="monotone"
              dataKey="value"
              stroke={CHART_COLORS.brand}
              strokeWidth={2}
              fill={`url(#grad-${metric.metric_id})`}
              dot={{ r: 3, stroke: CHART_COLORS.brand, fill: CHART_COLORS.card, strokeWidth: 1.5 }}
              activeDot={{ r: 4.5 }}
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </Card>
  );
}

function rank(id: string): number {
  const i = KPI_ORDER.indexOf(id);
  return i === -1 ? 999 : i;
}

interface SeriesPoint {
  period: string;
  value: number;
}

function seriesToArray(series: Record<string, number> | null): SeriesPoint[] {
  if (!series) return [];
  const entries = Object.entries(series)
    .filter(([_, v]) => typeof v === "number" && Number.isFinite(v))
    .map(([k, v]) => ({ period: k, value: Number(v) }));
  entries.sort((a, b) => a.period.localeCompare(b.period));
  return entries;
}

function shortNumber(v: number): string {
  return fmtCompactCurrency(v);
}

function SeriesToggleBtn({
  active,
  color,
  label,
  onClick,
}: {
  active: boolean;
  color: string;
  label: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={clsx(
        "inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 transition-colors",
        active
          ? "border-line-strong bg-bg-elev text-ink font-medium"
          : "border-line bg-bg-soft text-ink-faint opacity-60 hover:opacity-100",
      )}
    >
      <span
        className="h-2 w-2 rounded-sm"
        style={{ backgroundColor: active ? color : "#4b5563" }}
      />
      <span>{label}</span>
    </button>
  );
}
