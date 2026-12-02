import { useMemo, useState } from "react";
import clsx from "clsx";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Line,
  Pie,
  PieChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { SectionProps, SectionShell, Kpi, CHART_TOOLTIP_STYLE } from "./_shared";
import { AXIS_TICK, AXIS_TICK_TEXT, CHART_COLORS } from "@/components/charts/chartTheme";
import { fmtBytes, fmtDecimal, fmtInt, fmtPercent } from "@/lib/format";

const TYPE_META = [
  { key: "numerical", label: "Numerical", color: CHART_COLORS.brand },
  { key: "categorical", label: "Categorical", color: CHART_COLORS.info },
  { key: "text", label: "Text", color: "#6b7280" },
  { key: "datetime", label: "Date / time", color: CHART_COLORS.warn },
  { key: "boolean", label: "Boolean", color: CHART_COLORS.accent },
  { key: "id", label: "Identifier", color: "#9ca3af" },
  { key: "unknown", label: "Unknown", color: CHART_COLORS.bad },
] as const;

type LandscapeOrder = "lowest_quality" | "highest_quality" | "most_missing";

export function OverviewSection({ profile }: SectionProps) {
  const o = profile.overview;
  const [typeUnit, setTypeUnit] = useState<"count" | "pct">("count");
  const [orderBy, setOrderBy] = useState<LandscapeOrder>("lowest_quality");
  const [visibleSeries, setVisibleSeries] = useState({
    quality: true,
    completeness: true,
    uniqueness: false,
  });

  const toggleSeries = (key: keyof typeof visibleSeries) => {
    setVisibleSeries((prev) => {
      const next = { ...prev, [key]: !prev[key] };
      if (!next.quality && !next.completeness && !next.uniqueness) return prev;
      return next;
    });
  };

  const totalCells =
    profile.missing.total_cells > 0
      ? profile.missing.total_cells
      : o.rows * o.columns;
  const completeCells =
    totalCells > 0 ? Math.max(0, totalCells - profile.missing.total_missing) : null;
  const completenessRatio =
    totalCells > 0 && completeCells !== null ? completeCells / totalCells : null;

  const avgColQuality = useMemo(() => {
    if (profile.column_profiles.length === 0) return null;
    const sum = profile.column_profiles.reduce((acc, c) => acc + c.quality_score, 0);
    return sum / profile.column_profiles.length;
  }, [profile.column_profiles]);

  const typeData = useMemo(() => {
    const counts: Record<string, number> = {
      numerical: o.numerical_columns,
      categorical: o.categorical_columns,
      text: o.text_columns,
      datetime: o.date_columns + o.datetime_columns,
      boolean: o.boolean_columns,
      id: o.id_columns,
      unknown: o.unknown_columns,
    };
    return TYPE_META.map((t) => {
      const value = counts[t.key] ?? 0;
      const pct = o.columns > 0 ? Number(((value / o.columns) * 100).toFixed(1)) : 0;
      return {
        name: t.label,
        value,
        displayMetric: typeUnit === "count" ? value : pct,
        color: t.color,
        pct,
      };
    }).filter((d) => d.value > 0);
  }, [o, typeUnit]);

  const columnHealthLandscape = useMemo(() => {
    const sorted = [...profile.column_profiles].sort((a, b) => {
      if (orderBy === "highest_quality") return b.quality_score - a.quality_score;
      if (orderBy === "most_missing") return b.missing_ratio - a.missing_ratio;
      return a.quality_score - b.quality_score;
    });
    return sorted.slice(0, 18).map((c) => ({
      column: c.name.length > 14 ? `${c.name.slice(0, 13)}…` : c.name,
      fullName: c.name,
      columnClass: c.column_class,
      quality: Number(c.quality_score.toFixed(1)),
      completeness: Number(((1 - c.missing_ratio) * 100).toFixed(1)),
      uniqueness: Number((c.unique_ratio * 100).toFixed(1)),
    }));
  }, [profile.column_profiles, orderBy]);

  const integrityData = useMemo(() => {
    const rows: Array<{
      dimension: string;
      healthyPct: number;
      defectPct: number;
      healthyLabel: string;
      defectLabel: string;
      healthyCount: number;
      defectCount: number;
    }> = [];

    if (totalCells > 0 && completeCells !== null) {
      const popPct = Number(((completeCells / totalCells) * 100).toFixed(1));
      rows.push({
        dimension: "Cell completeness",
        healthyPct: popPct,
        defectPct: Number((100 - popPct).toFixed(1)),
        healthyLabel: "Populated cells",
        defectLabel: "Missing cells",
        healthyCount: completeCells,
        defectCount: profile.missing.total_missing,
      });
    }
    if (o.rows > 0 && profile.duplicates.status === "ok") {
      const uniqPct = Number(((1 - profile.duplicates.duplicate_ratio) * 100).toFixed(1));
      rows.push({
        dimension: "Record uniqueness",
        healthyPct: uniqPct,
        defectPct: Number((100 - uniqPct).toFixed(1)),
        healthyLabel: "Unique records",
        defectLabel: "Duplicate records",
        healthyCount: profile.duplicates.unique_rows,
        defectCount: profile.duplicates.duplicate_rows,
      });
    }
    return rows;
  }, [totalCells, completeCells, profile.missing.total_missing, o.rows, profile.duplicates]);

  const outlierColCount = useMemo(
    () => profile.column_profiles.filter((c) => c.outliers && c.outliers.count > 0).length,
    [profile.column_profiles],
  );

  return (
    <div className="space-y-5">
      <div className="panel-strip grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 divide-y sm:divide-y-0 sm:divide-x divide-line">
        <Kpi
          label="Total rows"
          value={fmtInt(o.rows)}
          hint={profile.duplicates.status === "ok" ? `${fmtInt(profile.duplicates.unique_rows)} unique` : undefined}
        />
        <Kpi label="Columns" value={fmtInt(o.columns)} hint={`${typeData.length} inferred types`} />
        <Kpi
          label="Total cells"
          value={totalCells > 0 ? fmtInt(totalCells) : "—"}
          hint={completenessRatio !== null ? `${fmtPercent(completenessRatio)} populated` : "Unavailable"}
          tone="info"
        />
        <Kpi label="In-memory size" value={fmtBytes(o.size_bytes)} hint={`Engine v${profile.metadata.version}`} />
        <Kpi
          label="Mean col quality"
          value={avgColQuality !== null ? fmtDecimal(avgColQuality, 1) : "—"}
          hint={`Dataset ${fmtDecimal(profile.quality.overall_score, 1)} (${profile.quality.grade})`}
          tone={
            avgColQuality === null
              ? undefined
              : avgColQuality >= 85
                ? "good"
                : avgColQuality >= 70
                  ? "warn"
                  : "bad"
          }
        />
        <Kpi
          label="Outlier cols"
          value={fmtInt(outlierColCount)}
          hint={`${fmtInt(profile.metadata.profiling_time_ms)} ms profile`}
          tone={outlierColCount > 0 ? "warn" : "good"}
        />
      </div>

      <SectionShell
        eyebrow="Dataset composition & scale"
        title="Column quality, completeness & uniqueness"
        subtitle="Compare structural quality against cell completeness and value uniqueness across columns. Click legend pills to toggle series."
        action={
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={orderBy}
              onChange={(e) => setOrderBy(e.target.value as LandscapeOrder)}
              className="select-control"
              aria-label="Order columns in landscape chart"
            >
              <option value="lowest_quality">Lowest quality first</option>
              <option value="most_missing">Highest missingness first</option>
              <option value="highest_quality">Highest quality first</option>
            </select>
          </div>
        }
      >
        {columnHealthLandscape.length === 0 ? (
          <p className="text-sm text-ink-muted">Data unavailable — no column profiles generated.</p>
        ) : (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <SeriesToggle
                  active={visibleSeries.quality}
                  color={CHART_COLORS.brand}
                  label="Quality Score"
                  onClick={() => toggleSeries("quality")}
                />
                <SeriesToggle
                  active={visibleSeries.completeness}
                  color={CHART_COLORS.info}
                  label="Completeness %"
                  onClick={() => toggleSeries("completeness")}
                />
                <SeriesToggle
                  active={visibleSeries.uniqueness}
                  color={CHART_COLORS.warn}
                  label="Uniqueness %"
                  onClick={() => toggleSeries("uniqueness")}
                />
              </div>
              <span className="text-[11px] font-mono text-ink-faint">
                Showing {columnHealthLandscape.length} of {profile.column_profiles.length} columns · 80% target line
              </span>
            </div>

            <div className="h-72">
              <ResponsiveContainer>
                <ComposedChart data={columnHealthLandscape} margin={{ top: 10, right: 16, left: -4, bottom: 8 }}>
                  <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="2 4" vertical={false} />
                  <XAxis
                    dataKey="column"
                    tick={{ ...AXIS_TICK, fontSize: 10 }}
                    axisLine={{ stroke: CHART_COLORS.axis }}
                    tickLine={false}
                  />
                  <YAxis
                    domain={[0, 100]}
                    unit="%"
                    tick={AXIS_TICK}
                    axisLine={false}
                    tickLine={false}
                  />
                  <ReferenceLine
                    y={80}
                    stroke={CHART_COLORS.axis}
                    strokeDasharray="4 4"
                    label={{
                      value: "80% target",
                      position: "insideTopRight",
                      fill: CHART_COLORS.tickFaint,
                      fontSize: 10,
                      fontFamily: "'IBM Plex Mono', monospace",
                    }}
                  />
                  <Tooltip
                    {...CHART_TOOLTIP_STYLE}
                    labelFormatter={(_lbl, payload) => {
                      const p = (payload?.[0]?.payload ?? {}) as { fullName?: string; columnClass?: string };
                      return p.fullName ? `${p.fullName} (${p.columnClass ?? "column"})` : String(_lbl);
                    }}
                    formatter={(value: unknown, name: string) => [
                      typeof value === "number" ? `${value}%` : "—",
                      name,
                    ]}
                  />
                  {visibleSeries.quality && (
                    <Bar
                      dataKey="quality"
                      name="Quality Score"
                      fill={CHART_COLORS.brand}
                      radius={[3, 3, 0, 0]}
                      maxBarSize={28}
                      isAnimationActive={false}
                    />
                  )}
                  {visibleSeries.completeness && (
                    <Line
                      type="monotone"
                      dataKey="completeness"
                      name="Completeness %"
                      stroke={CHART_COLORS.info}
                      strokeWidth={2}
                      dot={{ r: 3, fill: CHART_COLORS.card, stroke: CHART_COLORS.info, strokeWidth: 1.5 }}
                      isAnimationActive={false}
                    />
                  )}
                  {visibleSeries.uniqueness && (
                    <Line
                      type="monotone"
                      dataKey="uniqueness"
                      name="Uniqueness %"
                      stroke={CHART_COLORS.warn}
                      strokeWidth={1.8}
                      strokeDasharray="4 3"
                      dot={{ r: 2.5, fill: CHART_COLORS.card, stroke: CHART_COLORS.warn, strokeWidth: 1.5 }}
                      isAnimationActive={false}
                    />
                  )}
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}
      </SectionShell>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <SectionShell
          title="Schema type distribution"
          subtitle="Breakdown of inferred column classes across the dataset schema."
          className="lg:col-span-6"
          action={
            <div className="inline-flex rounded-md border border-line bg-bg-soft divide-x divide-line text-xs">
              <button
                type="button"
                onClick={() => setTypeUnit("count")}
                className={clsx(
                  "px-2.5 py-1 transition-colors",
                  typeUnit === "count" ? "bg-bg-elev text-ink font-medium" : "text-ink-muted hover:text-ink",
                )}
              >
                Count
              </button>
              <button
                type="button"
                onClick={() => setTypeUnit("pct")}
                className={clsx(
                  "px-2.5 py-1 transition-colors",
                  typeUnit === "pct" ? "bg-bg-elev text-ink font-medium" : "text-ink-muted hover:text-ink",
                )}
              >
                Share %
              </button>
            </div>
          }
        >
          {typeData.length === 0 ? (
            <p className="text-sm text-ink-muted">Data unavailable — no columns profiled.</p>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 items-center">
              <div className="h-52 relative">
                <ResponsiveContainer>
                  <PieChart>
                    <Pie
                      data={typeData}
                      dataKey="displayMetric"
                      nameKey="name"
                      cx="50%"
                      cy="50%"
                      innerRadius={52}
                      outerRadius={78}
                      paddingAngle={2}
                      stroke="#17191d"
                      strokeWidth={2}
                      isAnimationActive={false}
                    >
                      {typeData.map((entry) => (
                        <Cell key={entry.name} fill={entry.color} />
                      ))}
                    </Pie>
                    <Tooltip
                      {...CHART_TOOLTIP_STYLE}
                      formatter={(_val: unknown, name: string, item: any) => [
                        `${fmtInt(item?.payload?.value)} cols (${item?.payload?.pct ?? 0}%)`,
                        name,
                      ]}
                    />
                  </PieChart>
                </ResponsiveContainer>
                <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
                  <div className="text-xl font-mono font-medium text-ink tabular-nums">
                    {fmtInt(o.columns)}
                  </div>
                  <div className="text-[11px] text-ink-faint">Columns</div>
                </div>
              </div>

              <div className="divide-y divide-line border-t border-b border-line">
                {typeData.map((t) => (
                  <div key={t.name} className="flex items-center justify-between gap-2 py-2 text-xs">
                    <div className="flex items-center gap-2 min-w-0">
                      <span
                        className="h-2.5 w-2.5 rounded-sm shrink-0"
                        style={{ backgroundColor: t.color }}
                      />
                      <span className="text-ink truncate">{t.name}</span>
                    </div>
                    <div className="flex items-center gap-3 font-mono tabular-nums shrink-0">
                      <span className="text-ink font-medium">{t.value}</span>
                      <span className="text-ink-faint w-11 text-right">{t.pct.toFixed(0)}%</span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </SectionShell>

        <SectionShell
          title="Cell & record integrity"
          subtitle="Proportional 100% stacked breakdown of populated vs missing cells and unique vs duplicate rows."
          className="lg:col-span-6"
        >
          {integrityData.length === 0 ? (
            <p className="text-sm text-ink-muted">Data unavailable — integrity counters missing.</p>
          ) : (
            <div className="space-y-4">
              <div className="h-40">
                <ResponsiveContainer>
                  <BarChart
                    data={integrityData}
                    layout="vertical"
                    margin={{ top: 6, right: 16, left: 6, bottom: 6 }}
                  >
                    <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="2 4" horizontal={false} />
                    <XAxis
                      type="number"
                      domain={[0, 100]}
                      unit="%"
                      tick={AXIS_TICK}
                      axisLine={{ stroke: CHART_COLORS.axis }}
                      tickLine={false}
                    />
                    <YAxis
                      type="category"
                      dataKey="dimension"
                      width={132}
                      tick={AXIS_TICK_TEXT}
                      axisLine={false}
                      tickLine={false}
                    />
                    <Tooltip
                      {...CHART_TOOLTIP_STYLE}
                      formatter={(val: unknown, _name: string, payload: any) => {
                        if (typeof val !== "number") return ["—", ""];
                        const row = payload?.payload;
                        const isHealthy = payload?.dataKey === "healthyPct";
                        const label = isHealthy ? row?.healthyLabel : row?.defectLabel;
                        const raw = isHealthy ? row?.healthyCount : row?.defectCount;
                        return [`${val.toFixed(1)}% (${fmtInt(raw)})`, label ?? ""];
                      }}
                    />
                    <Bar
                      dataKey="healthyPct"
                      stackId="integrity"
                      fill={CHART_COLORS.brand}
                      radius={[3, 0, 0, 3]}
                      barSize={24}
                      isAnimationActive={false}
                    />
                    <Bar
                      dataKey="defectPct"
                      stackId="integrity"
                      fill={CHART_COLORS.warn}
                      radius={[0, 3, 3, 0]}
                      barSize={24}
                      isAnimationActive={false}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>

              <div className="panel-strip grid grid-cols-1 sm:grid-cols-2 divide-y sm:divide-y-0 sm:divide-x divide-line text-xs">
                {integrityData.map((item) => (
                  <div key={item.dimension} className="px-3.5 py-2.5 flex items-center justify-between gap-2">
                    <span className="text-ink-muted">{item.dimension}</span>
                    <span className="font-mono text-ink tabular-nums">
                      <span className="text-brand font-medium">{fmtInt(item.healthyCount)}</span>
                      <span className="text-ink-faint"> / {fmtInt(item.healthyCount + item.defectCount)}</span>
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </SectionShell>
      </div>
    </div>
  );
}

function SeriesToggle({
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
        "inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 transition-colors",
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
