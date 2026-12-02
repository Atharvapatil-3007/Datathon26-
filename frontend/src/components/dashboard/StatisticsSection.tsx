import { useMemo, useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { SectionProps, SectionShell, CHART_TOOLTIP_STYLE } from "./_shared";
import { AXIS_TICK, AXIS_TICK_TEXT, CHART_COLORS } from "@/components/charts/chartTheme";
import { BoxPlotDiagram } from "@/components/charts/BoxPlotDiagram";
import { ColumnClassBadge } from "@/components/ui/Badges";
import { fmtDecimal, fmtInt } from "@/lib/format";
import type {
  BooleanStatistics,
  CategoricalStatistics,
  ColumnProfile,
  DatetimeStatistics,
  IdStatistics,
  NumericalStatistics,
  OutlierInfo,
  TextStatistics,
} from "@/lib/types";

export function StatisticsSection({ profile }: SectionProps) {
  const eligible = useMemo(
    () =>
      profile.column_profiles.filter(
        (c) =>
          c.column_class !== "unknown" &&
          Object.keys(c.statistics).length > 0,
      ),
    [profile.column_profiles],
  );

  const [selected, setSelected] = useState<string>(eligible[0]?.name ?? "");
  const column = useMemo(
    () => eligible.find((c) => c.name === selected) ?? eligible[0],
    [selected, eligible],
  );

  const skewComparison = useMemo(
    () =>
      profile.column_profiles
        .filter((c) => c.column_class === "numerical")
        .map((c) => {
          const s = c.statistics as NumericalStatistics;
          if (
            s.mean === undefined ||
            s.median === undefined ||
            s.std === undefined ||
            !Number.isFinite(s.mean) ||
            !Number.isFinite(s.median) ||
            !Number.isFinite(s.std) ||
            s.std === 0
          ) {
            return null;
          }
          const skewIndex = Number(((s.mean - s.median) / s.std).toFixed(3));
          return {
            column: c.name,
            skewIndex,
            mean: s.mean,
            median: s.median,
          };
        })
        .filter((item): item is NonNullable<typeof item> => item !== null)
        .sort((a, b) => Math.abs(b.skewIndex) - Math.abs(a.skewIndex))
        .slice(0, 10),
    [profile.column_profiles],
  );

  if (eligible.length === 0) {
    return (
      <SectionShell title="Descriptive statistics">
        <p className="text-sm text-ink-muted">
          Data unavailable — no columns have computed statistics.
        </p>
      </SectionShell>
    );
  }

  return (
    <div className="space-y-5">
      <SectionShell
        title="Descriptive statistics"
        subtitle="Type-appropriate statistical ledger, Tukey box plot dispersion, and percentile profile."
        action={
          <select
            value={column?.name ?? ""}
            onChange={(e) => setSelected(e.target.value)}
            className="select-control min-w-[190px]"
            aria-label="Select column for statistics"
          >
            {eligible.map((c) => (
              <option key={c.name} value={c.name}>
                {c.name}
              </option>
            ))}
          </select>
        }
      >
        {column && (
          <div>
            <div className="flex flex-wrap items-center gap-2.5 mb-5">
              <ColumnClassBadge value={column.column_class} />
              <span className="font-display text-sm font-semibold text-ink">{column.name}</span>
              <span className="text-xs text-ink-faint font-mono">{column.dtype}</span>
            </div>
            <StatsRenderer column={column} />
          </div>
        )}
      </SectionShell>

      {skewComparison.length >= 2 && (
        <SectionShell
          title="Cross-column symmetry & skewness index"
          subtitle="Standardized Mean − Median divergence ((Mean − Median) / Std Dev) highlighting skewed numeric distributions."
        >
          <div className="h-56">
            <ResponsiveContainer>
              <BarChart
                data={skewComparison}
                layout="vertical"
                margin={{ top: 4, right: 24, left: 12, bottom: 4 }}
              >
                <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="2 4" horizontal={false} />
                <XAxis
                  type="number"
                  tick={AXIS_TICK}
                  axisLine={{ stroke: CHART_COLORS.axis }}
                  tickLine={false}
                />
                <YAxis
                  type="category"
                  dataKey="column"
                  width={145}
                  tick={AXIS_TICK_TEXT}
                  axisLine={false}
                  tickLine={false}
                />
                <ReferenceLine x={0} stroke={CHART_COLORS.axis} />
                <Tooltip
                  {...CHART_TOOLTIP_STYLE}
                  formatter={(v: unknown, _k, p: any) => {
                    if (typeof v !== "number") return ["—", "Skew Index"];
                    const row = p?.payload;
                    return [
                      `${v >= 0 ? "+" : ""}${v.toFixed(3)} (Mean ${fmtDecimal(row?.mean, 2)} vs Med ${fmtDecimal(row?.median, 2)})`,
                      "Symmetry index",
                    ];
                  }}
                />
                <Bar dataKey="skewIndex" radius={[3, 3, 3, 3]} maxBarSize={18} isAnimationActive={false}>
                  {skewComparison.map((d) => (
                    <Cell
                      key={d.column}
                      fill={
                        Math.abs(d.skewIndex) >= 0.5
                          ? CHART_COLORS.warn
                          : d.skewIndex >= 0
                            ? CHART_COLORS.brand
                            : CHART_COLORS.info
                      }
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </SectionShell>
      )}
    </div>
  );
}

function StatsRenderer({ column }: { column: ColumnProfile }) {
  const s = column.statistics;
  switch (column.column_class) {
    case "numerical":
      return <NumericalStats s={s as NumericalStatistics} outliers={column.outliers} />;
    case "categorical":
      return <CategoricalStats s={s as CategoricalStatistics} />;
    case "text":
      return <TextStats s={s as TextStatistics} />;
    case "date":
    case "datetime":
      return <DatetimeStats s={s as DatetimeStatistics} />;
    case "boolean":
      return <BooleanStats s={s as BooleanStatistics} />;
    case "id":
      return <IdStats s={s as IdStatistics} />;
    default:
      return <pre className="text-xs text-ink-muted">{JSON.stringify(s, null, 2)}</pre>;
  }
}

function KV({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex items-baseline justify-between border-b border-line/70 py-2 text-[13px]">
      <span className="text-ink-muted">{label}</span>
      <span className="font-mono tabular-nums text-ink">{value}</span>
    </div>
  );
}

function NumericalStats({
  s,
  outliers,
}: {
  s: NumericalStatistics;
  outliers: OutlierInfo | null;
}) {
  const percentileData = s.percentiles
    ? (["p10", "p25", "p50", "p75", "p90"] as const)
        .filter((k) => s.percentiles?.[k] !== undefined && s.percentiles?.[k] !== null && Number.isFinite(s.percentiles?.[k]))
        .map((k) => ({
          percentile: k.toUpperCase(),
          value: s.percentiles?.[k] as number,
        }))
    : [];

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-8">
        <div>
          <div className="text-xs font-medium text-ink-muted mb-2">Central tendency &amp; scale</div>
          <KV label="Count" value={fmtInt(s.count)} />
          <KV label="Mean" value={fmtDecimal(s.mean)} />
          <KV label="Median" value={fmtDecimal(s.median)} />
          <KV label="Std dev" value={fmtDecimal(s.std)} />
          <KV label="Sum" value={fmtDecimal(s.sum)} />
        </div>
        <div>
          <div className="text-xs font-medium text-ink-muted mb-2">Spread &amp; quartiles</div>
          <KV label="Min" value={fmtDecimal(s.min)} />
          <KV label="Q1 (25th)" value={fmtDecimal(s.q1)} />
          <KV label="Q3 (75th)" value={fmtDecimal(s.q3)} />
          <KV label="Max" value={fmtDecimal(s.max)} />
          <KV label="IQR (Q3 - Q1)" value={fmtDecimal(s.iqr)} />
        </div>
      </div>

      {s.min !== undefined && s.max !== undefined && s.q1 !== undefined && s.q3 !== undefined && s.max > s.min && (
        <div className="border-t border-line pt-4">
          <div className="flex items-center justify-between text-xs mb-2">
            <span className="font-medium text-ink-muted">
              Box plot &amp; Tukey outlier fences
            </span>
            <span className="font-mono text-[11px] text-ink-faint">
              IQR span: {fmtDecimal(s.q3 - s.q1, 2)}
            </span>
          </div>
          <BoxPlotDiagram
            min={s.min}
            q1={s.q1}
            median={s.median}
            mean={s.mean}
            q3={s.q3}
            max={s.max}
            lowerFence={outliers?.lower_bound}
            upperFence={outliers?.upper_bound}
            outliersCount={outliers?.count}
          />
        </div>
      )}

      {percentileData.length > 0 && (
        <div className="border-t border-line pt-5">
          <div className="flex items-center justify-between mb-3">
            <span className="text-xs font-medium text-ink-muted">Percentile progression (P10 – P90)</span>
            <span className="text-[11px] text-ink-faint font-mono">
              Median = {fmtDecimal(s.percentiles?.p50)}
            </span>
          </div>
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-center">
            <div className="lg:col-span-7 h-44">
              <ResponsiveContainer>
                <AreaChart data={percentileData} margin={{ top: 6, right: 12, left: 0, bottom: 2 }}>
                  <defs>
                    <linearGradient id="pctGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor={CHART_COLORS.info} stopOpacity={0.28} />
                      <stop offset="100%" stopColor={CHART_COLORS.info} stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="2 4" vertical={false} />
                  <XAxis
                    dataKey="percentile"
                    tick={AXIS_TICK}
                    axisLine={{ stroke: CHART_COLORS.axis }}
                    tickLine={false}
                  />
                  <YAxis
                    tick={AXIS_TICK}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip
                    {...CHART_TOOLTIP_STYLE}
                    formatter={(val: unknown) => [typeof val === "number" ? fmtDecimal(val) : "—", "Value"]}
                  />
                  <Area
                    type="monotone"
                    dataKey="value"
                    stroke={CHART_COLORS.info}
                    strokeWidth={2}
                    fill="url(#pctGrad)"
                    dot={{ r: 3.5, fill: CHART_COLORS.card, stroke: CHART_COLORS.info, strokeWidth: 1.5 }}
                    isAnimationActive={false}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
            <div className="lg:col-span-5 panel-strip grid grid-cols-5 lg:grid-cols-2 divide-x lg:divide-x-0 lg:divide-y divide-line">
              {percentileData.map((p) => (
                <div
                  key={p.percentile}
                  className="px-3 py-2 flex items-center justify-between bg-bg-soft"
                >
                  <span className="text-[11px] font-mono text-ink-faint">{p.percentile}</span>
                  <span className="font-mono text-ink text-xs font-medium tabular-nums">
                    {fmtDecimal(p.value, 2)}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function CategoricalStats({ s }: { s: CategoricalStatistics }) {
  const modePct = s.mode_ratio !== undefined && s.mode_ratio !== null ? s.mode_ratio * 100 : null;
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-6 items-start">
      <div>
        <KV label="Count" value={fmtInt(s.count)} />
        <KV label="Unique categories" value={fmtInt(s.unique_count)} />
        <KV label="Mode" value={String(s.mode ?? "—")} />
        <KV label="Mode frequency" value={fmtInt(s.mode_frequency)} />
        <KV label="Mode dominance" value={modePct !== null ? `${modePct.toFixed(2)}%` : "—"} />
      </div>
      <div className="rounded-lg border border-line bg-bg-soft p-4">
        <div className="text-xs font-medium text-ink-muted mb-1.5">Mode concentration</div>
        <div className="text-2xl font-mono font-medium text-brand tabular-nums">
          {modePct !== null ? `${modePct.toFixed(1)}%` : "—"}
        </div>
        {modePct !== null && (
          <div className="mt-2 h-1.5 rounded-full bg-bg-hover overflow-hidden">
            <div
              className="h-full rounded-full bg-brand"
              style={{ width: `${Math.min(100, Math.max(0, modePct))}%` }}
            />
          </div>
        )}
        <p className="mt-2 text-xs text-ink-muted">
          Most frequent value <span className="font-mono text-ink">{String(s.mode ?? "—")}</span> appears{" "}
          {fmtInt(s.mode_frequency)} times across {fmtInt(s.count)} populated entries.
        </p>
      </div>
    </div>
  );
}

function TextStats({ s }: { s: TextStatistics }) {
  return (
    <div className="max-w-lg">
      <KV label="Count" value={fmtInt(s.count)} />
      <KV label="Unique strings" value={fmtInt(s.unique_count)} />
      <KV label="Average length" value={s.avg_length !== undefined ? `${fmtDecimal(s.avg_length, 2)} chars` : "—"} />
      <KV label="Minimum length" value={s.min_length !== undefined ? `${fmtInt(s.min_length)} chars` : "—"} />
      <KV label="Maximum length" value={s.max_length !== undefined ? `${fmtInt(s.max_length)} chars` : "—"} />
    </div>
  );
}

function DatetimeStats({ s }: { s: DatetimeStatistics }) {
  return (
    <div className="max-w-lg">
      <KV label="Count" value={fmtInt(s.count)} />
      <KV label="Unique timestamps" value={fmtInt(s.unique_count)} />
      <KV label="Earliest" value={s.min ?? "—"} />
      <KV label="Latest" value={s.max ?? "—"} />
      <KV label="Span (days)" value={fmtInt(s.range_days)} />
    </div>
  );
}

function BooleanStats({ s }: { s: BooleanStatistics }) {
  const truePct = s.true_ratio !== undefined && s.true_ratio !== null ? s.true_ratio * 100 : null;
  const falsePct = truePct !== null ? 100 - truePct : null;
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
      <div>
        <KV label="Count" value={fmtInt(s.count)} />
        <KV label="True count" value={fmtInt(s.true_count)} />
        <KV label="False count" value={fmtInt(s.false_count)} />
        <KV label="True ratio" value={truePct !== null ? `${truePct.toFixed(2)}%` : "—"} />
      </div>
      {truePct !== null && falsePct !== null && (
        <div className="rounded-lg border border-line bg-bg-soft p-4">
          <div className="text-xs font-medium text-ink-muted mb-2">Boolean split</div>
          <div className="flex h-2.5 w-full rounded-full overflow-hidden bg-bg-hover">
            <div className="bg-good" style={{ width: `${truePct}%` }} />
            <div className="bg-bad/80" style={{ width: `${falsePct}%` }} />
          </div>
          <div className="mt-2 flex justify-between text-xs font-mono">
            <span className="text-good">True {truePct.toFixed(1)}%</span>
            <span className="text-bad">False {falsePct.toFixed(1)}%</span>
          </div>
        </div>
      )}
    </div>
  );
}

function IdStats({ s }: { s: IdStatistics }) {
  const uniqPct = (s.uniqueness_ratio ?? 0) * 100;
  return (
    <div className="max-w-lg">
      <KV label="Count" value={fmtInt(s.count)} />
      <KV label="Unique identifiers" value={fmtInt(s.unique_count)} />
      <KV label="Duplicate rows" value={fmtInt(s.duplicate_count)} />
      <KV label="Uniqueness ratio" value={`${uniqPct.toFixed(2)}%`} />
    </div>
  );
}
