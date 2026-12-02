import { useMemo, useState } from "react";
import clsx from "clsx";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  PolarAngleAxis,
  PolarGrid,
  PolarRadiusAxis,
  Radar,
  RadarChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { SectionProps, SectionShell, Bar as ProgressBar, CHART_TOOLTIP_STYLE } from "./_shared";
import { AXIS_TICK, AXIS_TICK_TEXT, CHART_COLORS } from "@/components/charts/chartTheme";
import { GradeBadge } from "@/components/ui/Badges";
import { ScoreRing, scoreLabel } from "@/components/ui/ScoreRing";
import { fmtDecimal } from "@/lib/format";

export function QualitySection({ profile }: SectionProps) {
  const q = profile.quality;
  const overall = q.overall_score;
  const [sortOrder, setSortOrder] = useState<"lowest" | "highest">("lowest");

  const dimensions = useMemo(
    () => [
      { key: "Completeness", value: q.dimensions.completeness },
      { key: "Uniqueness", value: q.dimensions.uniqueness },
      { key: "Validity", value: q.dimensions.validity },
      { key: "Consistency", value: q.dimensions.consistency },
    ],
    [q.dimensions],
  );

  const radarData = useMemo(
    () =>
      dimensions
        .filter((d) => d.value !== undefined && d.value !== null && Number.isFinite(d.value))
        .map((d) => ({
          dimension: d.key,
          score: Number((d.value as number).toFixed(1)),
          fullMark: 100,
        })),
    [dimensions],
  );

  const rankedColumns = useMemo(
    () =>
      [...profile.column_profiles]
        .sort((a, b) =>
          sortOrder === "lowest"
            ? a.quality_score - b.quality_score
            : b.quality_score - a.quality_score,
        )
        .slice(0, 10)
        .map((c) => ({
          name: c.name,
          score: Number(c.quality_score.toFixed(1)),
          completeness: Number(((1 - c.missing_ratio) * 100).toFixed(1)),
          missingPct: Number((c.missing_ratio * 100).toFixed(1)),
        })),
    [profile.column_profiles, sortOrder],
  );

  return (
    <div className="space-y-5">
      <SectionShell
        title="Data quality score & dimensions"
        subtitle="Composite dataset health across completeness, uniqueness, validity and consistency."
      >
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-center">
          <div className="lg:col-span-3 flex flex-col items-center justify-center py-2 lg:border-r lg:border-line lg:pr-4">
            <ScoreRing score={overall} grade={q.grade} size="lg" label="/ 100" />
            <div className="mt-3 flex items-center gap-2 text-xs text-ink-muted">
              <span className="font-medium text-ink">{scoreLabel(overall)}</span>
              <GradeBadge value={q.grade} />
            </div>
          </div>

          <div className="lg:col-span-4 h-60">
            <div className="text-xs font-medium text-ink-muted mb-1">Dimension balance</div>
            {radarData.length >= 3 ? (
              <div className="h-52">
                <ResponsiveContainer>
                  <RadarChart data={radarData} cx="50%" cy="52%" outerRadius="72%">
                    <PolarGrid stroke={CHART_COLORS.grid} />
                    <PolarAngleAxis
                      dataKey="dimension"
                      tick={{ fill: CHART_COLORS.tick, fontSize: 11, fontFamily: "Inter, sans-serif" }}
                    />
                    <PolarRadiusAxis
                      domain={[0, 100]}
                      tick={{ fill: CHART_COLORS.tickFaint, fontSize: 9, fontFamily: "'IBM Plex Mono', monospace" }}
                      axisLine={false}
                    />
                    <Radar
                      name="Score"
                      dataKey="score"
                      stroke={CHART_COLORS.brand}
                      fill={CHART_COLORS.brand}
                      fillOpacity={0.22}
                      strokeWidth={2}
                      isAnimationActive={false}
                    />
                    <Tooltip
                      {...CHART_TOOLTIP_STYLE}
                      formatter={(val: unknown) => [
                        typeof val === "number" ? `${val} / 100` : "—",
                        "Score",
                      ]}
                    />
                  </RadarChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <div className="flex h-48 items-center justify-center text-xs text-ink-faint">
                Data unavailable — need 3+ scored dimensions.
              </div>
            )}
          </div>

          <div className="lg:col-span-5 space-y-3.5 lg:border-l lg:border-line lg:pl-6">
            <div className="text-xs font-medium text-ink-muted">Dimension breakdown</div>
            {dimensions.map((d) => (
              <Dimension key={d.key} label={d.key} value={d.value} />
            ))}
          </div>
        </div>

        {q.notes.length > 0 && (
          <div className="mt-5 border-t border-line pt-4">
            <div className="text-xs font-medium text-ink-muted mb-2">Profiler quality notes</div>
            <ul className="space-y-1 text-xs text-ink-muted">
              {q.notes.map((n) => (
                <li key={n} className="flex items-start gap-2">
                  <span className="text-warn mt-0.5">•</span>
                  <span>{n}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </SectionShell>

      {rankedColumns.length > 0 && (
        <SectionShell
          title="Column quality vs completeness benchmark"
          subtitle="Side-by-side structural quality score and cell completeness across top columns relative to the 70-point pass threshold."
          action={
            <div className="inline-flex rounded-md border border-line bg-bg-soft divide-x divide-line text-xs">
              <button
                type="button"
                onClick={() => setSortOrder("lowest")}
                className={clsx(
                  "px-2.5 py-1 transition-colors",
                  sortOrder === "lowest" ? "bg-bg-elev text-ink font-medium" : "text-ink-muted hover:text-ink",
                )}
              >
                Lowest scoring
              </button>
              <button
                type="button"
                onClick={() => setSortOrder("highest")}
                className={clsx(
                  "px-2.5 py-1 transition-colors",
                  sortOrder === "highest" ? "bg-bg-elev text-ink font-medium" : "text-ink-muted hover:text-ink",
                )}
              >
                Highest scoring
              </button>
            </div>
          }
        >
          <div className="h-72">
            <ResponsiveContainer>
              <BarChart
                data={rankedColumns}
                layout="vertical"
                margin={{ top: 4, right: 24, left: 12, bottom: 4 }}
              >
                <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="2 4" horizontal={false} />
                <XAxis
                  type="number"
                  domain={[0, 100]}
                  tick={AXIS_TICK}
                  axisLine={{ stroke: CHART_COLORS.axis }}
                  tickLine={false}
                />
                <YAxis
                  type="category"
                  dataKey="name"
                  width={150}
                  tick={AXIS_TICK_TEXT}
                  axisLine={false}
                  tickLine={false}
                />
                <ReferenceLine x={70} stroke={CHART_COLORS.warn} strokeDasharray="3 3" />
                <ReferenceLine x={90} stroke={CHART_COLORS.good} strokeDasharray="3 3" />
                <Tooltip
                  {...CHART_TOOLTIP_STYLE}
                  formatter={(value: unknown, name: string, payload: any) => {
                    if (typeof value !== "number") return ["—", name];
                    if (name === "Quality Score") {
                      return [`${value} / 100 (${payload?.payload?.missingPct ?? 0}% missing)`, name];
                    }
                    return [`${value}%`, name];
                  }}
                />
                <Bar dataKey="score" name="Quality Score" radius={[0, 3, 3, 0]} maxBarSize={12} isAnimationActive={false}>
                  {rankedColumns.map((col) => (
                    <Cell
                      key={col.name}
                      fill={
                        col.score >= 90
                          ? CHART_COLORS.good
                          : col.score >= 70
                            ? CHART_COLORS.brand
                            : col.score >= 60
                              ? CHART_COLORS.warn
                              : CHART_COLORS.bad
                      }
                    />
                  ))}
                </Bar>
                <Bar
                  dataKey="completeness"
                  name="Completeness %"
                  fill={CHART_COLORS.slateLight}
                  fillOpacity={0.45}
                  radius={[0, 3, 3, 0]}
                  maxBarSize={8}
                  isAnimationActive={false}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="mt-2 flex flex-wrap items-center gap-4 text-[11px] font-mono text-ink-faint">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-sm bg-brand" /> Quality score
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-sm bg-ink-muted opacity-60" /> Completeness %
            </span>
            <span className="inline-flex items-center gap-1.5 text-warn">
              --- 70pt baseline
            </span>
            <span className="inline-flex items-center gap-1.5 text-good">
              --- 90pt strong
            </span>
          </div>
        </SectionShell>
      )}
    </div>
  );
}

function Dimension({ label, value }: { label: string; value?: number }) {
  if (value === undefined || value === null || !Number.isFinite(value)) {
    return (
      <div className="flex items-center justify-between text-sm text-ink-muted">
        <span>{label}</span>
        <span className="font-mono text-xs text-ink-faint">Data unavailable</span>
      </div>
    );
  }
  const tone =
    value >= 90 ? "good" : value >= 70 ? "info" : value >= 60 ? "warn" : "bad";
  return (
    <div>
      <div className="flex items-center justify-between text-[13px]">
        <span className="text-ink font-medium">{label}</span>
        <span
          className={clsx(
            "font-mono tabular-nums font-medium",
            tone === "good" && "text-good",
            tone === "info" && "text-brand",
            tone === "warn" && "text-warn",
            tone === "bad" && "text-bad",
          )}
        >
          {fmtDecimal(value, 1)}
          <span className="text-[10px] text-ink-faint font-normal"> / 100</span>
        </span>
      </div>
      <div className="mt-1.5">
        <ProgressBar ratio={value / 100} tone={tone} />
      </div>
    </div>
  );
}
