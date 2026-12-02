import { useMemo, useState } from "react";
import clsx from "clsx";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { SectionProps, SectionShell, CHART_TOOLTIP_STYLE } from "./_shared";
import {
  AXIS_TICK,
  AXIS_TICK_TEXT,
  CHART_COLORS,
  SERIES_PALETTE,
} from "@/components/charts/chartTheme";
import { ColumnClassBadge } from "@/components/ui/Badges";
import { fmtDecimal, fmtInt, fmtPercent } from "@/lib/format";
import type {
  CategoricalDistribution,
  ColumnProfile,
  HistogramDistribution,
  NumericalStatistics,
} from "@/lib/types";

type DisplayScale = "count" | "pct";

export function DistributionsSection({ profile }: SectionProps) {
  const eligible = useMemo(
    () =>
      profile.column_profiles.filter(
        (c) =>
          (c.column_class === "numerical" ||
            c.column_class === "categorical" ||
            c.column_class === "boolean") &&
          Object.keys(c.distribution).length > 0,
      ),
    [profile.column_profiles],
  );

  const [selected, setSelected] = useState<string>(eligible[0]?.name ?? "");
  const [scale, setScale] = useState<DisplayScale>("count");
  const [showCdf, setShowCdf] = useState(true);

  const column = useMemo(
    () => eligible.find((c) => c.name === selected) ?? eligible[0],
    [selected, eligible],
  );

  if (eligible.length === 0) {
    return (
      <SectionShell eyebrow="Distributions" title="Value distributions">
        <p className="text-sm text-ink-muted">
          Data unavailable — no numerical, categorical, or boolean columns with distribution data.
        </p>
      </SectionShell>
    );
  }

  return (
    <SectionShell
      eyebrow="Distribution explorer"
      title="Interactive distributions"
      subtitle="Binned histograms with cumulative density curve and mean/median markers for numerical columns; ranked shares for categorical fields."
      action={
        <div className="flex flex-wrap items-center gap-2">
          {column?.column_class === "numerical" && (
            <button
              type="button"
              onClick={() => setShowCdf((v) => !v)}
              className={clsx(
                "rounded-md border px-2.5 py-1 text-xs font-medium transition-colors",
                showCdf
                  ? "border-info/50 bg-info-soft text-info"
                  : "border-line bg-bg-soft text-ink-muted hover:text-ink",
              )}
            >
              Cumulative % {showCdf ? "On" : "Off"}
            </button>
          )}
          <div className="inline-flex rounded-md border border-line bg-bg-soft divide-x divide-line text-xs">
            <button
              type="button"
              onClick={() => setScale("count")}
              className={clsx(
                "px-2.5 py-1 font-medium transition-colors",
                scale === "count" ? "bg-bg-elev text-ink" : "text-ink-muted hover:text-ink",
              )}
            >
              Count
            </button>
            <button
              type="button"
              onClick={() => setScale("pct")}
              className={clsx(
                "px-2.5 py-1 font-medium transition-colors",
                scale === "pct" ? "bg-bg-elev text-ink" : "text-ink-muted hover:text-ink",
              )}
            >
              Share %
            </button>
          </div>
          <select
            value={column?.name ?? ""}
            onChange={(e) => setSelected(e.target.value)}
            className="select-control min-w-[200px]"
            aria-label="Select column for distribution"
          >
            {eligible.map((c) => (
              <option key={c.name} value={c.name}>
                {c.name} ({c.column_class})
              </option>
            ))}
          </select>
        </div>
      }
    >
      <div className="mb-4 flex flex-wrap gap-1.5">
        {eligible.slice(0, 14).map((c) => {
          const active = c.name === column?.name;
          return (
            <button
              key={c.name}
              type="button"
              onClick={() => setSelected(c.name)}
              className={clsx(
                "inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs transition-colors",
                active
                  ? "border-brand-muted bg-brand-soft text-ink font-medium"
                  : "border-line bg-bg-soft text-ink-muted hover:text-ink hover:bg-bg-hover",
              )}
            >
              <span
                className={clsx(
                  "h-1.5 w-1.5 rounded-full",
                  c.column_class === "numerical"
                    ? "bg-brand"
                    : c.column_class === "categorical"
                      ? "bg-info"
                      : "bg-good",
                )}
              />
              <span className="truncate max-w-[140px]">{c.name}</span>
            </button>
          );
        })}
      </div>

      {column && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-line bg-bg-soft px-4 py-2.5">
            <div className="flex flex-wrap items-center gap-2.5">
              <ColumnClassBadge value={column.column_class} />
              <span className="text-sm font-display font-semibold text-ink">{column.name}</span>
              <span className="text-xs text-ink-faint font-mono">{column.dtype}</span>
              {"shape" in column.distribution &&
                (column.distribution as HistogramDistribution).shape && (
                  <span className="chip text-[11px] capitalize text-brand border-brand-muted/50 bg-brand-soft">
                    {(column.distribution as HistogramDistribution).shape?.replace(/_/g, " ")}
                  </span>
                )}
            </div>
            <div className="flex flex-wrap items-center gap-4 text-xs font-mono text-ink-muted tabular-nums">
              <span>Non-null: {fmtInt(column.non_null)}</span>
              <span>Unique: {fmtInt(column.unique_count)}</span>
              <span>Missing: {fmtPercent(column.missing_ratio)}</span>
            </div>
          </div>

          <DistChart column={column} scale={scale} showCdf={showCdf} />
        </div>
      )}
    </SectionShell>
  );
}

