import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { SectionProps, SectionShell, Kpi, CHART_TOOLTIP_STYLE } from "./_shared";
import { AXIS_TICK, AXIS_TICK_TEXT, CHART_COLORS } from "@/components/charts/chartTheme";
import { fmtInt, fmtPercent } from "@/lib/format";

export function DuplicatesSection({ profile }: SectionProps) {
  const { duplicates } = profile;
  const totalRows = duplicates.unique_rows + duplicates.duplicate_rows;

  const pieData = [
    { name: "Unique rows", value: duplicates.unique_rows, color: CHART_COLORS.brand },
    { name: "Duplicate rows", value: duplicates.duplicate_rows, color: CHART_COLORS.bad },
  ].filter((d) => d.value > 0);

  const idImpactData = duplicates.duplicate_ids.slice(0, 8).map((d) => ({
    column: d.column,
    duplicateValues: d.duplicate_value_count,
    extraRows: d.duplicate_row_count,
  }));

  return (
    <SectionShell
      title="Duplicate statistics"
      subtitle="Full-row duplicates and repeated identifier impact across key columns."
      status={duplicates.status}
      reason={duplicates.reason}
      bodyClassName="p-0"
    >
      <div className="grid grid-cols-3 divide-x divide-line border-b border-line">
        <Kpi
          label="Duplicate rows"
          value={fmtInt(duplicates.duplicate_rows)}
          tone={duplicates.duplicate_rows > 0 ? "bad" : "good"}
        />
        <Kpi
          label="Duplicate ratio"
          value={fmtPercent(duplicates.duplicate_ratio)}
          tone={duplicates.duplicate_ratio > 0.05 ? "bad" : duplicates.duplicate_ratio > 0 ? "warn" : "good"}
        />
        <Kpi label="Unique rows" value={fmtInt(duplicates.unique_rows)} tone="info" />
      </div>

      <div className="p-5 space-y-5">
        {totalRows > 0 && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 items-center">
            <div className="h-44 relative">
              <ResponsiveContainer>
                <PieChart>
                  <Pie
                    data={pieData}
                    dataKey="value"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    innerRadius={44}
                    outerRadius={66}
                    paddingAngle={pieData.length > 1 ? 2 : 0}
                    stroke="#17191d"
                    strokeWidth={2}
                    isAnimationActive={false}
                  >
                    {pieData.map((entry) => (
                      <Cell key={entry.name} fill={entry.color} />
                    ))}
                  </Pie>
                  <Tooltip
                    {...CHART_TOOLTIP_STYLE}
                    formatter={(v: unknown, name: string) => [
                      typeof v === "number" ? `${fmtInt(v)} (${((v / totalRows) * 100).toFixed(1)}%)` : "—",
                      name,
                    ]}
                  />
                </PieChart>
              </ResponsiveContainer>
              <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
                <div className="font-mono text-base font-medium text-ink tabular-nums">
                  {fmtPercent(1 - duplicates.duplicate_ratio)}
                </div>
                <div className="text-[11px] text-ink-faint">Unique</div>
              </div>
            </div>

            <div className="divide-y divide-line border-t border-b border-line text-xs">
              <div className="flex items-center justify-between py-2.5">
                <span className="flex items-center gap-2 text-ink">
                  <span className="h-2.5 w-2.5 rounded-sm bg-brand" />
                  Unique rows
                </span>
                <span className="font-mono text-ink font-medium">{fmtInt(duplicates.unique_rows)}</span>
              </div>
              <div className="flex items-center justify-between py-2.5">
                <span className="flex items-center gap-2 text-ink">
                  <span className="h-2.5 w-2.5 rounded-sm bg-bad" />
                  Duplicate rows
                </span>
                <span className="font-mono text-ink font-medium">{fmtInt(duplicates.duplicate_rows)}</span>
              </div>
            </div>
          </div>
        )}

        {idImpactData.length > 0 && (
          <div className="border-t border-line pt-4 space-y-4">
            <div>
              <div className="text-xs font-medium text-ink-muted mb-2">
                Repeated identifier impact (duplicated IDs vs extra rows)
              </div>
              <div className="h-44">
                <ResponsiveContainer>
                  <BarChart data={idImpactData} margin={{ top: 6, right: 12, left: -8, bottom: 4 }}>
                    <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="2 4" vertical={false} />
                    <XAxis dataKey="column" tick={AXIS_TICK_TEXT} axisLine={{ stroke: CHART_COLORS.axis }} tickLine={false} />
                    <YAxis allowDecimals={false} tick={AXIS_TICK} axisLine={false} tickLine={false} />
                    <Tooltip
                      {...CHART_TOOLTIP_STYLE}
                      formatter={(val: unknown, name: string) => [
                        typeof val === "number" ? fmtInt(val) : "—",
                        name,
                      ]}
                    />
                    <Legend wrapperStyle={{ fontSize: 11, color: CHART_COLORS.tick }} />
                    <Bar
                      dataKey="duplicateValues"
                      name="Duplicated values"
                      fill={CHART_COLORS.warn}
                      radius={[3, 3, 0, 0]}
                      maxBarSize={28}
                      isAnimationActive={false}
                    />
                    <Bar
                      dataKey="extraRows"
                      name="Extra rows"
                      fill={CHART_COLORS.bad}
                      radius={[3, 3, 0, 0]}
                      maxBarSize={28}
                      isAnimationActive={false}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="space-y-2">
              {duplicates.duplicate_ids.map((rep) => (
                <div key={rep.column} className="rounded-lg border border-line bg-bg-soft px-3.5 py-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5">
                    <span className="text-xs font-medium text-ink font-mono">{rep.column}</span>
                    <span className="text-xs text-ink-muted font-mono tabular-nums">
                      {fmtInt(rep.duplicate_value_count)} duplicated · {fmtInt(rep.duplicate_row_count)} extra rows
                    </span>
                  </div>
                  {rep.examples.length > 0 && (
                    <div className="flex flex-wrap gap-1.5">
                      {rep.examples.map((ex, i) => (
                        <span
                          key={`${rep.column}-${i}`}
                          className="inline-flex items-center gap-1 rounded border border-line bg-bg-card px-2 py-0.5 text-[11px] font-mono text-ink-muted"
                        >
                          <span className="text-ink">{String(ex.value)}</span>
                          <span className="text-warn">×{ex.count}</span>
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </SectionShell>
  );
}
