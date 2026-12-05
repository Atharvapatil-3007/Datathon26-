import { useEffect, useMemo, useState } from "react";
import clsx from "clsx";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Card } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { InsightCard } from "@/components/ui/InsightCard";
import { MetricStatusBadge } from "@/components/ui/StatusBadges";
import { ScoreRing } from "@/components/ui/ScoreRing";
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
  HealthCard,
} from "./_shared";
import { MergerDomainSection } from "./MergerDomainSection";
import { AnalystBriefing, prefetchBriefing } from "./AnalystBriefing";
import { IssueSolutionsList } from "./solutions/IssueSolutionsList";
import {
  AnalysisSections,
  AtAGlance,
  FindingsList,
  SuggestionList,
  SummaryBlock,
  countHigh,
  type AnalysisSection,
} from "./AnalysisSections";
import type {
  AnalysisResult,
  LabeledMetric,
  MergerDomainAnalysisPayload,
  SynergyItem,
} from "@/lib/types";

const COMPARE_ORDER = [
  "revenue",
  "net_profit",
  "operating_profit",
  "ebitda",
  "assets",
  "liabilities",
  "equity",
  "debt",
  "cash",
  "customers",
  "gross_margin",
  "operating_margin",
  "net_margin",
  "roa",
  "roe",
  "debt_to_equity",
  "current_ratio",
];