function DistChart({
  column,
  scale,
  showCdf,
}: {
  column: ColumnProfile;
  scale: DisplayScale;
  showCdf: boolean;
}) {
  if (column.column_class === "numerical") {
    return (
      <Histogram
        dist={column.distribution as HistogramDistribution}
        stats={column.statistics as NumericalStatistics}
        totalNonNull={column.non_null}
        scale={scale}
        showCdf={showCdf}
      />
    );
  }
  return <FrequencyBars dist={column.distribution as CategoricalDistribution} scale={scale} />;
}

function findBinLabelForValue(
  bins: number[] | undefined,
  value: number | null | undefined,
  labels: string[],
): string | null {
  if (value === null || value === undefined || !bins || bins.length < 2) return null;
  for (let i = 0; i < labels.length; i++) {
    const lo = bins[i];
    const hi = bins[i + 1];
    if (lo === undefined || hi === undefined) continue;
    const isLast = i === labels.length - 1;
    if (value >= lo && (value < hi || (isLast && value <= hi))) {
      return labels[i];
    }
  }
  return null;
}

function Histogram({
  dist,
  stats,
  totalNonNull,
  scale,
  showCdf,
}: {
  dist: HistogramDistribution;
  stats: NumericalStatistics;
  totalNonNull: number;
  scale: DisplayScale;
  showCdf: boolean;
}) {
  const counts = dist.counts ?? [];
  if (counts.length === 0) {
    return <p className="text-sm text-ink-muted">Histogram data unavailable for this column.</p>;
  }

  const sumCounts = counts.reduce((a, b) => a + b, 0) || totalNonNull;
  let running = 0;
  const data = counts.map((count, i) => {
    running += count;
    const lo = dist.bins?.[i];
    const hi = dist.bins?.[i + 1] ?? lo;
    const rangeLabel =
      lo !== undefined && hi !== undefined
        ? `${fmtDecimal(lo, 2)} – ${fmtDecimal(hi, 2)}`
        : `Bin ${i + 1}`;
    const pct = sumCounts > 0 ? Number(((count / sumCounts) * 100).toFixed(2)) : null;
    const cdfPct = sumCounts > 0 ? Number(((running / sumCounts) * 100).toFixed(1)) : null;
    return {
      label: lo !== undefined ? `${fmtDecimal(lo, 2)}` : `B${i + 1}`,
      range: rangeLabel,
      count,
      pct,
      cdfPct,
    };
  });

  const labels = data.map((d) => d.label);
  const meanBin = findBinLabelForValue(dist.bins, stats?.mean, labels);
  const medianBin = findBinLabelForValue(dist.bins, stats?.median, labels);
  const dataKey = scale === "pct" ? "pct" : "count";

  return (
    <div className="space-y-4">
      <div className="h-72">
        <ResponsiveContainer>
          <ComposedChart data={data} margin={{ left: 0, right: showCdf ? 10 : 16, top: 14, bottom: 4 }}>
            <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="2 4" vertical={false} />
            <XAxis
              dataKey="label"
              tick={AXIS_TICK}
              axisLine={{ stroke: CHART_COLORS.axis }}
              tickLine={false}
            />
            <YAxis
              yAxisId="left"
              tick={AXIS_TICK}
              axisLine={false}
              tickLine={false}
              tickFormatter={scale === "pct" ? (v) => `${v}%` : undefined}
              width={48}
            />
            {showCdf && (
              <YAxis
                yAxisId="right"
                orientation="right"
                domain={[0, 100]}
                unit="%"
                tick={{ ...AXIS_TICK, fill: CHART_COLORS.info }}
                axisLine={false}
                tickLine={false}
                width={44}
              />
            )}
            <Tooltip
              {...CHART_TOOLTIP_STYLE}
              formatter={(value: unknown, name: string, payload: any) => {
                if (typeof value !== "number") return ["Data unavailable", name];
                const row = payload?.payload;
                if (name === "Cumulative %") {
                  return [`${value.toFixed(1)}% of observations ≤ bin upper edge`, name];
                }
                if (scale === "pct") {
                  return [`${value.toFixed(1)}% (${fmtInt(row?.count ?? 0)} rows)`, "Bin share"];
                }
                return [
                  row?.pct !== null && row?.pct !== undefined
                    ? `${fmtInt(value)} rows (${row.pct.toFixed(1)}%)`
                    : `${fmtInt(value)} rows`,
                  "Frequency",
                ];
              }}
              labelFormatter={(_lbl, payload) =>
                `Bin interval: ${(payload?.[0]?.payload as any)?.range ?? _lbl}`
              }
            />
            {meanBin && (
              <ReferenceLine
                yAxisId="left"
                x={meanBin}
                stroke={CHART_COLORS.warn}
                strokeDasharray="4 4"
                label={{
                  value: "Mean",
                  position: "top",
                  fill: CHART_COLORS.warn,
                  fontSize: 10,
                  fontFamily: "'IBM Plex Mono', monospace",
                }}
              />
            )}
            {medianBin && (
              <ReferenceLine
                yAxisId="left"
                x={medianBin}
                stroke={CHART_COLORS.info}
                strokeDasharray="2 3"
                label={{
                  value: medianBin === meanBin ? "Mean / Med" : "Median",
                  position: medianBin === meanBin ? "top" : "insideTopRight",
                  fill: CHART_COLORS.info,
                  fontSize: 10,
                  fontFamily: "'IBM Plex Mono', monospace",
                }}
              />
            )}
            <Bar
              yAxisId="left"
              dataKey={dataKey}
              name={scale === "pct" ? "Share %" : "Count"}
              fill={CHART_COLORS.brand}
              radius={[3, 3, 0, 0]}
              maxBarSize={36}
              isAnimationActive={false}
            />
            {showCdf && (
              <Line
                yAxisId="right"
                type="monotone"
                dataKey="cdfPct"
                name="Cumulative %"
                stroke={CHART_COLORS.info}
                strokeWidth={2}
                dot={{ r: 2.5, fill: CHART_COLORS.card, stroke: CHART_COLORS.info, strokeWidth: 1.5 }}
                isAnimationActive={false}
              />
            )}
          </ComposedChart>
        </ResponsiveContainer>
      </div>

      {stats && (stats.mean !== undefined || stats.median !== undefined) && (
        <div className="panel-strip grid grid-cols-2 sm:grid-cols-5 divide-y sm:divide-y-0 sm:divide-x divide-line text-xs">
          <StatCell label="Min" value={fmtDecimal(stats.min ?? dist.min, 2)} />
          <StatCell label="Mean" value={fmtDecimal(stats.mean, 2)} tone="text-warn" />
          <StatCell label="Median" value={fmtDecimal(stats.median, 2)} tone="text-info" />
          <StatCell label="Std dev" value={fmtDecimal(stats.std, 2)} />
          <StatCell label="Max" value={fmtDecimal(stats.max ?? dist.max, 2)} />
        </div>
      )}
    </div>
  );
}

