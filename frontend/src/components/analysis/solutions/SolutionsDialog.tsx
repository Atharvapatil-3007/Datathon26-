/**
 * Solutions dialog for one weakness / risk.
 *
 *   1. Understand  — what it means, your number vs a healthy level, causes,
 *                    what happens if nothing changes.
 *   2. Compare     — 3 options side by side: KPI after each option, 12-month
 *                    cumulative gain, impact/speed/ease/safety radar, table.
 *   3. Action plan — the recommended option, why, first steps, what to track,
 *                    and the effect of combining it with the runner-up.
 */
import { ReactNode, useEffect, useId, useRef, useState } from "react";
import { createPortal } from "react-dom";
import clsx from "clsx";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  LabelList,
  Legend,
  Line,
  LineChart,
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
import { AXIS_TICK, AXIS_TICK_TEXT, CHART_COLORS, RECHARTS_TOOLTIP } from "@/components/charts/chartTheme";
import type { SolutionIssue, SolutionOption } from "@/lib/types";
import {
  COMBINED_COLOR,
  HEALTHY_COLOR,
  LEVEL_LABEL,
  LEVEL_TONE,
  OPTION_COLORS,
  SEVERITY_META,
  TODAY_COLOR,
  fmtKpi,
  fmtMoney,
  months,
} from "./format";

type Tab = "understand" | "compare" | "plan";

interface Props {
  issue: SolutionIssue;
  basis: string;
  notes: string[];
  disclaimer: string;
  onClose: () => void;
}

