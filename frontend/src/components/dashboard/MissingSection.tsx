import { useMemo, useState } from "react";
import clsx from "clsx";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { SectionProps, SectionShell, Kpi, CHART_TOOLTIP_STYLE } from "./_shared";
import { AXIS_TICK, AXIS_TICK_TEXT, CHART_COLORS } from "@/components/charts/chartTheme";
import { fmtInt, fmtPercent } from "@/lib/format";

export function MissingSection({ profile }: SectionProps) {
  const { missing } = profile;
  const [severityFilter, setSeverityFilter] = useState<"all" | "severe">("all");

  const completeCells =
    missing.total_cells > 0
      ? Math.max(0, missing.total_cells - missing.total_missing)
      : null;
  const completenessRatio =
    missing.total_cells > 0 && completeCells !== null
      ? completeCells / missing.total_cells
      : null;

  const offenders = useMemo(() => {
    const affected = [...missing.per_column].filter((c) => c.missing_count > 0);
    const filtered =
      severityFilter === "severe"
        ? affected.filter((c) => c.missing_ratio >= 0.2)
        : affected;
    return filtered
      .sort((a, b) => b.missing_ratio - a.missing_ratio)
      .slice(0, 12)
      .map((c) => {
        const missingPct = Number((c.missing_ratio * 100).toFixed(2));
        return {
          column: c.column,
          missingPct,
          populatedPct: Number(Math.max(0, 100 - missingPct).toFixed(2)),
          count: c.missing_count,
        };
      });
  }, [missing.per_column, severityFilter]);

  const anyAffected = missing.per_column.some((c) => c.missing_count > 0);

  return (
    <SectionShell
      title="Missing-value analysis"
      subtitle="Cell-level missingness vs completeness proportion across affected columns."
      status={missing.status}
      reason={missing.reason}
      action={
        anyAffected && (
          <div className="inline-flex rounded-md border border-line bg-bg-soft divide-x divide-line text-xs">
            <button
              type="button"
              onClick={() => setSeverityFilter("all")}
              className={clsx(
                "px-2.5 py-1 transition-colors",
                severityFilter === "all" ? "bg-bg-elev text-ink font-medium" : "text-ink-muted hover:text-ink",
              )}
            >
              All affected
            </button>
            <button
              type="button"
              onClick={() => setSeverityFilter("severe")}
              className={clsx(
                "px-2.5 py-1 transition-colors",
                severityFilter === "severe" ? "bg-bg-elev text-ink font-medium" : "text-ink-muted hover:text-ink",
              )}
            >
              Severe (≥20%)
            </button>
          </div>
        )
      }
      bodyClassName="p-0"
    >
      <div className="grid grid-cols-2 sm:grid-cols-4 divide-y sm:divide-y-0 sm:divide-x divide-line border-b border-line">
        <Kpi
          label="Missing cells"
          value={fmtInt(missing.total_missing)}
          tone={missing.total_missing > 0 ? "warn" : "good"}
        />
        <Kpi
          label="Missing ratio"
          value={fmtPercent(missing.missing_ratio)}
          tone={missing.missing_ratio > 0.1 ? "bad" : missing.missing_ratio > 0 ? "warn" : "good"}
        />
        <Kpi
          label="Completeness"
          value={completenessRatio !== null ? fmtPercent(completenessRatio) : "—"}
          tone={completenessRatio !== null ? "good" : undefined}
        />
        <Kpi
          label="Cols affected"
          value={fmtInt(missing.columns_with_missing)}
          hint={`of ${fmtInt(profile.overview.columns)} total`}
        />
      </div>

      <div className="p-5">
        {!anyAffected ? (
          <div className="rounded-md border border-good/25 bg-good-soft/40 px-4 py-3 flex items-center gap-3 text-[13px] text-ink-muted">
            <span className="text-good font-semibold">✓</span>
            <span>No missing values detected — 100% of dataset cells are populated.</span>
          </div>
        ) : offenders.length === 0 ? (
          <p className="text-sm text-ink-muted">
            No columns exhibit ≥20% missing values. Switch back to &ldquo;All affected&rdquo; to inspect minor gaps.
          </p>
        ) : (
          <div>
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs font-medium text-ink-muted">Populated vs missing share per column</span>
              <span className="text-[11px] text-ink-faint font-mono">
                {offenders.length} shown
              </span>
            </div>
            <div className="h-64">
              <ResponsiveContainer>
                <BarChart data={offenders} layout="vertical" margin={{ left: 16, right: 20, top: 4, bottom: 4 }}>
                  <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="2 4" horizontal={false} />
                  <XAxis
                    type="number"
                    domain={[0, 100]}
                    tick={AXIS_TICK}
                    axisLine={{ stroke: CHART_COLORS.axis }}
                    tickLine={false}
                    unit="%"
                  />
                  <YAxis
                    type="category"
                    dataKey="column"
                    tick={AXIS_TICK_TEXT}
                    axisLine={false}
                    tickLine={false}
                    width={136}
                  />
                  <Tooltip
                    {...CHART_TOOLTIP_STYLE}
                    formatter={(value: unknown, name: string, payload: any) => {
                      if (typeof value !== "number") return ["—", name];
                      if (name === "Missing %") {
                        return [`${value}% (${fmtInt(payload?.payload?.count ?? 0)} cells)`, name];
                      }
                      return [`${value}%`, name];
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: 11, color: CHART_COLORS.tick }} />
                  <Bar
                    dataKey="missingPct"
                    name="Missing %"
                    stackId="cells"
                    fill={CHART_COLORS.warn}
                    radius={[0, 0, 0, 0]}
                    maxBarSize={18}
                    isAnimationActive={false}
                  />
                  <Bar
                    dataKey="populatedPct"
                    name="Populated %"
                    stackId="cells"
                    fill={CHART_COLORS.slate}
                    fillOpacity={0.45}
                    radius={[0, 3, 3, 0]}
                    maxBarSize={18}
                    isAnimationActive={false}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}
      </div>
    </SectionShell>
  );
}
