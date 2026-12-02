import { useMemo } from "react";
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
import { SectionProps, SectionShell, CHART_TOOLTIP_STYLE } from "./_shared";
import { AXIS_TICK, AXIS_TICK_TEXT, CHART_COLORS } from "@/components/charts/chartTheme";
import { fmtDecimal, fmtInt, fmtPercent } from "@/lib/format";

const CLASS_COLORS: Record<string, string> = {
  numerical: CHART_COLORS.brand,
  categorical: CHART_COLORS.info,
  id: CHART_COLORS.warn,
  boolean: CHART_COLORS.accent,
  date: "#a78bfa",
  datetime: "#a78bfa",
  text: "#9ca3af",
  unknown: CHART_COLORS.bad,
};

export function CardinalitySection({ profile }: SectionProps) {
  const c = profile.cardinality;

  const buckets: Array<{
    label: string;
    cols: string[];
    tone: string;
    color: string;
  }> = [
    {
      label: "Unique",
      cols: c.unique,
      tone: "text-brand border-brand-muted/50 bg-brand-soft",
      color: CHART_COLORS.brand,
    },
    {
      label: "High",
      cols: c.high,
      tone: "text-warn border-warn/40 bg-warn-soft",
      color: CHART_COLORS.warn,
    },
    {
      label: "Medium",
      cols: c.medium,
      tone: "text-info border-info/40 bg-info-soft",
      color: CHART_COLORS.info,
    },
    {
      label: "Low",
      cols: c.low,
      tone: "text-good border-good/40 bg-good-soft",
      color: CHART_COLORS.good,
    },
  ];

  const total = c.unique.length + c.high.length + c.medium.length + c.low.length;

  const bucketChartData = buckets.map((b) => ({
    bucket: b.label,
    columns: b.cols.length,
    color: b.color,
  }));

  const scatterCols = useMemo(
    () =>
      profile.column_profiles.map((col) => ({
        name: col.name,
        columnClass: col.column_class,
        cardinalityClass: col.cardinality_class,
        uniquenessPct: Number((col.unique_ratio * 100).toFixed(1)),
        completenessPct: Number(((1 - col.missing_ratio) * 100).toFixed(1)),
        uniqueCount: col.unique_count,
        qualityScore: Number(col.quality_score.toFixed(1)),
      })),
    [profile.column_profiles],
  );

  return (
    <SectionShell
      title="Cardinality & uniqueness distribution"
      subtitle="Distinct-value class breakdown alongside column-level uniqueness vs completeness scatter."
      status={c.status}
      reason={c.reason}
    >
      {total === 0 ? (
        <p className="text-sm text-ink-muted">Data unavailable — no columns to bucket.</p>
      ) : (
        <div className="space-y-6">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            <div className="lg:col-span-5">
              <div className="text-xs font-medium text-ink-muted mb-2">Columns by cardinality class</div>
              <div className="h-56">
                <ResponsiveContainer>
                  <BarChart data={bucketChartData} margin={{ top: 8, right: 12, left: -12, bottom: 4 }}>
                    <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="2 4" vertical={false} />
                    <XAxis
                      dataKey="bucket"
                      tick={AXIS_TICK_TEXT}
                      axisLine={{ stroke: CHART_COLORS.axis }}
                      tickLine={false}
                    />
                    <YAxis
                      allowDecimals={false}
                      tick={AXIS_TICK}
                      axisLine={false}
                      tickLine={false}
                    />
                    <Tooltip
                      {...CHART_TOOLTIP_STYLE}
                      formatter={(val: unknown) => [
                        typeof val === "number" ? `${fmtInt(val)} columns` : "—",
                        "Count",
                      ]}
                    />
                    <Bar dataKey="columns" radius={[3, 3, 0, 0]} maxBarSize={44} isAnimationActive={false}>
                      {bucketChartData.map((b) => (
                        <Cell key={b.bucket} fill={b.color} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="lg:col-span-7 lg:border-l lg:border-line lg:pl-6">
              <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                <span className="text-xs font-medium text-ink-muted">
                  Uniqueness % vs Completeness % by column
                </span>
                <span className="text-[11px] font-mono text-ink-faint">
                  Top-right = unique IDs · Left = low diversity
                </span>
              </div>
              <div className="h-56">
                <ResponsiveContainer>
                  <ScatterChart margin={{ top: 8, right: 18, left: -4, bottom: 6 }}>
                    <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="2 4" />
                    <XAxis
                      type="number"
                      dataKey="uniquenessPct"
                      name="Uniqueness"
                      domain={[0, 100]}
                      unit="%"
                      tick={AXIS_TICK}
                      stroke={CHART_COLORS.axis}
                    />
                    <YAxis
                      type="number"
                      dataKey="completenessPct"
                      name="Completeness"
                      domain={[0, 100]}
                      unit="%"
                      tick={AXIS_TICK}
                      stroke={CHART_COLORS.axis}
                    />
                    <ZAxis range={[55, 110]} />
                    <ReferenceLine x={50} stroke={CHART_COLORS.axis} strokeDasharray="3 3" />
                    <ReferenceLine y={80} stroke={CHART_COLORS.axis} strokeDasharray="3 3" />
                    <Tooltip
                      {...CHART_TOOLTIP_STYLE}
                      cursor={{ strokeDasharray: "3 3", stroke: CHART_COLORS.brand }}
                      formatter={(_val: unknown, _name: string, item: any) => {
                        const p = item?.payload;
                        if (!p) return ["—", ""];
                        return [
                          `Unique ${fmtPercent(p.uniquenessPct / 100)} (${fmtInt(p.uniqueCount)}) · Complete ${p.completenessPct}% · Quality ${fmtDecimal(p.qualityScore, 1)}`,
                          `${p.name} (${p.columnClass})`,
                        ];
                      }}
                    />
                    <Scatter name="Columns" data={scatterCols} isAnimationActive={false}>
                      {scatterCols.map((col) => (
                        <Cell
                          key={col.name}
                          fill={CLASS_COLORS[col.columnClass] ?? CHART_COLORS.slateLight}
                        />
                      ))}
                    </Scatter>
                  </ScatterChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 divide-y sm:divide-y-0 sm:divide-x divide-line border border-line rounded-lg bg-bg-soft overflow-hidden">
            {buckets.map((b) => (
              <div key={b.label} className="p-3.5">
                <div className="flex items-center justify-between mb-2.5">
                  <span className="text-xs font-medium text-ink">{b.label}</span>
                  <span
                    className={clsx(
                      "text-[11px] font-mono font-medium px-1.5 py-0.5 rounded border",
                      b.tone,
                    )}
                  >
                    {b.cols.length}
                  </span>
                </div>
                <div className="flex flex-wrap gap-1.5 max-h-32 overflow-y-auto">
                  {b.cols.length === 0 ? (
                    <span className="text-xs text-ink-faint">—</span>
                  ) : (
                    b.cols.map((name) => (
                      <span
                        key={name}
                        className="inline-flex text-[11px] font-mono text-ink-muted border border-line rounded px-1.5 py-0.5 bg-bg-card"
                        title={name}
                      >
                        {name}
                      </span>
                    ))
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </SectionShell>
  );
}