export function SolutionsDialog({ issue, basis, notes, disclaimer, onClose }: Props) {
  const [tab, setTab] = useState<Tab>("understand");
  const [selected, setSelected] = useState<string>(issue.recommended);
  const closeRef = useRef<HTMLButtonElement>(null);
  const titleId = useId();

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    window.addEventListener("keydown", onKey);
    closeRef.current?.focus();
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener("keydown", onKey);
    };
  }, [onClose]);

  const sev = SEVERITY_META[issue.severity];
  const best = issue.options.find((o) => o.id === issue.recommended) ?? issue.options[0];
  const k = issue.kpi;

  return createPortal(
    <div
      className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/70 p-3 backdrop-blur-sm sm:p-8"
      onMouseDown={(e) => e.target === e.currentTarget && onClose()}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className="relative w-full max-w-5xl animate-fadeIn rounded-2xl border border-line-strong bg-bg-soft shadow-elev"
      >
        {/* Header */}
        <header className="flex items-start gap-4 border-b border-line px-6 pb-4 pt-5">
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2 text-[11px] uppercase tracking-[0.12em] text-ink-faint">
              <span className={clsx("rounded-full border px-2 py-0.5 normal-case tracking-normal", sev.pill)}>{sev.label} priority</span>
              <span>{issue.source === "risk" ? "Risk" : "Weakness"}</span>
              <span aria-hidden>·</span>
              <span>{issue.category_label}</span>
            </div>
            <h2 id={titleId} className="mt-2 font-display text-xl font-semibold leading-snug text-ink">
              {issue.title}
            </h2>
          </div>
          <button
            ref={closeRef}
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="grid h-8 w-8 shrink-0 place-items-center rounded-lg border border-line text-ink-muted hover:bg-bg-hover hover:text-ink"
          >
            ✕
          </button>
        </header>

        {/* Recommendation strip — always visible */}
        <div className="flex flex-wrap items-center gap-x-6 gap-y-3 border-b border-line bg-brand-soft/40 px-6 py-3.5">
          <div className="min-w-0 flex-1">
            <div className="text-[11px] font-medium uppercase tracking-[0.12em] text-brand">Recommended fix</div>
            <div className="mt-0.5 text-sm font-semibold text-ink">{best.title}</div>
          </div>
          {k.current !== null && best.kpi_after !== null && (
            <FromTo label={k.label} from={fmtKpi(k.current, k.unit)} to={fmtKpi(best.kpi_after, k.unit)} />
          )}
          <FromTo label={`Profit impact ${basis}`} to={fmtMoney(best.projected.profit_delta, true)} negative={(best.projected.profit_delta ?? 0) < 0} />
          <FromTo label="Full effect" to={months(best.timeframe_months)} />
        </div>

        {/* Tabs */}
        <div role="tablist" aria-label="Solution views" className="flex gap-1 border-b border-line px-4">
          {(
            [
              ["understand", "1 · Understand the problem"],
              ["compare", "2 · Compare solutions"],
              ["plan", "3 · Action plan"],
            ] as [Tab, string][]
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={tab === id}
              onClick={() => setTab(id)}
              className={clsx(
                "-mb-px whitespace-nowrap border-b-2 px-3.5 py-2.5 text-[13px] font-medium transition-colors",
                tab === id ? "border-brand text-ink" : "border-transparent text-ink-muted hover:text-ink",
              )}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="space-y-6 px-6 py-6">
          {tab === "understand" && <UnderstandTab issue={issue} best={best} />}
          {tab === "compare" && <CompareTab issue={issue} basis={basis} selected={selected} onSelect={setSelected} />}
          {tab === "plan" && <PlanTab issue={issue} best={best} basis={basis} />}

          <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4">
            <p className="max-w-3xl text-[11px] leading-relaxed text-ink-faint">
              {disclaimer}
              {notes.length > 0 && <> {notes.join(" ")}</>}
            </p>
            {tab !== "plan" ? (
              <button type="button" className="btn-primary btn-sm" onClick={() => setTab(tab === "understand" ? "compare" : "plan")}>
                {tab === "understand" ? "Compare solutions" : "See the action plan"} <span aria-hidden>→</span>
              </button>
            ) : (
              <button type="button" className="btn btn-sm" onClick={onClose}>
                Done
              </button>
            )}
          </footer>
        </div>
      </div>
    </div>,
    document.body,
  );
}

/* ==========================================================================
   1 · Understand
   ========================================================================== */

function UnderstandTab({ issue, best }: { issue: SolutionIssue; best: SolutionOption }) {
  const k = issue.kpi;
  const bestIndex = Math.max(0, issue.options.findIndex((o) => o.id === best.id));
  const gauge = [
    { name: "Today", value: k.current, color: TODAY_COLOR },
    { name: "After the recommended fix", value: best.kpi_after, color: OPTION_COLORS[bestIndex % OPTION_COLORS.length] },
    ...(k.healthy !== null ? [{ name: "Healthy level", value: k.healthy, color: HEALTHY_COLOR, outline: true }] : []),
  ].filter((d) => d.value !== null) as { name: string; value: number; color: string; outline?: boolean }[];

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
      <div className="space-y-5">
        <Block title="What's going on">
          <p className="text-sm leading-relaxed text-ink">{issue.explanation.what}</p>
          {issue.description && <p className="mt-2 text-sm leading-relaxed text-ink-muted">{issue.description}</p>}
        </Block>
        <Block title="Why it matters">
          <p className="text-sm leading-relaxed text-ink-muted">{issue.explanation.why_it_matters}</p>
        </Block>
        <Block title="Common causes">
          <ul className="flex flex-wrap gap-2">
            {issue.explanation.causes.map((c) => (
              <li key={c} className="rounded-lg border border-line bg-bg-card px-2.5 py-1 text-xs text-ink-muted">
                {c}
              </li>
            ))}
          </ul>
        </Block>
        <div className="rounded-xl border border-bad/30 bg-bad-soft/60 p-4">
          <div className="text-[11px] font-medium uppercase tracking-[0.12em] text-bad">If nothing changes</div>
          <p className="mt-1 text-sm leading-relaxed text-ink">{issue.explanation.if_ignored}</p>
        </div>
      </div>

      <div className="rounded-xl border border-line bg-bg-card p-4">
        <div className="text-sm font-semibold text-ink">{k.label}: where you are vs where you should be</div>
        <p className="mt-0.5 text-xs text-ink-muted">{k.healthy_text}</p>
        {gauge.length > 0 ? (
          <div className="mt-3 h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={gauge} layout="vertical" margin={{ top: 4, right: 56, left: 8, bottom: 4 }}>
                <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="2 4" horizontal={false} />
                <XAxis type="number" tick={AXIS_TICK} stroke={CHART_COLORS.axis} tickFormatter={(v) => fmtKpi(v, k.unit)} domain={[(min: number) => Math.min(0, min), "auto"]} />
                <YAxis type="category" dataKey="name" width={150} tick={AXIS_TICK_TEXT} stroke={CHART_COLORS.axis} />
                <ReferenceLine x={0} stroke={CHART_COLORS.axis} />
                <Tooltip {...RECHARTS_TOOLTIP} cursor={{ fill: "rgba(255,255,255,0.03)" }} formatter={(v: number) => [fmtKpi(v, k.unit), k.label]} />
                <Bar dataKey="value" radius={[0, 4, 4, 0]} barSize={22} isAnimationActive={false}>
                  {gauge.map((d) => (
                    <Cell
                      key={d.name}
                      fill={d.outline ? "rgba(34,197,94,0.12)" : d.color}
                      stroke={d.outline ? d.color : undefined}
                      strokeDasharray={d.outline ? "4 3" : undefined}
                    />
                  ))}
                  <LabelList dataKey="value" position="right" formatter={(v: number) => fmtKpi(v, k.unit)} style={{ fill: "#e5e7eb", fontSize: 11 }} />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <p className="mt-4 text-sm text-ink-muted">This figure isn't available in your data, so the options are compared on profit and cash impact.</p>
        )}
      </div>
    </div>
  );
}