export function MergerAnalysisView({
  result,
  onReset,
}: {
  result: AnalysisResult;
  onReset: () => void;
}) {
  // Start the AI briefing right away, whichever section the reader opens first.
  useEffect(() => prefetchBriefing(result), [result]);

  const primary = useMemo(
    () => new Map((result.primary_entity?.metrics ?? []).map((m) => [m.metric_id, m])),
    [result.primary_entity],
  );
  const secondary = useMemo(
    () => new Map((result.secondary_entity?.metrics ?? []).map((m) => [m.metric_id, m])),
    [result.secondary_entity],
  );
  const combined = useMemo(
    () =>
      new Map(
        [...(result.combined_scenario?.metrics ?? []), ...result.ratios].map((m) => [
          m.metric_id,
          m,
        ]),
      ),
    [result.combined_scenario, result.ratios],
  );

  const rows = useMemo(
    () =>
      COMPARE_ORDER.map((id) => ({
        id,
        p: primary.get(id),
        s: secondary.get(id),
        c: combined.get(id),
      })).filter((r) => r.p || r.s || r.c),
    [primary, secondary, combined],
  );

  const currencyChartData = useMemo(
    () =>
      rows
        .filter(({ p, s, c }) => {
          const anchor = c ?? p ?? s;
          return (
            anchor?.unit === "currency" &&
            ((p?.value !== null && p?.value !== undefined) ||
              (s?.value !== null && s?.value !== undefined) ||
              (c?.value !== null && c?.value !== undefined))
          );
        })
        .slice(0, 7)
        .map(({ p, s, c }) => {
          const anchor = (c ?? p ?? s)!;
          return {
            metric: anchor.display_name,
            primary: p?.value ?? null,
            secondary: s?.value ?? null,
            combined: c?.value ?? null,
          };
        }),
    [rows],
  );

  const contributionData = useMemo(
    () =>
      rows
        .filter(({ p, s, c }) => {
          const anchor = c ?? p ?? s;
          return (
            anchor?.unit === "currency" &&
            typeof p?.value === "number" &&
            typeof s?.value === "number" &&
            p.value > 0 &&
            s.value > 0
          );
        })
        .slice(0, 6)
        .map(({ p, s, c }) => {
          const anchor = (c ?? p ?? s)!;
          const pv = p!.value as number;
          const sv = s!.value as number;
          const total = pv + sv;
          return {
            metric: anchor.display_name,
            primaryShare: Number(((pv / total) * 100).toFixed(1)),
            secondaryShare: Number(((sv / total) * 100).toFixed(1)),
            primaryRaw: pv,
            secondaryRaw: sv,
          };
        }),
    [rows],
  );

  const percentChartData = useMemo(
    () =>
      rows
        .filter(({ p, s, c }) => {
          const anchor = c ?? p ?? s;
          return (
            anchor?.unit === "percent" &&
            ((p?.value !== null && p?.value !== undefined) ||
              (s?.value !== null && s?.value !== undefined) ||
              (c?.value !== null && c?.value !== undefined))
          );
        })
        .slice(0, 6)
        .map(({ p, s, c }) => {
          const anchor = (c ?? p ?? s)!;
          return {
            metric: anchor.display_name,
            primary: p?.value ?? null,
            secondary: s?.value ?? null,
            combined: c?.value ?? null,
          };
        }),
    [rows],
  );

  const ratioChartData = useMemo(
    () =>
      rows
        .filter(({ p, s, c }) => {
          const anchor = c ?? p ?? s;
          return (
            anchor?.unit === "ratio" &&
            ((p?.value !== null && p?.value !== undefined) ||
              (s?.value !== null && s?.value !== undefined) ||
              (c?.value !== null && c?.value !== undefined))
          );
        })
        .slice(0, 6)
        .map(({ p, s, c }) => {
          const anchor = (c ?? p ?? s)!;
          return {
            metric: anchor.display_name,
            primary: p?.value ?? null,
            secondary: s?.value ?? null,
            combined: c?.value ?? null,
          };
        }),
    [rows],
  );

  const [rateMode, setRateMode] = useState<"percent" | "ratio">(
    percentChartData.length > 0 ? "percent" : "ratio",
  );
  const [entityVisible, setEntityVisible] = useState({
    primary: true,
    secondary: true,
    combined: true,
  });
  const toggleEntity = (k: keyof typeof entityVisible) => {
    setEntityVisible((prev) => {
      const next = { ...prev, [k]: !prev[k] };
      if (!next.primary && !next.secondary && !next.combined) return prev;
      return next;
    });
  };

  const attractiveness = result.warnings
    .map((w) => w.match(/Combination Attractiveness Score:\s*([\d.]+)/))
    .find(Boolean)?.[1];

  const primaryName = result.primary_entity?.display_name ?? "Company A";
  const secondaryName = result.secondary_entity?.display_name ?? "Company B";
  const mergerDomain =
    result.domain_analysis &&
    "analysis_mode" in result.domain_analysis &&
    result.domain_analysis.analysis_mode === "merger_partnership_analysis"
      ? (result.domain_analysis as MergerDomainAnalysisPayload)
      : null;
  const activeRatesData =
    rateMode === "ratio" && ratioChartData.length > 0 ? ratioChartData : percentChartData;
  const isRatioMode = rateMode === "ratio" && ratioChartData.length > 0;

  const summaryAction = (
    <div className="flex items-center gap-2">
      {mergerDomain && (
        <span className="chip text-[11px] font-medium text-brand border-brand-muted/60 bg-brand-soft">
          Domain: {mergerDomain.domain_display_name}
        </span>
      )}
      <Button onClick={onReset} size="sm">
        Change inputs
      </Button>
    </div>
  );

  const financialsBlock = (
    <>
      {(currencyChartData.length > 0 || percentChartData.length > 0 || ratioChartData.length > 0) && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          {currencyChartData.length > 0 && (
            <Card
              eyebrow="Scale comparison"
              title="Primary vs secondary vs combined"
              subtitle="Monetary figures across entities — click entity pills to isolate series."
              className={percentChartData.length > 0 || ratioChartData.length > 0 ? "lg:col-span-7" : "lg:col-span-12"}
              action={
                <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                  <EntityToggle
                    active={entityVisible.primary}
                    color={CHART_COLORS.slate}
                    label={primaryName}
                    onClick={() => toggleEntity("primary")}
                  />
                  <EntityToggle
                    active={entityVisible.secondary}
                    color={CHART_COLORS.info}
                    label={secondaryName}
                    onClick={() => toggleEntity("secondary")}
                  />
                  <EntityToggle
                    active={entityVisible.combined}
                    color={CHART_COLORS.brand}
                    label="Combined"
                    onClick={() => toggleEntity("combined")}
                  />
                </div>
              }
            >
              <div className="h-72">
                <ResponsiveContainer>
                  <BarChart data={currencyChartData} margin={{ top: 8, right: 12, left: 4, bottom: 4 }}>
                    <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="2 4" vertical={false} />
                    <XAxis
                      dataKey="metric"
                      tick={AXIS_TICK_TEXT}
                      stroke={CHART_COLORS.axis}
                    />
                    <YAxis
                      tick={AXIS_TICK}
                      stroke={CHART_COLORS.axis}
                      tickFormatter={(v) => fmtCompactCurrency(v)}
                      width={52}
                    />
                    <ReferenceLine y={0} stroke={CHART_COLORS.axis} />
                    <Tooltip
                      {...RECHARTS_TOOLTIP}
                      formatter={(val: unknown, name: string) => [
                        typeof val === "number" ? fmtCompactCurrency(val) : "Data unavailable",
                        name,
                      ]}
                    />
                    {entityVisible.primary && (
                      <Bar dataKey="primary" name={primaryName} fill={CHART_COLORS.slate} radius={[3, 3, 0, 0]} isAnimationActive={false} />
                    )}
                    {entityVisible.secondary && (
                      <Bar dataKey="secondary" name={secondaryName} fill={CHART_COLORS.info} radius={[3, 3, 0, 0]} isAnimationActive={false} />
                    )}
                    {entityVisible.combined && (
                      <Bar dataKey="combined" name="Combined" fill={CHART_COLORS.brand} radius={[3, 3, 0, 0]} isAnimationActive={false} />
                    )}
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
          )}

          {(percentChartData.length > 0 || ratioChartData.length > 0) && (
            <Card
              eyebrow="Efficiency profile"
              title={isRatioMode ? "Leverage & solvency multiples" : "Profitability & return rates"}
              subtitle={isRatioMode ? "Multiple (x) ratios across entities." : "Percentage margins & return ratios across entities."}
              className={currencyChartData.length > 0 ? "lg:col-span-5" : "lg:col-span-12"}
              action={
                percentChartData.length > 0 &&
                ratioChartData.length > 0 && (
                  <div className="inline-flex rounded-md border border-line bg-bg-soft divide-x divide-line text-xs">
                    <button
                      type="button"
                      onClick={() => setRateMode("percent")}
                      className={`px-2 py-1 ${rateMode === "percent" ? "bg-bg-elev text-ink font-medium" : "text-ink-muted"}`}
                    >
                      Margin %
                    </button>
                    <button
                      type="button"
                      onClick={() => setRateMode("ratio")}
                      className={`px-2 py-1 ${rateMode === "ratio" ? "bg-bg-elev text-ink font-medium" : "text-ink-muted"}`}
                    >
                      Ratio (x)
                    </button>
                  </div>
                )
              }
            >
              <div className="h-72">
                <ResponsiveContainer>
                  <BarChart data={activeRatesData} margin={{ top: 8, right: 12, left: -8, bottom: 4 }}>
                    <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="2 4" vertical={false} />
                    <XAxis
                      dataKey="metric"
                      tick={AXIS_TICK_TEXT}
                      stroke={CHART_COLORS.axis}
                    />
                    <YAxis
                      unit={isRatioMode ? "x" : "%"}
                      tick={AXIS_TICK}
                      stroke={CHART_COLORS.axis}
                    />
                    <ReferenceLine y={0} stroke={CHART_COLORS.axis} />
                    <Tooltip
                      {...RECHARTS_TOOLTIP}
                      formatter={(val: unknown, name: string) => [
                        typeof val === "number"
                          ? isRatioMode
                            ? `${val.toFixed(2)}x`
                            : `${val.toFixed(2)}%`
                          : "Data unavailable",
                        name,
                      ]}
                    />
                    <Legend wrapperStyle={{ fontSize: 11, color: CHART_COLORS.tick }} />
                    <Bar dataKey="primary" name={primaryName} fill={CHART_COLORS.slate} radius={[3, 3, 0, 0]} isAnimationActive={false} />
                    <Bar dataKey="secondary" name={secondaryName} fill={CHART_COLORS.info} radius={[3, 3, 0, 0]} isAnimationActive={false} />
                    <Bar dataKey="combined" name="Combined" fill={CHART_COLORS.brand} radius={[3, 3, 0, 0]} isAnimationActive={false} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
          )}
        </div>
      )}

      {contributionData.length > 0 && (
        <Card
          eyebrow="Scale attribution"
          title="Combined entity contribution share"
          subtitle={`Relative share contributed by ${primaryName} vs ${secondaryName} across positive monetary accounts.`}
        >
          <div className="h-56">
            <ResponsiveContainer>
              <BarChart
                data={contributionData}
                layout="vertical"
                margin={{ top: 4, right: 20, left: 10, bottom: 4 }}
              >
                <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="3 3" horizontal={false} />
                <XAxis
                  type="number"
                  domain={[0, 100]}
                  unit="%"
                  tick={AXIS_TICK}
                  stroke={CHART_COLORS.axis}
                />
                <YAxis
                  type="category"
                  dataKey="metric"
                  width={125}
                  tick={AXIS_TICK_TEXT}
                  stroke={CHART_COLORS.axis}
                />
                <Tooltip
                  {...RECHARTS_TOOLTIP}
                  formatter={(val: unknown, name: string, payload) => {
                    if (typeof val !== "number") return ["Data unavailable", name];
                    const row = (payload as any)?.payload;
                    const raw = name === primaryName ? row?.primaryRaw : row?.secondaryRaw;
                    return [
                      typeof raw === "number"
                        ? `${val.toFixed(1)}% (${fmtCompactCurrency(raw)})`
                        : `${val.toFixed(1)}%`,
                      name,
                    ];
                  }}
                />
                <Legend wrapperStyle={{ fontSize: 11, color: CHART_COLORS.tick }} />
                <Bar
                  dataKey="primaryShare"
                  name={primaryName}
                  stackId="share"
                  fill={CHART_COLORS.brand}
                  maxBarSize={20}
                />
                <Bar
                  dataKey="secondaryShare"
                  name={secondaryName}
                  stackId="share"
                  fill={CHART_COLORS.info}
                  radius={[0, 3, 3, 0]}
                  maxBarSize={20}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      )}

      {currencyChartData.length === 0 &&
        percentChartData.length === 0 &&
        ratioChartData.length === 0 &&
        contributionData.length === 0 && (
          <p className="rounded-xl border border-dashed border-line-strong px-6 py-10 text-center text-sm text-ink-muted">
            Not enough comparable figures across both entities to chart.
          </p>
        )}
    </>
  );

  const scenarioBlock = result.combined_scenario && (
        <Card
          eyebrow="Scenario table"
          title={result.combined_scenario.label}
          subtitle={`Hypothetical combination of ${primaryName} + ${secondaryName}. Values retain full provenance.`}
          bodyClassName="p-0"
        >
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-bg-soft/70 border-b border-line">
                <tr className="text-left text-[11px] font-medium text-ink-faint">
                  <th className="px-5 py-2.5 font-medium">Metric</th>
                  <th className="px-5 py-2.5 font-medium text-right">{primaryName}</th>
                  <th className="px-5 py-2.5 font-medium text-right">{secondaryName}</th>
                  <th className="px-5 py-2.5 font-medium text-right">Combined</th>
                  <th className="px-5 py-2.5 font-medium">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {rows.map(({ id, p, s, c }) => {
                  const anchor = c ?? p ?? s;
                  if (!anchor) return null;
                  return (
                    <tr key={id} className="hover:bg-bg-soft/50 transition-colors">
                      <td className="px-5 py-2.5 text-ink font-medium">
                        {anchor.display_name}
                      </td>
                      <td className="px-5 py-2.5 num text-ink-muted">
                        {p ? formatMetricValue(p.value, p.unit) : "—"}
                      </td>
                      <td className="px-5 py-2.5 num text-ink-muted">
                        {s ? formatMetricValue(s.value, s.unit) : "—"}
                      </td>
                      <td className="px-5 py-2.5 num text-ink font-semibold">
                        {c ? formatMetricValue(c.value, c.unit) : "—"}
                      </td>
                      <td className="px-5 py-2.5">
                        {c && <MetricStatusBadge value={c.status} />}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {result.combined_scenario.caveats.length > 0 && (
            <div className="px-5 py-3.5 border-t border-line bg-bg-soft/50">
              <div className="text-xs font-medium text-ink-faint mb-2">Scenario caveats</div>
              <ul className="space-y-1 text-xs text-ink-muted">
                {result.combined_scenario.caveats.map((c) => (
                  <li key={c}>· {c}</li>
                ))}
              </ul>
            </div>
          )}
        </Card>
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
      description: "Who is being combined, how attractive the deal looks, and the pro-forma combined figures.",
      tone: "brand",
      render: (go) => (
        <>
          <SummaryBlock text={result.summary_text} warnings={result.warnings} action={summaryAction} />
          <CombinationHero
            primaryName={primaryName}
            secondaryName={secondaryName}
            attractiveness={attractiveness}
            combinedLabel={result.combined_scenario?.label}
          />
          <AtAGlance
            go={go}
            items={[
              { id: "synergies", label: "Synergies", count: result.synergies.length, tone: "good", hint: "Value the deal could create" },
              { id: "risks", label: "Risks", count: result.risks.length, tone: "bad", hint: `${countHigh(result.risks)} high severity` },
              { id: "findings", label: "Key findings", count: findingsCount, tone: "neutral", hint: "Observations & analysis" },
              { id: "suggestions", label: "Suggestions", count: result.recommendations.length, tone: "brand", hint: `${countHigh(result.recommendations)} to do first` },
            ]}
          />
          {scenarioBlock}
          {result.financial_health && (
            <HealthCard
              health={result.financial_health}
              title="Combined financial health"
              subtitle="Scored against the self-analysis rubric applied to the combined scenario."
            />
          )}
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
      id: "financials",
      group: "Numbers",
      label: "Financials",
      description: "Primary vs partner vs combined: scale, efficiency and each side's contribution.",
      tone: "info",
      render: () => financialsBlock,
    },
    {
      id: "synergies",
      group: "Assessment",
      label: "Synergies",
      description: "Revenue, cost and other synergies supported by the financial metrics.",
      count: result.synergies.length,
      tone: "good",
      render: () => <SynergiesCard synergies={result.synergies} />,
    },
    {
      id: "risks",
      group: "Assessment",
      label: "Risks",
      description: "Integration and financial risks of the combination, grouped by severity.",
      count: result.risks.length,
      tone: "bad",
      render: () => <IssueSolutionsList result={result} source="risk" empty="No material risks were flagged for this combination." />,
    },
    {
      id: "findings",
      group: "Action",
      label: "Key findings",
      description: "What the combined data shows, and what it implies.",
      count: findingsCount,
      tone: "neutral",
      render: () => <FindingsList insights={result.insights} empty="The insight engine had nothing material to flag." />,
    },
    {
      id: "suggestions",
      group: "Action",
      label: "Suggestions",
      description: "Recommended next steps for the deal, ordered by priority.",
      count: result.recommendations.length,
      tone: "brand",
      render: () => <SuggestionList items={result.recommendations} empty="No recommendations were generated for this combination." />,
    },
    {
      id: "industry",
      group: "Action",
      label: "Industry view",
      description: "Industry-specific merger metrics for the detected business domain.",
      tone: "brand",
      hidden: !mergerDomain,
      render: () =>
        mergerDomain && (
          <MergerDomainSection domainData={mergerDomain} primaryName={primaryName} secondaryName={secondaryName} />
        ),
    },
  ];

  return <AnalysisSections sections={sections} />;
}

function CombinationHero({
  primaryName,
  secondaryName,
  attractiveness,
  combinedLabel,
}: {
  primaryName: string;
  secondaryName: string;
  attractiveness?: string;
  combinedLabel?: string;
}) {
  const score = attractiveness ? parseFloat(attractiveness) : null;
  return (
    <div className="panel-strip grid grid-cols-1 lg:grid-cols-12 divide-y lg:divide-y-0 lg:divide-x divide-line overflow-hidden">
      <div className="lg:col-span-4 px-5 py-4 border-t-2 border-t-brand">
        <div className="text-xs font-medium text-brand">Primary entity</div>
        <div className="mt-1 text-base font-display font-semibold text-ink truncate" title={primaryName}>
          {primaryName}
        </div>
      </div>

      <div className="lg:col-span-3 px-5 py-4 border-t-2 border-t-info flex items-center gap-3">
        <span className="text-ink-faint font-mono text-sm">+</span>
        <div className="min-w-0">
          <div className="text-xs font-medium text-info">Partner / target</div>
          <div className="mt-1 text-base font-display font-semibold text-ink truncate" title={secondaryName}>
            {secondaryName}
          </div>
        </div>
      </div>

      <div className="lg:col-span-5 px-5 py-4 bg-bg-elev/60 flex items-center justify-between gap-4">
        <div className="min-w-0">
          <div className="eyebrow">Combined scenario</div>
          <div className="mt-1 text-base font-display font-semibold text-ink text-balance">
            {combinedLabel ?? `${primaryName} + ${secondaryName}`}
          </div>
          <div className="mt-1 text-xs text-ink-faint">
            Hypothetical pro-forma combination — not a forecast.
          </div>
        </div>
        {score !== null && !Number.isNaN(score) && (
          <div className="shrink-0">
            <ScoreRing score={score} size="sm" label="Score" />
          </div>
        )}
      </div>
    </div>
  );
}

function SynergiesCard({ synergies }: { synergies: SynergyItem[] }) {
  const revenue = synergies.filter((s) => s.kind === "revenue");
  const cost = synergies.filter((s) => s.kind === "cost");
  const other = synergies.filter(
    (s) => s.kind !== "revenue" && s.kind !== "cost",
  );

  return (
    <Card
      eyebrow="Value creation"
      title="Potential synergies"
      subtitle="Fired only when supported by the underlying financial metrics."
    >
      {synergies.length === 0 ? (
        <p className="text-sm text-ink-muted">
          No quantifiable synergies could be identified from the current data.
        </p>
      ) : (
        <div className="space-y-4">
          {revenue.length > 0 && <SynergyList title="Revenue synergies" items={revenue} />}
          {cost.length > 0 && <SynergyList title="Cost synergies" items={cost} />}
          {other.length > 0 && <SynergyList title="Other synergies" items={other} />}
        </div>
      )}
    </Card>
  );
}

function SynergyList({ title, items }: { title: string; items: SynergyItem[] }) {
  return (
    <div>
      <div className="text-xs font-display font-semibold text-good mb-2">
        {title}
      </div>
      <div className="space-y-2">
        {items.map((s) => (
          <InsightCard
            key={s.title}
            kind="opportunity"
            title={
              <div className="flex items-center justify-between gap-3">
                <span>{s.title}</span>
                {s.magnitude_hint && (
                  <span className="text-[11px] text-ink-faint capitalize font-mono">
                    {s.magnitude_hint.replace(/_/g, " ")}
                  </span>
                )}
              </div>
            }
            body={s.description}
          />
        ))}
      </div>
    </div>
  );
}

function EntityToggle({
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
        "inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 transition-colors max-w-[140px]",
        active
          ? "border-line-strong bg-bg-elev text-ink font-medium"
          : "border-line bg-bg-soft text-ink-faint opacity-60 hover:opacity-100",
      )}
      title={label}
    >
      <span
        className="h-2 w-2 rounded-sm shrink-0"
        style={{ backgroundColor: active ? color : "#4b5563" }}
      />
      <span className="truncate">{label}</span>
    </button>
  );
}

export type { LabeledMetric };