function StatCell({ label, value, tone }: { label: string; value: string; tone?: string }) {
  return (
    <div className="px-3.5 py-2.5 flex items-center justify-between gap-2">
      <span className="text-[11px] font-medium text-ink-faint">{label}</span>
      <span className={clsx("font-mono font-semibold tabular-nums", tone ?? "text-ink")}>
        {value}
      </span>
    </div>
  );
}

function FrequencyBars({
  dist,
  scale,
}: {
  dist: CategoricalDistribution;
  scale: DisplayScale;
}) {
  const data = (dist.top_values ?? []).map((v) => ({
    value: v.value === null ? "null" : String(v.value),
    count: v.count,
    pct: Number(((v.ratio ?? 0) * 100).toFixed(2)),
    ratio: v.ratio,
  }));

  if (data.length === 0) {
    return <p className="text-sm text-ink-muted">Data unavailable — no values to display.</p>;
  }

  const dataKey = scale === "pct" ? "pct" : "count";

  return (
    <div className="space-y-4">
      <div className="h-72">
        <ResponsiveContainer>
          <BarChart
            data={data}
            layout="vertical"
            margin={{ left: 12, right: 24, top: 4, bottom: 4 }}
          >
            <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="2 4" horizontal={false} />
            <XAxis
              type="number"
              tick={AXIS_TICK}
              axisLine={{ stroke: CHART_COLORS.axis }}
              tickLine={false}
              tickFormatter={scale === "pct" ? (v) => `${v}%` : undefined}
            />
            <YAxis
              type="category"
              dataKey="value"
              tick={AXIS_TICK_TEXT}
              axisLine={false}
              tickLine={false}
              width={155}
            />
            <Tooltip
              {...CHART_TOOLTIP_STYLE}
              formatter={(value: unknown, _key, payload) => {
                if (typeof value !== "number") return ["Data unavailable", "Count"];
                const row = (payload as any)?.payload;
                if (scale === "pct") {
                  return [`${value.toFixed(1)}% (${fmtInt(row?.count ?? 0)} rows)`, "Share"];
                }
                return [
                  `${fmtInt(value)} (${(((row?.ratio ?? 0) as number) * 100).toFixed(1)}%)`,
                  "Count",
                ];
              }}
            />
            <Bar dataKey={dataKey} radius={[0, 3, 3, 0]} maxBarSize={22} isAnimationActive={false}>
              {data.map((_, i) => (
                <Cell key={i} fill={SERIES_PALETTE[i % SERIES_PALETTE.length]} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      {dist.other_count > 0 && (
        <div className="rounded-lg border border-line bg-bg-soft px-3.5 py-2 text-xs text-ink-muted flex items-center justify-between">
          <span>Remaining tail categories ({fmtInt(dist.unique_count)} unique values total)</span>
          <span className="font-mono text-ink tabular-nums">{fmtInt(dist.other_count)} rows</span>
        </div>
      )}
    </div>
  );
}