/* ==========================================================================
   2 · Compare
   ========================================================================== */

function CompareTab({
  issue,
  basis,
  selected,
  onSelect,
}: {
  issue: SolutionIssue;
  basis: string;
  selected: string;
  onSelect: (id: string) => void;
}) {
  const k = issue.kpi;
  const opts = issue.options;

  const kpiData = [
    { name: "Today", value: k.current, color: TODAY_COLOR },
    ...opts.map((o, i) => ({ name: `Option ${i + 1}`, value: o.kpi_after, color: OPTION_COLORS[i % OPTION_COLORS.length] })),
  ].filter((d) => d.value !== null) as { name: string; value: number; color: string }[];

  const timeline = (opts[0]?.timeline ?? []).map((p, idx) => {
    const row: Record<string, number> = { month: p.month };
    opts.forEach((o, i) => (row[`o${i}`] = o.timeline[idx]?.cumulative_gain ?? 0));
    if (issue.combined) row.combined = issue.combined.timeline[idx]?.cumulative_gain ?? 0;
    return row;
  });

  const radar = (["impact", "speed", "ease", "safety"] as const).map((m) => {
    const row: Record<string, number | string> = { metric: m[0].toUpperCase() + m.slice(1) };
    opts.forEach((o, i) => (row[`o${i}`] = o.scores[m]));
    return row;
  });

  return (
    <div className="space-y-6">
      {/* Option cards */}
      <div className="grid gap-3 md:grid-cols-3">
        {opts.map((o, i) => (
          <OptionCard
            key={o.id}
            option={o}
            index={i}
            issue={issue}
            basis={basis}
            selected={selected === o.id}
            onSelect={() => onSelect(o.id)}
          />
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <ChartCard
          title={`${k.label} after each option`}
          subtitle={k.healthy !== null ? `Dashed line = healthy level (${fmtKpi(k.healthy, k.unit)})` : "Higher is better"}
        >
          {kpiData.length > 1 ? (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={kpiData} margin={{ top: 18, right: 12, left: 4, bottom: 4 }}>
                <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="2 4" vertical={false} />
                <XAxis dataKey="name" tick={AXIS_TICK_TEXT} stroke={CHART_COLORS.axis} />
                <YAxis tick={AXIS_TICK} stroke={CHART_COLORS.axis} width={56} tickFormatter={(v) => fmtKpi(v, k.unit)} domain={[(min: number) => Math.min(0, min), "auto"]} />
                <ReferenceLine y={0} stroke={CHART_COLORS.axis} />
                {k.healthy !== null && <ReferenceLine y={k.healthy} stroke={HEALTHY_COLOR} strokeDasharray="5 4" />}
                <Tooltip {...RECHARTS_TOOLTIP} cursor={{ fill: "rgba(255,255,255,0.03)" }} formatter={(v: number) => [fmtKpi(v, k.unit), k.label]} />
                <Bar dataKey="value" radius={[4, 4, 0, 0]} maxBarSize={56} isAnimationActive={false}>
                  {kpiData.map((d) => (
                    <Cell key={d.name} fill={d.color} />
                  ))}
                  <LabelList dataKey="value" position="top" formatter={(v: number) => fmtKpi(v, k.unit)} style={{ fill: "#e5e7eb", fontSize: 11 }} />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <EmptyChart />
          )}
        </ChartCard>

        <ChartCard title="Extra profit & cash over the next 12 months" subtitle="Cumulative gain vs doing nothing · below zero = still paying back the upfront cost">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={timeline} margin={{ top: 8, right: 12, left: 4, bottom: 4 }}>
              <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="2 4" vertical={false} />
              <XAxis dataKey="month" tick={AXIS_TICK} stroke={CHART_COLORS.axis} tickFormatter={(m) => (m === 0 ? "Now" : `M${m}`)} />
              <YAxis tick={AXIS_TICK} stroke={CHART_COLORS.axis} width={56} tickFormatter={(v) => fmtMoney(v)} />
              <ReferenceLine y={0} stroke={CHART_COLORS.axis} />
              <Tooltip
                {...RECHARTS_TOOLTIP}
                labelFormatter={(m) => (m === 0 ? "Today" : `Month ${m}`)}
                formatter={(v: number, name: string) => [fmtMoney(v, true), name]}
              />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              {opts.map((o, i) => (
                <Line
                  key={o.id}
                  type="monotone"
                  dataKey={`o${i}`}
                  name={`Option ${i + 1}`}
                  stroke={OPTION_COLORS[i % OPTION_COLORS.length]}
                  strokeWidth={selected === o.id ? 3 : 1.75}
                  dot={false}
                  isAnimationActive={false}
                />
              ))}
              {issue.combined && (
                <Line type="monotone" dataKey="combined" name="Best two combined" stroke={COMBINED_COLOR} strokeDasharray="5 4" strokeWidth={1.5} dot={false} isAnimationActive={false} />
              )}
            </LineChart>
          </ResponsiveContainer>
        </ChartCard>
      </div>

      <div className="grid gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <ChartCard title="How the options trade off" subtitle="Scores 0–100 · bigger area = better all-round">
          <ResponsiveContainer width="100%" height="100%">
            <RadarChart data={radar} outerRadius="72%">
              <PolarGrid stroke={CHART_COLORS.grid} />
              <PolarAngleAxis dataKey="metric" tick={AXIS_TICK_TEXT} />
              <PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
              {opts.map((o, i) => (
                <Radar
                  key={o.id}
                  name={`Option ${i + 1}`}
                  dataKey={`o${i}`}
                  stroke={OPTION_COLORS[i % OPTION_COLORS.length]}
                  fill={OPTION_COLORS[i % OPTION_COLORS.length]}
                  fillOpacity={selected === o.id ? 0.28 : 0.06}
                  strokeWidth={selected === o.id ? 2.5 : 1.25}
                  isAnimationActive={false}
                />
              ))}
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Tooltip {...RECHARTS_TOOLTIP} />
            </RadarChart>
          </ResponsiveContainer>
        </ChartCard>

        <ComparisonTable issue={issue} basis={basis} />
      </div>
    </div>
  );
}

function OptionCard({
  option,
  index,
  issue,
  basis,
  selected,
  onSelect,
}: {
  option: SolutionOption;
  index: number;
  issue: SolutionIssue;
  basis: string;
  selected: boolean;
  onSelect: () => void;
}) {
  const color = OPTION_COLORS[index % OPTION_COLORS.length];
  const isBest = option.id === issue.recommended;
  const k = issue.kpi;
  return (
    <button
      type="button"
      onClick={onSelect}
      aria-pressed={selected}
      className={clsx(
        "flex h-full flex-col rounded-xl border bg-bg-card p-4 text-left transition-colors",
        selected ? "border-line-strong ring-1 ring-line-strong" : "border-line hover:border-line-strong",
      )}
      style={{ borderTop: `3px solid ${color}` }}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="font-mono text-[11px] uppercase tracking-wider" style={{ color }}>
          Option {index + 1}
        </span>
        {isBest && <span className="rounded-full border border-brand/40 bg-brand-soft px-2 py-0.5 text-[10.5px] font-medium text-brand">★ Recommended</span>}
      </div>
      <div className="mt-1.5 text-sm font-semibold leading-snug text-ink">{option.title}</div>
      <p className="mt-1 text-xs leading-relaxed text-ink-muted">{option.summary}</p>

      <dl className="mt-3 grid grid-cols-2 gap-x-3 gap-y-2 text-xs">
        {k.current !== null && option.kpi_after !== null && (
          <Stat label={k.label} value={`${fmtKpi(k.current, k.unit)} → ${fmtKpi(option.kpi_after, k.unit)}`} />
        )}
        <Stat label={`Profit ${basis}`} value={fmtMoney(option.projected.profit_delta, true)} tone={(option.projected.profit_delta ?? 0) >= 0 ? "good" : "bad"} />
        {(option.projected.one_off_cash ?? 0) > 0 && <Stat label="Cash released" value={fmtMoney(option.projected.one_off_cash, true)} tone="good" />}
        <Stat label="Full effect" value={months(option.timeframe_months)} />
      </dl>

      <div className="mt-auto flex flex-wrap gap-1.5 pt-3">
        <Level label="Effort" level={option.effort} />
        <Level label="Cost" level={option.cost} />
        <Level label="Risk" level={option.risk} />
      </div>
    </button>
  );
}

function ComparisonTable({ issue, basis }: { issue: SolutionIssue; basis: string }) {
  const k = issue.kpi;
  const opts = issue.options;
  const rows: { label: string; render: (o: SolutionOption) => ReactNode; best?: (o: SolutionOption) => number }[] = [
    ...(k.current !== null ? [{ label: `${k.label} (today ${fmtKpi(k.current, k.unit)})`, render: (o: SolutionOption) => fmtKpi(o.kpi_after, k.unit), best: (o: SolutionOption) => (k.direction === "higher" ? 1 : -1) * (o.kpi_after ?? -Infinity) }] : []),
    { label: `Profit change ${basis}`, render: (o) => fmtMoney(o.projected.profit_delta, true), best: (o) => o.projected.profit_delta ?? -Infinity },
    { label: "Net margin after", render: (o) => fmtKpi(o.projected.net_margin, "percent"), best: (o) => o.projected.net_margin ?? -Infinity },
    { label: "One-off cash released", render: (o) => fmtMoney(o.projected.one_off_cash) },
    { label: "Upfront cost", render: (o) => fmtMoney(o.projected.upfront_cost) },
    { label: "Pays back in", render: (o) => (o.payback_month === null ? "Not within 12 months" : months(o.payback_month)) },
    { label: "Time to full effect", render: (o) => months(o.timeframe_months) },
    { label: "Overall score", render: (o) => `${Math.round(o.scores.overall)} / 100`, best: (o) => o.scores.overall },
  ];
  return (
    <div className="overflow-x-auto rounded-xl border border-line bg-bg-card">
      <table className="w-full text-left text-xs">
        <thead>
          <tr className="border-b border-line text-ink-faint">
            <th className="px-3 py-2.5 font-medium">Side by side</th>
            {opts.map((o, i) => (
              <th key={o.id} className="px-3 py-2.5 font-medium" style={{ color: OPTION_COLORS[i % OPTION_COLORS.length] }}>
                Option {i + 1}
                {o.id === issue.recommended && <span className="ml-1 text-brand">★</span>}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const bestVal = r.best ? Math.max(...opts.map(r.best)) : null;
            return (
              <tr key={r.label} className="border-b border-line last:border-0">
                <td className="px-3 py-2 text-ink-muted">{r.label}</td>
                {opts.map((o) => (
                  <td key={o.id} className={clsx("px-3 py-2 font-mono tabular-nums", r.best && r.best(o) === bestVal ? "font-semibold text-ink" : "text-ink-muted")}>
                    {r.render(o)}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/* ==========================================================================
   3 · Action plan
   ========================================================================== */

function PlanTab({ issue, best, basis }: { issue: SolutionIssue; best: SolutionOption; basis: string }) {
  const k = issue.kpi;
  const runner = issue.options.find((o) => o.id === issue.recommendation.pair_with);
  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
      <div className="space-y-5">
        <div className="rounded-xl border border-brand/40 bg-brand-soft/50 p-5">
          <div className="text-[11px] font-medium uppercase tracking-[0.12em] text-brand">★ Best option for you</div>
          <div className="mt-1 text-lg font-semibold text-ink">{best.title}</div>
          <p className="mt-2 text-sm leading-relaxed text-ink">{issue.recommendation.why}</p>
        </div>

        <Block title="First steps">
          <ol className="space-y-2.5">
            {issue.recommendation.first_steps.map((s, i) => (
              <li key={s} className="flex gap-3">
                <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full border border-brand/40 bg-brand-soft font-mono text-[11px] text-brand">
                  {i + 1}
                </span>
                <span className="pt-0.5 text-sm text-ink">{s}</span>
              </li>
            ))}
          </ol>
        </Block>

        <div className="grid gap-4 sm:grid-cols-2">
          <Block title="Assumptions behind the numbers">
            <ul className="list-disc space-y-1 pl-4 text-xs text-ink-muted">
              {best.assumptions.map((a) => (
                <li key={a}>{a}</li>
              ))}
            </ul>
          </Block>
          <Block title="Watch out for">
            <p className="text-xs leading-relaxed text-ink-muted">{best.downside}</p>
          </Block>
        </div>
      </div>

      <div className="space-y-5">
        <Block title="Track these to know it's working">
          <ul className="space-y-1.5">
            {issue.recommendation.watch.map((w) => (
              <li key={w} className="flex items-center gap-2 text-sm text-ink">
                <span className="h-1.5 w-1.5 rounded-full bg-brand" aria-hidden />
                {w}
              </li>
            ))}
          </ul>
        </Block>

        {issue.combined && runner && (
          <div className="rounded-xl border border-line bg-bg-card p-4">
            <div className="text-sm font-semibold text-ink">Go further: combine with “{runner.title}”</div>
            <p className="mt-1 text-xs text-ink-muted">Once the first fix is running, adding the runner-up compounds the effect.</p>
            <dl className="mt-3 grid grid-cols-2 gap-3 text-xs">
              {k.current !== null && issue.combined.kpi_after !== null && (
                <Stat label={`${k.label} together`} value={`${fmtKpi(k.current, k.unit)} → ${fmtKpi(issue.combined.kpi_after, k.unit)}`} />
              )}
              <Stat label={`Profit ${basis}`} value={fmtMoney(issue.combined.projected.profit_delta, true)} tone={(issue.combined.projected.profit_delta ?? 0) >= 0 ? "good" : "bad"} />
            </dl>
          </div>
        )}
      </div>
    </div>
  );
}

/* ==========================================================================
   Small pieces
   ========================================================================== */

function FromTo({ label, from, to, negative }: { label: string; from?: string; to: string; negative?: boolean }) {
  return (
    <div className="text-right">
      <div className="text-[11px] text-ink-faint">{label}</div>
      <div className="font-mono text-sm tabular-nums text-ink">
        {from && <span className="text-ink-muted">{from} → </span>}
        <span className={clsx("font-semibold", negative ? "text-bad" : "text-brand")}>{to}</span>
      </div>
    </div>
  );
}

function Block({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section>
      <h3 className="mb-2 text-[11px] font-medium uppercase tracking-[0.12em] text-ink-faint">{title}</h3>
      {children}
    </section>
  );
}

function ChartCard({ title, subtitle, children }: { title: string; subtitle: string; children: ReactNode }) {
  return (
    <div className="rounded-xl border border-line bg-bg-card p-4">
      <div className="text-sm font-semibold text-ink">{title}</div>
      <div className="mt-0.5 text-xs text-ink-faint">{subtitle}</div>
      <div className="mt-3 h-64">{children}</div>
    </div>
  );
}

function EmptyChart() {
  return <div className="grid h-full place-items-center text-sm text-ink-muted">Not enough data to chart this figure.</div>;
}

function Stat({ label, value, tone }: { label: string; value: string; tone?: "good" | "bad" }) {
  return (
    <div>
      <dt className="text-ink-faint">{label}</dt>
      <dd className={clsx("mt-0.5 font-mono tabular-nums", tone === "good" ? "text-good" : tone === "bad" ? "text-bad" : "text-ink")}>{value}</dd>
    </div>
  );
}

function Level({ label, level }: { label: string; level: SolutionOption["effort"] }) {
  return (
    <span className={clsx("rounded border px-1.5 py-0.5 text-[10.5px]", LEVEL_TONE[level])}>
      {label}: {LEVEL_LABEL[level]}
    </span>
  );
}
