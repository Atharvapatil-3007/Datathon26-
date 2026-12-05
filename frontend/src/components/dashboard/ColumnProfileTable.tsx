import { useMemo, useState } from "react";
import clsx from "clsx";
import {
  Bar,
  BarChart,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { SectionProps, SectionShell, Kpi, Bar as RatioBar, CHART_TOOLTIP_STYLE } from "./_shared";
import { CHART_COLORS, SERIES_PALETTE } from "@/components/charts/chartTheme";
import { CardinalityBadge, ColumnClassBadge } from "@/components/ui/Badges";
import { FOCUS_RING, onActivateKey } from "@/lib/a11y";
import { fmtDecimal, fmtInt, fmtPercent } from "@/lib/format";
import type {
  ColumnClass,
  ColumnProfile,
  HistogramDistribution,
  NumericalStatistics,
} from "@/lib/types";

type SortKey = "name" | "class" | "missing" | "unique" | "outliers" | "quality";
type SortDir = "asc" | "desc";

const CLASS_FILTERS: ColumnClass[] = [
  "numerical",
  "categorical",
  "text",
  "date",
  "datetime",
  "id",
  "boolean",
  "unknown",
];

export function ColumnProfileTable({ profile }: SectionProps) {
  const [query, setQuery] = useState("");
  const [activeClasses, setActiveClasses] = useState<Set<ColumnClass>>(new Set());
  const [sortKey, setSortKey] = useState<SortKey>("quality");
  const [sortDir, setSortDir] = useState<SortDir>("asc");
  const [selectedName, setSelectedName] = useState<string | null>(
    profile.column_profiles[0]?.name ?? null,
  );

  const classCounts = useMemo(() => {
    const map = new Map<ColumnClass, number>();
    for (const c of profile.column_profiles) {
      map.set(c.column_class, (map.get(c.column_class) ?? 0) + 1);
    }
    return map;
  }, [profile.column_profiles]);

  const summary = useMemo(() => {
    const cols = profile.column_profiles;
    const total = cols.length;
    const clean = cols.filter((c) => c.missing_ratio < 0.01).length;
    const withOutliers = cols.filter((c) => c.outliers && c.outliers.count > 0).length;
    const avgQuality =
      total > 0 ? cols.reduce((acc, c) => acc + c.quality_score, 0) / total : null;
    return { total, clean, withOutliers, avgQuality };
  }, [profile.column_profiles]);

  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    let list = profile.column_profiles.filter((c) => {
      if (activeClasses.size > 0 && !activeClasses.has(c.column_class)) return false;
      if (
        q &&
        !c.name.toLowerCase().includes(q) &&
        !c.dtype.toLowerCase().includes(q) &&
        !c.inferred_type.toLowerCase().includes(q)
      ) {
        return false;
      }
      return true;
    });
    list = [...list].sort((a, b) => {
      const dir = sortDir === "asc" ? 1 : -1;
      switch (sortKey) {
        case "name":
          return dir * a.name.localeCompare(b.name);
        case "class":
          return dir * a.column_class.localeCompare(b.column_class);
        case "missing":
          return dir * (a.missing_ratio - b.missing_ratio);
        case "unique":
          return dir * (a.unique_ratio - b.unique_ratio);
        case "outliers":
          return dir * ((a.outliers?.count ?? -1) - (b.outliers?.count ?? -1));
        case "quality":
          return dir * (a.quality_score - b.quality_score);
      }
    });
    return list;
  }, [profile.column_profiles, query, activeClasses, sortKey, sortDir]);

  const selectedCol = useMemo(
    () => rows.find((r) => r.name === selectedName) ?? rows[0] ?? null,
    [rows, selectedName],
  );

  const toggleClass = (cls: ColumnClass) => {
    setActiveClasses((prev) => {
      const next = new Set(prev);
      if (next.has(cls)) next.delete(cls);
      else next.add(cls);
      return next;
    });
  };

  const setSort = (key: SortKey) => {
    if (sortKey === key) setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    else {
      setSortKey(key);
      setSortDir(key === "name" ? "asc" : "desc");
    }
  };

  return (
    <div className="space-y-5">
      <div className="panel-strip grid grid-cols-2 sm:grid-cols-4 divide-y sm:divide-y-0 sm:divide-x divide-line">
        <Kpi label="Profiled columns" value={fmtInt(summary.total)} />
        <Kpi
          label="Clean (<1% missing)"
          value={fmtInt(summary.clean)}
          hint={`${summary.total > 0 ? Math.round((summary.clean / summary.total) * 100) : 0}% of schema`}
          tone="good"
        />
        <Kpi
          label="Outlier-flagged cols"
          value={fmtInt(summary.withOutliers)}
          tone={summary.withOutliers > 0 ? "warn" : "good"}
        />
        <Kpi
          label="Mean col quality"
          value={summary.avgQuality !== null ? fmtDecimal(summary.avgQuality, 1) : "—"}
          tone={
            summary.avgQuality === null
              ? undefined
              : summary.avgQuality >= 85
                ? "good"
                : summary.avgQuality >= 70
                  ? "warn"
                  : "bad"
          }
        />
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-[1fr_360px] gap-5 items-start">
        <SectionShell
          eyebrow="Schema profiler"
          title="Column profiling matrix"
          subtitle={`${rows.length} of ${profile.column_profiles.length} columns — click any row to inspect values, mini distribution & telemetry.`}
          action={
            (query || activeClasses.size > 0) && (
              <button
                type="button"
                onClick={() => {
                  setQuery("");
                  setActiveClasses(new Set());
                }}
                className="btn-ghost btn-xs"
              >
                Reset filters
              </button>
            )
          }
          bodyClassName="p-0"
        >
          <div className="px-5 py-3 flex flex-wrap items-center gap-3 justify-between border-b border-line bg-bg-soft/40">
            <input
              type="search"
              aria-label="Search columns"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search column name or dtype…"
              className="input w-full sm:w-64 py-1.5"
            />
            <div className="flex flex-wrap gap-1.5">
              {CLASS_FILTERS.filter((cls) => (classCounts.get(cls) ?? 0) > 0).map((cls) => {
                const count = classCounts.get(cls) ?? 0;
                const active = activeClasses.has(cls);
                return (
                  <button
                    key={cls}
                    type="button"
                    onClick={() => toggleClass(cls)}
                    className={clsx(
                      "inline-flex items-center gap-1.5 px-2.5 py-1 text-xs rounded-md border capitalize transition-colors",
                      active
                        ? "border-brand-muted text-brand bg-brand-soft font-medium"
                        : "border-line text-ink-muted hover:text-ink hover:bg-bg-hover",
                    )}
                  >
                    <span>{cls}</span>
                    <span className="font-mono text-[11px] opacity-75">{count}</span>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-bg-soft/70 border-b border-line">
                <tr className="text-left text-[11px] font-medium text-ink-faint">
                  <Th label="Column" sortKey="name" current={sortKey} dir={sortDir} onSort={setSort} />
                  <Th label="Type" sortKey="class" current={sortKey} dir={sortDir} onSort={setSort} />
                  <Th label="Missing" sortKey="missing" current={sortKey} dir={sortDir} onSort={setSort} />
                  <Th label="Unique" sortKey="unique" current={sortKey} dir={sortDir} onSort={setSort} />
                  <th className="px-4 py-2.5 font-medium">Cardinality</th>
                  <Th label="Outliers" sortKey="outliers" current={sortKey} dir={sortDir} onSort={setSort} />
                  <Th label="Quality" sortKey="quality" current={sortKey} dir={sortDir} onSort={setSort} />
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {rows.map((c) => (
                  <Row
                    key={c.name}
                    c={c}
                    selected={selectedCol?.name === c.name}
                    onSelect={() => setSelectedName(c.name)}
                  />
                ))}
              </tbody>
            </table>
            {rows.length === 0 && (
              <div className="p-8 text-center text-sm text-ink-muted">
                No columns match the current filter.
              </div>
            )}
          </div>
        </SectionShell>

        <aside className="card overflow-hidden xl:sticky xl:top-16">
          <header className="border-b border-line bg-bg-soft/60 px-4 py-3">
            <div className="eyebrow">Column inspector</div>
            <div className="mt-0.5 text-sm font-display font-semibold text-ink truncate">
              {selectedCol ? selectedCol.name : "No column selected"}
            </div>
          </header>
          {selectedCol ? (
            <ColumnInspectorBody c={selectedCol} />
          ) : (
            <div className="p-5 text-xs text-ink-muted">
              Select a column from the table to view distribution and telemetry.
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}

function Th({
  label,
  sortKey,
  current,
  dir,
  onSort,
}: {
  label: string;
  sortKey: SortKey;
  current: SortKey;
  dir: SortDir;
  onSort: (k: SortKey) => void;
}) {
  const active = sortKey === current;
  return (
    <th
      className="px-4 py-2.5 font-medium cursor-pointer select-none whitespace-nowrap"
      onClick={() => onSort(sortKey)}
    >
      <span
        className={clsx(
          "inline-flex items-center gap-1",
          active ? "text-ink" : "hover:text-ink",
        )}
      >
        {label}
        <span className="text-[10px] opacity-80">
          {active ? (dir === "asc" ? "▲" : "▼") : "⇅"}
        </span>
      </span>
    </th>
  );
}

function Row({
  c,
  selected,
  onSelect,
}: {
  c: ColumnProfile;
  selected: boolean;
  onSelect: () => void;
}) {
  return (
    <tr
      onClick={onSelect}
      onKeyDown={onActivateKey(onSelect)}
      tabIndex={0}
      aria-selected={selected}
      aria-label={`Show details for column ${c.name}`}
      className={clsx(
        "cursor-pointer text-ink-muted transition-colors",
        FOCUS_RING,
        selected ? "bg-brand-soft/45" : "hover:bg-bg-soft/60",
      )}
    >
      <td className="px-4 py-2.5">
        <div className="flex items-center gap-2">
          <span
            className={clsx(
              "h-2 w-2 rounded-full shrink-0",
              selected ? "bg-brand" : "bg-line-strong",
            )}
            aria-hidden
          />
          <div className="min-w-0">
            <div className="font-medium text-ink truncate max-w-[220px]" title={c.name}>
              {c.name}
            </div>
            <div className="text-[11px] text-ink-faint font-mono">
              {c.dtype} · {c.inferred_type}
            </div>
          </div>
        </div>
      </td>
      <td className="px-4 py-2.5">
        <ColumnClassBadge value={c.column_class} />
      </td>
      <td className="px-4 py-2.5 min-w-[125px]">
        <div className="flex items-center gap-2 font-mono text-xs tabular-nums">
          <span className="text-ink">{fmtPercent(c.missing_ratio)}</span>
          <span className="text-[11px] text-ink-faint">({fmtInt(c.missing_count)})</span>
        </div>
        <div className="mt-1">
          <RatioBar
            ratio={c.missing_ratio}
            tone={c.missing_ratio > 0.2 ? "bad" : c.missing_ratio > 0 ? "warn" : "good"}
          />
        </div>
      </td>
      <td className="px-4 py-2.5 min-w-[115px] font-mono text-xs tabular-nums">
        <div className="flex items-center gap-2">
          <span className="text-ink">{fmtPercent(c.unique_ratio)}</span>
          <span className="text-[11px] text-ink-faint">({fmtInt(c.unique_count)})</span>
        </div>
      </td>
      <td className="px-4 py-2.5">
        <CardinalityBadge value={c.cardinality_class} />
      </td>
      <td className="px-4 py-2.5 font-mono text-xs tabular-nums">
        {c.outliers ? (
          <span className={c.outliers.count > 0 ? "text-warn font-medium" : "text-ink-faint"}>
            {fmtInt(c.outliers.count)}
          </span>
        ) : (
          <span className="text-ink-faint">—</span>
        )}
      </td>
      <td className="px-4 py-2.5 min-w-[130px]">
        <div className="flex items-center gap-1.5 font-mono text-xs tabular-nums">
          <span
            className={clsx(
              "font-semibold",
              c.quality_score >= 90
                ? "text-good"
                : c.quality_score >= 70
                  ? "text-info"
                  : c.quality_score >= 60
                    ? "text-warn"
                    : "text-bad",
            )}
          >
            {fmtDecimal(c.quality_score, 1)}
          </span>
          <span className="text-[11px] text-ink-faint">/ 100</span>
        </div>
        <div className="mt-1">
          <RatioBar
            ratio={c.quality_score / 100}
            tone={
              c.quality_score >= 90
                ? "good"
                : c.quality_score >= 70
                  ? "info"
                  : c.quality_score >= 60
                    ? "warn"
                    : "bad"
            }
          />
        </div>
      </td>
    </tr>
  );
}

function ColumnInspectorBody({ c }: { c: ColumnProfile }) {
  const numStats = c.column_class === "numerical" ? (c.statistics as NumericalStatistics) : null;
  const histData = useMemo(() => {
    if (c.column_class !== "numerical" || !("counts" in c.distribution)) return [];
    const dist = c.distribution as HistogramDistribution;
    return (dist.counts ?? []).map((cnt, idx) => {
      const lo = dist.bins?.[idx];
      const hi = dist.bins?.[idx + 1] ?? lo;
      return {
        label: lo !== undefined ? fmtDecimal(lo, 1) : `B${idx + 1}`,
        range: lo !== undefined && hi !== undefined ? `${fmtDecimal(lo, 2)} – ${fmtDecimal(hi, 2)}` : `Bin ${idx + 1}`,
        count: cnt,
      };
    });
  }, [c]);

  const catChartData = useMemo(() => {
    if (c.column_class === "numerical" || c.top_values.length === 0) return [];
    return c.top_values.slice(0, 6).map((tv) => ({
      label: tv.value === null ? "null" : String(tv.value),
      count: tv.count,
      pct: Number((tv.ratio * 100).toFixed(1)),
    }));
  }, [c]);

  return (
    <div className="divide-y divide-line text-xs">
      <div className="px-4 py-3 flex items-center justify-between gap-2 bg-bg-soft/30">
        <ColumnClassBadge value={c.column_class} />
        <span className="font-mono text-ink-faint">
          {c.dtype} · {c.inferred_type}
        </span>
      </div>

      {histData.length > 0 && (
        <div className="px-4 py-3 space-y-1.5">
          <div className="flex items-center justify-between text-[11px] font-medium text-ink-faint">
            <span>Distribution histogram</span>
            <span className="font-mono">{histData.length} bins</span>
          </div>
          <div className="h-24">
            <ResponsiveContainer>
              <BarChart data={histData} margin={{ top: 4, right: 2, left: 2, bottom: 0 }}>
                <XAxis dataKey="label" hide />
                <YAxis hide />
                <Tooltip
                  {...CHART_TOOLTIP_STYLE}
                  labelFormatter={(_l, p) => (p?.[0]?.payload as any)?.range ?? ""}
                  formatter={(v: unknown) => [typeof v === "number" ? `${fmtInt(v)} rows` : "—", "Count"]}
                />
                <Bar dataKey="count" fill={CHART_COLORS.brand} radius={[2, 2, 0, 0]} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      {catChartData.length > 0 && (
        <div className="px-4 py-3 space-y-1.5">
          <div className="flex items-center justify-between text-[11px] font-medium text-ink-faint">
            <span>Category frequency profile</span>
            <span className="font-mono">Top {catChartData.length}</span>
          </div>
          <div className="h-32">
            <ResponsiveContainer>
              <BarChart data={catChartData} layout="vertical" margin={{ top: 2, right: 12, left: 2, bottom: 2 }}>
                <XAxis type="number" hide />
                <YAxis
                  type="category"
                  dataKey="label"
                  width={84}
                  tick={{ fill: "#d1d5db", fontSize: 10, fontFamily: "Inter, sans-serif" }}
                  axisLine={false}
                  tickLine={false}
                />
                <Tooltip
                  {...CHART_TOOLTIP_STYLE}
                  formatter={(v: unknown, _k, p: any) => [
                    typeof v === "number" ? `${fmtInt(v)} (${p?.payload?.pct ?? 0}%)` : "—",
                    "Rows",
                  ]}
                />
                <Bar dataKey="count" radius={[0, 2, 2, 0]} maxBarSize={14} isAnimationActive={false}>
                  {catChartData.map((_, i) => (
                    <Cell key={i} fill={SERIES_PALETTE[i % SERIES_PALETTE.length]} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      <div className="px-4 py-3 space-y-1.5 font-mono tabular-nums">
        <div className="text-[11px] font-sans font-medium text-ink-faint mb-1.5">Telemetry</div>
        <div className="flex justify-between">
          <span className="text-ink-faint">Non-null</span>
          <span className="text-ink">
            {fmtInt(c.non_null)} / {fmtInt(c.total)}
          </span>
        </div>
        <div className="flex justify-between">
          <span className="text-ink-faint">Distinct</span>
          <span className="text-ink">
            {fmtInt(c.unique_count)} ({fmtPercent(c.unique_ratio)})
          </span>
        </div>
        <div className="flex justify-between">
          <span className="text-ink-faint">Mode</span>
          <span className="text-ink truncate max-w-[170px]" title={String(c.most_frequent_value ?? "—")}>
            {c.most_frequent_value !== null && c.most_frequent_value !== undefined
              ? `${String(c.most_frequent_value)} (×${fmtInt(c.most_frequent_count)})`
              : "—"}
          </span>
        </div>
        {numStats && (
          <>
            <div className="flex justify-between">
              <span className="text-ink-faint">Mean / Median</span>
              <span className="text-ink">
                {fmtDecimal(numStats.mean, 2)} / {fmtDecimal(numStats.median, 2)}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-ink-faint">Min → Max</span>
              <span className="text-ink">
                {fmtDecimal(numStats.min, 2)} → {fmtDecimal(numStats.max, 2)}
              </span>
            </div>
          </>
        )}
        {c.outliers && (
          <div className="flex justify-between">
            <span className="text-ink-faint">Outliers ({c.outliers.method})</span>
            <span className={c.outliers.count > 0 ? "text-warn" : "text-good"}>
              {fmtInt(c.outliers.count)} ({fmtPercent(c.outliers.ratio)})
            </span>
          </div>
        )}
      </div>

      <div className="px-4 py-3">
        <div className="text-[11px] font-medium text-ink-faint mb-2">Sample values</div>
        {c.sample_values.length === 0 ? (
          <span className="text-ink-faint">Data unavailable</span>
        ) : (
          <div className="flex flex-wrap gap-1.5">
            {c.sample_values.slice(0, 8).map((v, idx) => (
              <span
                key={idx}
                className="rounded border border-line bg-bg-soft px-2 py-0.5 font-mono text-[11px] text-ink"
              >
                {v === null ? "null" : String(v)}
              </span>
            ))}
          </div>
        )}
      </div>

      <div className="px-4 py-3">
        <div className="text-[11px] font-medium text-ink-faint mb-2">Top frequent values</div>
        {c.top_values.length === 0 ? (
          <span className="text-ink-faint">Data unavailable</span>
        ) : (
          <ul className="space-y-2">
            {c.top_values.slice(0, 5).map((tv, idx) => (
              <li key={idx} className="space-y-1">
                <div className="flex items-center justify-between gap-2 font-mono tabular-nums">
                  <span className="text-ink truncate max-w-[165px]" title={String(tv.value ?? "null")}>
                    {tv.value === null ? "null" : String(tv.value)}
                  </span>
                  <span className="text-ink-muted shrink-0">
                    {fmtInt(tv.count)} ({(tv.ratio * 100).toFixed(1)}%)
                  </span>
                </div>
                <div className="h-1 rounded-full bg-bg-hover overflow-hidden">
                  <div
                    className="h-full rounded-full bg-info"
                    style={{ width: `${Math.min(100, Math.max(0, tv.ratio * 100))}%` }}
                  />
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
