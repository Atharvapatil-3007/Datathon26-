import { useMemo, useState } from "react";
import clsx from "clsx";
import {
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
import { SectionProps, SectionShell, Kpi, CHART_TOOLTIP_STYLE } from "./_shared";
import { AXIS_TICK, AXIS_TICK_TEXT, CHART_COLORS } from "@/components/charts/chartTheme";
import { fmtDecimal, fmtInt } from "@/lib/format";
import { FOCUS_RING } from "@/lib/a11y";
import type { CorrelationPair } from "@/lib/types";

export function CorrelationsSection({ profile }: SectionProps) {
  const { correlations } = profile;
  const [hovered, setHovered] = useState<{ row: string; col: string; value: number | null } | null>(null);
  const [filterMode, setFilterMode] = useState<"all" | "strong">("all");
  const [selectedColumn, setSelectedColumn] = useState<string | null>(null);

  const pairStats = useMemo(() => {
    const n = correlations.columns.length;
    let validPairs = 0;
    let strongPos = 0;
    let strongNeg = 0;
    for (let i = 0; i < n; i++) {
      for (let j = i + 1; j < n; j++) {
        const val = correlations.matrix?.[i]?.[j];
        if (typeof val === "number" && Number.isFinite(val)) {
          validPairs++;
          if (val >= 0.6) strongPos++;
          else if (val <= -0.6) strongNeg++;
        }
      }
    }
    return {
      vars: n,
      validPairs,
      strongPos: Math.max(strongPos, correlations.strong_positive.length),
      strongNeg: Math.max(strongNeg, correlations.strong_negative.length),
    };
  }, [correlations]);

  const rankedPairs = useMemo(() => {
    if (selectedColumn) {
      const idx = correlations.columns.indexOf(selectedColumn);
      if (idx !== -1) {
        const rows = correlations.columns
          .map((colName, j) => {
            if (j === idx) return null;
            const raw = correlations.matrix?.[idx]?.[j];
            if (typeof raw !== "number" || !Number.isFinite(raw)) return null;
            if (filterMode === "strong" && Math.abs(raw) < 0.6) return null;
            return {
              pair: colName,
              coefficient: Number(raw.toFixed(4)),
            };
          })
          .filter((r): r is { pair: string; coefficient: number } => r !== null)
          .sort((a, b) => Math.abs(b.coefficient) - Math.abs(a.coefficient));
        return rows.slice(0, 12);
      }
    }

    const base =
      correlations.top_pairs.length > 0
        ? correlations.top_pairs
        : [...correlations.strong_positive, ...correlations.strong_negative];
    const filtered =
      filterMode === "strong"
        ? base.filter((p) => Math.abs(p.coefficient) >= 0.6)
        : base;
    return [...filtered]
      .sort((a, b) => Math.abs(b.coefficient) - Math.abs(a.coefficient))
      .slice(0, 12)
      .map((p) => ({
        pair: `${p.column_a} · ${p.column_b}`,
        coefficient: Number(p.coefficient.toFixed(4)),
      }));
  }, [correlations, filterMode, selectedColumn]);

  return (
    <div className="space-y-5">
      {correlations.status === "ok" && correlations.columns.length > 0 && (
        <div className="panel-strip grid grid-cols-2 sm:grid-cols-4 divide-y sm:divide-y-0 sm:divide-x divide-line">
          <Kpi label="Numerical vars" value={fmtInt(pairStats.vars)} />
          <Kpi label="Measured pairs" value={fmtInt(pairStats.validPairs)} />
          <Kpi
            label="Strong positive (r ≥ 0.6)"
            value={fmtInt(pairStats.strongPos)}
            tone={pairStats.strongPos > 0 ? "good" : undefined}
          />
          <Kpi
            label="Strong negative (r ≤ -0.6)"
            value={fmtInt(pairStats.strongNeg)}
            tone={pairStats.strongNeg > 0 ? "bad" : undefined}
          />
        </div>
      )}

      <SectionShell
        title="Correlation matrix & ranked pairs"
        subtitle="Click any column label or matrix cell to isolate that variable's Pearson r profile across the schema."
        status={correlations.status}
        reason={correlations.reason}
        action={
          correlations.columns.length > 0 && (
            <div className="flex flex-wrap items-center gap-2">
              {selectedColumn && (
                <button
                  type="button"
                  onClick={() => setSelectedColumn(null)}
                  className="rounded-md border border-brand-muted bg-brand-soft px-2.5 py-1 text-xs font-medium text-brand hover:bg-brand-muted/30"
                >
                  Focus: {selectedColumn} ×
                </button>
              )}
              <div className="inline-flex rounded-md border border-line bg-bg-soft divide-x divide-line text-xs">
                <button
                  type="button"
                  onClick={() => setFilterMode("all")}
                  className={clsx(
                    "px-2.5 py-1 transition-colors",
                    filterMode === "all" ? "bg-bg-elev text-ink font-medium" : "text-ink-muted hover:text-ink",
                  )}
                >
                  All pairs
                </button>
                <button
                  type="button"
                  onClick={() => setFilterMode("strong")}
                  className={clsx(
                    "px-2.5 py-1 transition-colors",
                    filterMode === "strong" ? "bg-bg-elev text-ink font-medium" : "text-ink-muted hover:text-ink",
                  )}
                >
                  Strong (|r| ≥ 0.6)
                </button>
              </div>
            </div>
          )
        }
      >
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-6">
          <div className="xl:col-span-7 overflow-x-auto">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
              <span className="text-xs font-medium text-ink-muted">
                Pearson heatmap ({correlations.columns.length} × {correlations.columns.length})
              </span>
              {hovered ? (
                <span className="font-mono text-xs text-ink bg-bg-soft border border-line rounded px-2.5 py-1">
                  {hovered.row} × {hovered.col}:{" "}
                  {hovered.value === null ? (
                    <span className="text-ink-faint">Data unavailable</span>
                  ) : (
                    <span className={hovered.value >= 0 ? "text-good" : "text-bad"}>
                      r = {hovered.value.toFixed(3)}
                    </span>
                  )}
                </span>
              ) : (
                <span className="text-[11px] text-ink-faint">Click header or cell to inspect</span>
              )}
            </div>
            <Heatmap
              columns={correlations.columns}
              matrix={correlations.matrix}
              hovered={hovered}
              selectedColumn={selectedColumn}
              onHover={setHovered}
              onSelectColumn={(col) =>
                setSelectedColumn((prev) => (prev === col ? null : col))
              }
            />
          </div>

          <div className="xl:col-span-5 xl:border-l xl:border-line xl:pl-6 space-y-5">
            {rankedPairs.length > 0 ? (
              <div>
                <div className="flex items-center justify-between mb-2">
                  <span className="text-xs font-medium text-ink-muted">
                    {selectedColumn ? `Correlations with ${selectedColumn}` : "Ranked correlation pairs"}
                  </span>
                  <span className="text-[11px] font-mono text-ink-faint">Pearson r</span>
                </div>
                <div className="h-64">
                  <ResponsiveContainer>
                    <BarChart
                      data={rankedPairs}
                      layout="vertical"
                      margin={{ top: 4, right: 16, left: 10, bottom: 4 }}
                    >
                      <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="2 4" horizontal={false} />
                      <XAxis
                        type="number"
                        domain={[-1, 1]}
                        ticks={[-1, -0.6, 0, 0.6, 1]}
                        tick={AXIS_TICK}
                        axisLine={{ stroke: CHART_COLORS.axis }}
                        tickLine={false}
                      />
                      <YAxis
                        type="category"
                        dataKey="pair"
                        width={148}
                        tick={{ ...AXIS_TICK_TEXT, fontSize: 10 }}
                        axisLine={false}
                        tickLine={false}
                      />
                      <ReferenceLine x={0} stroke={CHART_COLORS.axis} />
                      <ReferenceLine x={0.6} stroke={CHART_COLORS.good} strokeDasharray="3 3" strokeOpacity={0.5} />
                      <ReferenceLine x={-0.6} stroke={CHART_COLORS.bad} strokeDasharray="3 3" strokeOpacity={0.5} />
                      <Tooltip
                        {...CHART_TOOLTIP_STYLE}
                        formatter={(val: unknown) => [
                          typeof val === "number" ? val.toFixed(3) : "—",
                          "Pearson r",
                        ]}
                      />
                      <Bar dataKey="coefficient" radius={[3, 3, 3, 3]} maxBarSize={18} isAnimationActive={false}>
                        {rankedPairs.map((p) => (
                          <Cell
                            key={p.pair}
                            fill={p.coefficient >= 0 ? CHART_COLORS.good : CHART_COLORS.bad}
                          />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            ) : (
              <div className="rounded-lg border border-line bg-bg-soft p-4">
                <div className="text-xs font-medium text-ink-muted mb-1">Ranked correlation pairs</div>
                <p className="text-xs text-ink-faint">
                  {filterMode === "strong"
                    ? "No strong pairs (|r| ≥ 0.6) match the current filter."
                    : "Data unavailable — no correlation pairs computed."}
                </p>
              </div>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-1 gap-4 border-t border-line pt-4">
              <PairList
                title="Strongest positive"
                pairs={correlations.strong_positive.slice(0, 5)}
                emptyText="No strong positive correlations found (r ≥ 0.6)."
              />
              <PairList
                title="Strongest negative"
                pairs={correlations.strong_negative.slice(0, 5)}
                emptyText="No strong negative correlations found (r ≤ -0.6)."
              />
            </div>
          </div>
        </div>
      </SectionShell>
    </div>
  );
}

function Heatmap({
  columns,
  matrix,
  hovered,
  selectedColumn,
  onHover,
  onSelectColumn,
}: {
  columns: string[];
  matrix: number[][];
  hovered: { row: string; col: string; value: number | null } | null;
  selectedColumn: string | null;
  onHover: (v: { row: string; col: string; value: number | null } | null) => void;
  onSelectColumn: (col: string) => void;
}) {
  if (columns.length === 0) {
    return (
      <p className="text-sm text-ink-muted">
        Data unavailable — not enough numerical columns to build a correlation heatmap.
      </p>
    );
  }
  return (
    <div className="inline-block">
      <table className="border-separate border-spacing-1" onMouseLeave={() => onHover(null)}>
        <thead>
          <tr>
            <th className="sticky left-0 bg-bg-card" />
            {columns.map((c) => (
              <th
                key={c}
                onClick={() => onSelectColumn(c)}
                className={clsx(
                  "px-1 py-1 text-[10px] font-medium whitespace-nowrap max-w-[76px] truncate transition-colors cursor-pointer",
                  selectedColumn === c
                    ? "text-brand underline underline-offset-4"
                    : hovered?.col === c
                      ? "text-ink"
                      : "text-ink-muted hover:text-ink",
                )}
                title={`Click to isolate correlations for ${c}`}
              >
                {c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {columns.map((rowName, i) => (
            <tr key={rowName}>
              <th scope="row" className="pr-2 py-1 text-right max-w-[120px]">
                <button
                  type="button"
                  onClick={() => onSelectColumn(rowName)}
                  aria-pressed={selectedColumn === rowName}
                  className={clsx(
                    "max-w-full truncate rounded text-[10px] font-medium whitespace-nowrap transition-colors",
                    FOCUS_RING,
                    selectedColumn === rowName
                      ? "text-brand"
                      : hovered?.row === rowName
                        ? "text-ink"
                        : "text-ink-muted hover:text-ink",
                  )}
                  title={`Isolate correlations for ${rowName}`}
                >
                  {rowName}
                </button>
              </th>
              {columns.map((colName, j) => {
                const rawVal = matrix?.[i]?.[j];
                const value =
                  typeof rawVal === "number" && Number.isFinite(rawVal) ? rawVal : null;
                const isDiagonal = i === j;
                const active = hovered?.row === rowName && hovered?.col === colName;
                const inFocusedBand =
                  selectedColumn !== null &&
                  (selectedColumn === rowName || selectedColumn === colName);
                return (
                  <CellBox
                    key={j}
                    value={value}
                    isDiagonal={isDiagonal}
                    active={active}
                    dimmed={selectedColumn !== null && !inFocusedBand}
                    onEnter={() => onHover({ row: rowName, col: colName, value })}
                    onClick={() => onSelectColumn(rowName)}
                  />
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <div className="mt-4 flex flex-wrap items-center gap-3 text-[11px] font-mono text-ink-muted">
        <span>-1.0</span>
        <div
          className="h-2.5 w-36 rounded-sm border border-line"
          style={{
            background: "linear-gradient(90deg, rgb(239,68,68) 0%, rgb(62,68,78) 50%, rgb(16,185,129) 100%)",
          }}
        />
        <span>+1.0</span>
        <span className="text-ink-faint font-sans ml-2">Diverging Pearson r scale</span>
      </div>
    </div>
  );
}

function CellBox({
  value,
  isDiagonal,
  active,
  dimmed,
  onEnter,
  onClick,
}: {
  value: number | null;
  isDiagonal: boolean;
  active: boolean;
  dimmed: boolean;
  onEnter: () => void;
  onClick: () => void;
}) {
  const bg = isDiagonal
    ? "#202329"
    : value === null
      ? "#17191d"
      : correlationColor(value);

  const highContrast = value !== null && Math.abs(value) >= 0.45 && !isDiagonal;

  return (
    <td
      onMouseEnter={onEnter}
      onClick={onClick}
      className={clsx(
        "w-11 h-10 min-w-[2.75rem] text-[10px] font-mono text-center align-middle rounded transition-all cursor-pointer",
        isDiagonal || value === null
          ? "text-ink-faint"
          : highContrast
            ? "text-slate-950 font-semibold"
            : "text-ink font-medium",
        active && "ring-2 ring-ink scale-105",
        dimmed && "opacity-35",
      )}
      style={{ backgroundColor: bg }}
      title={value === null ? "Data unavailable" : `r = ${value.toFixed(4)}`}
    >
      {isDiagonal ? "1.00" : value === null ? "—" : value.toFixed(2)}
    </td>
  );
}

function correlationColor(v: number): string {
  const clamped = Math.max(-1, Math.min(1, v));
  const t = (clamped + 1) / 2;
  const red = { r: 239, g: 68, b: 68 };
  const mid = { r: 62, g: 68, b: 78 };
  const green = { r: 16, g: 185, b: 129 };
  const mix =
    t < 0.5 ? blend(red, mid, t * 2) : blend(mid, green, (t - 0.5) * 2);
  return `rgb(${mix.r}, ${mix.g}, ${mix.b})`;
}

function blend(
  a: { r: number; g: number; b: number },
  b: { r: number; g: number; b: number },
  t: number,
) {
  const inv = 1 - t;
  return {
    r: Math.round(a.r * inv + b.r * t),
    g: Math.round(a.g * inv + b.g * t),
    b: Math.round(a.b * inv + b.b * t),
  };
}

function PairList({
  title,
  pairs,
  emptyText,
}: {
  title: string;
  pairs: CorrelationPair[];
  emptyText: string;
}) {
  return (
    <div>
      <div className="text-xs font-medium text-ink-muted mb-2">{title}</div>
      {pairs.length === 0 ? (
        <p className="text-xs text-ink-faint">{emptyText}</p>
      ) : (
        <ul className="divide-y divide-line border-t border-b border-line">
          {pairs.map((p) => (
            <li
              key={`${p.column_a}-${p.column_b}`}
              className="flex items-center justify-between gap-2 text-xs py-2"
            >
              <div className="min-w-0">
                <div className="text-ink font-medium truncate">
                  {p.column_a} <span className="text-ink-faint">·</span> {p.column_b}
                </div>
                <div className="text-[11px] text-ink-faint capitalize">
                  {p.strength.replace(/_/g, " ")} {p.direction}
                </div>
              </div>
              <span
                className={clsx(
                  "font-mono text-xs font-medium shrink-0",
                  p.direction === "positive" ? "text-good" : "text-bad",
                )}
              >
                {fmtDecimal(p.coefficient, 3)}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
