import { useMemo, useState } from "react";
import clsx from "clsx";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from "recharts";
import { SectionProps, SectionShell, Kpi, Bar as RatioBar, CHART_TOOLTIP_STYLE } from "./_shared";
import { AXIS_TICK, AXIS_TICK_TEXT, CHART_COLORS } from "@/components/charts/chartTheme";
import { BoxPlotDiagram } from "@/components/charts/BoxPlotDiagram";
import { FOCUS_RING, onActivateKey } from "@/lib/a11y";
import { fmtDecimal, fmtInt, fmtPercent } from "@/lib/format";
import type { NumericalStatistics } from "@/lib/types";

export function OutliersSection({ profile }: SectionProps) {
  const numericCols = useMemo(
    () =>
      profile.column_profiles.filter(
        (c) => c.column_class === "numerical" && c.outliers,
      ),
    [profile.column_profiles],
  );

  const rows = useMemo(
    () =>
      [...numericCols].sort(
        (a, b) => (b.outliers?.ratio ?? 0) - (a.outliers?.ratio ?? 0),
      ),
    [numericCols],
  );

  const [focusedColName, setFocusedColName] = useState<string>(rows[0]?.name ?? "");
  const focusedCol = useMemo(
    () => rows.find((r) => r.name === focusedColName) ?? rows[0],
    [rows, focusedColName],
  );

  if (numericCols.length === 0) {
    return (
      <SectionShell
        title="Outlier counts, ratios & IQR bounds"
        subtitle="IQR-based outlier flags. Profiling reports anomalies without modifying source data."
      >
        <p className="text-sm text-ink-muted">
          Data unavailable — no numerical columns available for outlier analysis.
        </p>
      </SectionShell>
    );
  }

  const flaggedCols = rows.filter((c) => (c.outliers?.count ?? 0) > 0);
  const totalOutliers = rows.reduce((sum, c) => sum + (c.outliers?.count ?? 0), 0);
  const peak = rows[0];

  const chartData = rows.slice(0, 12).map((c) => ({
    column: c.name,
    pct: Number(((c.outliers?.ratio ?? 0) * 100).toFixed(2)),
    count: c.outliers?.count ?? 0,
  }));

  const scatterData = rows.map((c) => ({
    column: c.name,
    outlierPct: Number(((c.outliers?.ratio ?? 0) * 100).toFixed(2)),
    qualityScore: Number(c.quality_score.toFixed(1)),
    count: c.outliers?.count ?? 0,
  }));

  const focusedStats = focusedCol?.statistics as NumericalStatistics | undefined;
  const focusedOutliers = focusedCol?.outliers;
  const canRenderBoxPlot =
    focusedStats &&
    focusedStats.min !== undefined &&
    focusedStats.max !== undefined &&
    focusedStats.q1 !== undefined &&
    focusedStats.q3 !== undefined &&
    focusedStats.max > focusedStats.min;

  return (
    <div className="space-y-5">
      <div className="panel-strip grid grid-cols-2 sm:grid-cols-4 divide-y sm:divide-y-0 sm:divide-x divide-line">
        <Kpi label="Numeric columns" value={fmtInt(rows.length)} />
        <Kpi
          label="Cols with outliers"
          value={fmtInt(flaggedCols.length)}
          tone={flaggedCols.length > 0 ? "warn" : "good"}
        />
        <Kpi
          label="Total outlier points"
          value={fmtInt(totalOutliers)}
          tone={totalOutliers > 0 ? "warn" : "good"}
        />
        <Kpi
          label="Highest outlier rate"
          value={peak?.outliers ? fmtPercent(peak.outliers.ratio) : "—"}
          hint={peak ? peak.name : undefined}
          tone={(peak?.outliers?.ratio ?? 0) > 0.05 ? "bad" : "info"}
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <SectionShell
          title="Outlier rate vs column quality"
          subtitle="Scatter of Tukey anomaly percentage vs column quality score (bubble size = outlier count)."
          className="lg:col-span-6"
        >
          <div className="h-64">
            <ResponsiveContainer>
              <ScatterChart margin={{ top: 10, right: 18, left: -4, bottom: 8 }}>
                <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="2 4" />
                <XAxis
                  type="number"
                  dataKey="outlierPct"
                  name="Outlier %"
                  unit="%"
                  tick={AXIS_TICK}
                  stroke={CHART_COLORS.axis}
                />
                <YAxis
                  type="number"
                  dataKey="qualityScore"
                  name="Quality"
                  domain={[0, 100]}
                  tick={AXIS_TICK}
                  stroke={CHART_COLORS.axis}
                />
                <ZAxis type="number" dataKey="count" range={[60, 260]} />
                <ReferenceLine
                  x={5}
                  stroke={CHART_COLORS.bad}
                  strokeDasharray="3 3"
                  label={{
                    value: "5% threshold",
                    position: "insideTopRight",
                    fill: CHART_COLORS.bad,
                    fontSize: 10,
                    fontFamily: "'IBM Plex Mono', monospace",
                  }}
                />
                <Tooltip
                  {...CHART_TOOLTIP_STYLE}
                  cursor={{ strokeDasharray: "3 3", stroke: CHART_COLORS.brand }}
                  formatter={(_v: unknown, _n: string, item: any) => {
                    const p = item?.payload;
                    if (!p) return ["—", ""];
                    return [
                      `${p.outlierPct}% (${fmtInt(p.count)} outliers) · Quality ${p.qualityScore}`,
                      p.column,
                    ];
                  }}
                />
                <Scatter
                  name="Numeric columns"
                  data={scatterData}
                  onClick={(pt: any) => {
                    if (pt?.column) setFocusedColName(pt.column);
                  }}
                  isAnimationActive={false}
                >
                  {scatterData.map((d) => (
                    <Cell
                      key={d.column}
                      cursor="pointer"
                      fill={
                        d.outlierPct > 5
                          ? CHART_COLORS.bad
                          : d.outlierPct > 0
                            ? CHART_COLORS.warn
                            : CHART_COLORS.good
                      }
                      stroke={d.column === focusedCol?.name ? "#f3f4f6" : "transparent"}
                      strokeWidth={d.column === focusedCol?.name ? 2 : 0}
                    />
                  ))}
                </Scatter>
              </ScatterChart>
            </ResponsiveContainer>
          </div>
        </SectionShell>

        <SectionShell
          title="Tukey box-plot & fence inspector"
          subtitle="Interquartile box, median/mean spread, and min/max excursion relative to 1.5×IQR fences."
          className="lg:col-span-6"
          action={
            <select
              value={focusedCol?.name ?? ""}
              onChange={(e) => setFocusedColName(e.target.value)}
              className="select-control min-w-[170px]"
              aria-label="Select column for box-plot inspector"
            >
              {rows.map((r) => (
                <option key={r.name} value={r.name}>
                  {r.name} ({fmtPercent(r.outliers?.ratio ?? 0)})
                </option>
              ))}
            </select>
          }
        >
          {focusedCol && canRenderBoxPlot && focusedStats ? (
            <div className="space-y-4">
              <BoxPlotDiagram
                min={focusedStats.min!}
                q1={focusedStats.q1!}
                median={focusedStats.median}
                mean={focusedStats.mean}
                q3={focusedStats.q3!}
                max={focusedStats.max!}
                lowerFence={focusedOutliers?.lower_bound}
                upperFence={focusedOutliers?.upper_bound}
                outliersCount={focusedOutliers?.count}
              />
              <div className="panel-strip grid grid-cols-3 divide-x divide-line text-xs">
                <div className="px-3 py-2">
                  <div className="text-[11px] text-ink-faint">Lower fence</div>
                  <div className="font-mono text-ink mt-0.5 tabular-nums">
                    {focusedOutliers?.lower_bound !== null && focusedOutliers?.lower_bound !== undefined
                      ? fmtDecimal(focusedOutliers.lower_bound, 2)
                      : "—"}
                  </div>
                </div>
                <div className="px-3 py-2">
                  <div className="text-[11px] text-ink-faint">IQR (Q3 − Q1)</div>
                  <div className="font-mono text-ink mt-0.5 tabular-nums">
                    {fmtDecimal(focusedOutliers?.iqr ?? focusedStats.iqr, 2)}
                  </div>
                </div>
                <div className="px-3 py-2">
                  <div className="text-[11px] text-ink-faint">Upper fence</div>
                  <div className="font-mono text-ink mt-0.5 tabular-nums">
                    {focusedOutliers?.upper_bound !== null && focusedOutliers?.upper_bound !== undefined
                      ? fmtDecimal(focusedOutliers.upper_bound, 2)
                      : "—"}
                  </div>
                </div>
              </div>
            </div>
          ) : (
            <p className="text-sm text-ink-muted">
              Quartile bounds unavailable to draw box plot for {focusedCol?.name ?? "this column"}.
            </p>
          )}
        </SectionShell>
      </div>

      {chartData.length > 0 && (
        <SectionShell
          title="Outlier ratio by column"
          subtitle="Percentage of values falling outside [Q1 − 1.5·IQR, Q3 + 1.5·IQR] with 5% severity threshold."
        >
          <div className="h-60">
            <ResponsiveContainer>
              <BarChart data={chartData} layout="vertical" margin={{ left: 16, right: 24, top: 4, bottom: 4 }}>
                <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="2 4" horizontal={false} />
                <XAxis
                  type="number"
                  unit="%"
                  tick={AXIS_TICK}
                  axisLine={{ stroke: CHART_COLORS.axis }}
                  tickLine={false}
                />
                <YAxis
                  type="category"
                  dataKey="column"
                  width={150}
                  tick={AXIS_TICK_TEXT}
                  axisLine={false}
                  tickLine={false}
                />
                <ReferenceLine x={5} stroke={CHART_COLORS.bad} strokeDasharray="3 3" />
                <Tooltip
                  {...CHART_TOOLTIP_STYLE}
                  formatter={(value: unknown, _k, payload: any) => [
                    typeof value === "number"
                      ? `${value}% (${fmtInt(payload?.payload?.count ?? 0)} rows)`
                      : "—",
                    "Outlier ratio",
                  ]}
                />
                <Bar dataKey="pct" radius={[0, 3, 3, 0]} maxBarSize={18} isAnimationActive={false}>
                  {chartData.map((d) => (
                    <Cell
                      key={d.column}
                      fill={
                        d.pct > 5
                          ? CHART_COLORS.bad
                          : d.pct > 0
                            ? CHART_COLORS.warn
                            : CHART_COLORS.good
                      }
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </SectionShell>
      )}

      <SectionShell
        title="Outlier counts, ratios & IQR bounds"
        subtitle="Lower and upper Tukey fences computed per column — click any row to inspect its box plot above."
        bodyClassName="p-0"
      >
        <div className="overflow-x-auto">
          <table className="w-full text-[13px]">
            <thead className="bg-bg-soft border-b border-line">
              <tr className="text-left text-[11px] font-medium text-ink-faint">
                <th className="px-4 py-2.5">Column</th>
                <th className="px-4 py-2.5 text-right">Flagged</th>
                <th className="px-4 py-2.5">Outlier ratio</th>
                <th className="px-4 py-2.5 text-right">Lower bound</th>
                <th className="px-4 py-2.5 text-right">Q1 – Q3</th>
                <th className="px-4 py-2.5 text-right">Upper bound</th>
                <th className="px-4 py-2.5 text-right">IQR</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {rows.map((col) => {
                const o = col.outliers!;
                const selected = focusedCol?.name === col.name;
                return (
                  <tr
                    key={col.name}
                    onClick={() => setFocusedColName(col.name)}
                    onKeyDown={onActivateKey(() => setFocusedColName(col.name))}
                    tabIndex={0}
                    aria-selected={selected}
                    aria-label={`Show outliers for ${col.name}`}
                    className={clsx(
                      "cursor-pointer transition-colors",
                      FOCUS_RING,
                      selected ? "bg-brand-soft/40" : "hover:bg-bg-soft/60",
                    )}
                  >
                    <td className="px-4 py-3">
                      <div className="text-ink font-medium">{col.name}</div>
                      {o.reason && (
                        <div className="text-[11px] text-ink-faint capitalize">
                          {o.reason.replace(/_/g, " ")}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3 num text-ink">{fmtInt(o.count)}</td>
                    <td className="px-4 py-3 min-w-[160px]">
                      <div className="font-mono text-xs text-ink-muted">{fmtPercent(o.ratio)}</div>
                      <div className="mt-1">
                        <RatioBar
                          ratio={Math.min(1, o.ratio * 4)}
                          tone={o.ratio > 0.05 ? "bad" : o.ratio > 0 ? "warn" : "good"}
                        />
                      </div>
                    </td>
                    <td className="px-4 py-3 num text-ink-muted">
                      {o.lower_bound === null || o.lower_bound === undefined
                        ? "—"
                        : fmtDecimal(o.lower_bound, 2)}
                    </td>
                    <td className="px-4 py-3 num text-xs text-ink-faint">
                      {o.q1 !== undefined && o.q3 !== undefined
                        ? `${fmtDecimal(o.q1, 2)} – ${fmtDecimal(o.q3, 2)}`
                        : "—"}
                    </td>
                    <td className="px-4 py-3 num text-ink-muted">
                      {o.upper_bound === null || o.upper_bound === undefined
                        ? "—"
                        : fmtDecimal(o.upper_bound, 2)}
                    </td>
                    <td className="px-4 py-3 num text-ink-muted">
                      {o.iqr === undefined ? "—" : fmtDecimal(o.iqr, 2)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </SectionShell>
    </div>
  );
}
