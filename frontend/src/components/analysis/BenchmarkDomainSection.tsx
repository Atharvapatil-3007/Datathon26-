import clsx from "clsx";
import { Card } from "@/components/ui/Card";
import { fmtCompactCurrency, fmtDecimal } from "@/lib/format";
import type {
  ActionPlanItem,
  BenchmarkDomainAnalysisPayload,
} from "@/lib/types";

function fmtCell(val: number | null | undefined, unit: string): string {
  if (val === null || val === undefined || !Number.isFinite(val)) return "Unavailable";
  if (unit === "percent") return `${fmtDecimal(val, 2)}%`;
  if (unit === "ratio") return `${fmtDecimal(val, 2)}x`;
  if (unit === "count") return val.toLocaleString();
  if (unit === "days") return `${val.toFixed(0)} days`;
  return fmtCompactCurrency(val);
}

export function BenchmarkDomainSection({
  domainData,
  primaryName,
  competitorName,
  marketName,
}: {
  domainData: BenchmarkDomainAnalysisPayload;
  primaryName: string;
  competitorName: string;
  marketName?: string;
}) {
  const kpiRows = domainData.domain_comparisons.filter((r) => r.category === "domain_kpi");
  const hasMultiPeers = domainData.competitor_profiles.length > 1;
  const plan = domainData.action_plan;

  return (
    <div className="space-y-6">
      {/* Scope & Domain Header */}
      <Card
        eyebrow="Industry-aware competitive intelligence"
        title={`${domainData.domain_display_name} — Competitive Benchmark`}
        subtitle={
          domainData.subcategory
            ? `Subcategory: ${domainData.subcategory.replace(/_/g, " ")} · Compared against ${domainData.competitor_profiles.length} competitor dataset(s).`
            : `Evaluated using ${domainData.domain_display_name} KPIs across ${domainData.competitor_profiles.length} competitor dataset(s).`
        }
      >
        <div className="rounded-xl border border-info/30 bg-info-soft/40 px-4 py-3 text-xs text-ink">
          <strong className="font-semibold">Benchmark Scope Notice:</strong>{" "}
          {domainData.scope_disclaimer}
        </div>
      </Card>

      {/* Industry-Specific KPI Comparison Table */}
      {kpiRows.length > 0 && (
        <Card
          eyebrow="Industry KPI benchmarking"
          title={`${domainData.domain_display_name} KPI Head-to-Head`}
          subtitle="Evaluates domain-specific efficiency, unit economics, and cost control."
          bodyClassName="p-0"
        >
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="bg-bg-soft/70 border-b border-line text-ink-faint">
                <tr className="text-left">
                  <th className="px-5 py-2.5 font-medium">Domain KPI</th>
                  <th className="px-5 py-2.5 font-medium text-right">{primaryName}</th>
                  <th className="px-5 py-2.5 font-medium text-right">
                    {hasMultiPeers ? "Peer Avg" : competitorName}
                  </th>
                  {marketName && (
                    <th className="px-5 py-2.5 font-medium text-right">{marketName}</th>
                  )}
                  <th className="px-5 py-2.5 font-medium text-right">Gap %</th>
                  <th className="px-5 py-2.5 font-medium">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {kpiRows.map((r) => {
                  const refVal = hasMultiPeers ? r.peer_average : r.competitor_value;
                  return (
                    <tr key={r.metric_id} className="hover:bg-bg-soft/50 transition-colors">
                      <td className="px-5 py-2.5 font-medium text-ink">{r.display_name}</td>
                      <td className="px-5 py-2.5 text-right font-mono tabular-nums text-ink font-semibold">
                        {fmtCell(r.primary_value, r.unit)}
                      </td>
                      <td className="px-5 py-2.5 text-right font-mono tabular-nums text-ink-muted">
                        {fmtCell(refVal, r.unit)}
                      </td>
                      {marketName && (
                        <td className="px-5 py-2.5 text-right font-mono tabular-nums text-ink-faint">
                          {fmtCell(r.market_value, r.unit)}
                        </td>
                      )}
                      <td
                        className={clsx(
                          "px-5 py-2.5 text-right font-mono tabular-nums font-semibold",
                          r.status === "ahead"
                            ? "text-good"
                            : r.status === "behind"
                              ? "text-bad"
                              : "text-ink-muted",
                        )}
                      >
                        {r.percentage_gap != null
                          ? `${r.percentage_gap >= 0 ? "+" : ""}${r.percentage_gap.toFixed(1)}%`
                          : "—"}
                      </td>
                      <td className="px-5 py-2.5">
                        <span
                          className={clsx(
                            "chip text-[10px]",
                            r.status === "ahead"
                              ? "text-good border-good/40 bg-good-soft"
                              : r.status === "behind"
                                ? "text-bad border-bad/40 bg-bad-soft"
                                : "text-ink-muted",
                          )}
                        >
                          {r.status === "ahead"
                            ? "Ahead"
                            : r.status === "behind"
                              ? "Behind"
                              : r.status === "level"
                                ? "Parity"
                                : "N/A"}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* Domain Performance Gap Breakdown & Competitive Advantages */}
      {(domainData.performance_gaps || domainData.competitive_advantage_details) && (
        <Card
          eyebrow="Performance gap diagnostics"
          title={`${domainData.domain_display_name} Strengths, Weaknesses & Advantages`}
          subtitle="Scoped strictly to the uploaded primary and competitor dataset(s)."
        >
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
            <div className="rounded-xl border border-good/30 bg-good-soft/30 p-3.5 space-y-1.5">
              <div className="label text-good">Strong Financial Areas (Uploaded Scope)</div>
              <ul className="space-y-1 text-ink-muted">
                {(domainData.competitive_advantages.length > 0
                  ? domainData.competitive_advantages
                  : ["No ahead advantage metrics identified against uploaded competitor."]).map(
                  (item, idx) => (
                    <li key={idx}>+ {item}</li>
                  ),
                )}
              </ul>
            </div>
            <div className="rounded-xl border border-bad/30 bg-bad-soft/30 p-3.5 space-y-1.5">
              <div className="label text-bad">Identified Performance Gaps</div>
              <ul className="space-y-1 text-ink-muted">
                {(domainData.areas_requiring_improvement.length > 0
                  ? domainData.areas_requiring_improvement
                  : ["No trailing areas flagged across comparable domain KPIs."]).map(
                  (item, idx) => (
                    <li key={idx}>− {item}</li>
                  ),
                )}
              </ul>
            </div>
          </div>
          {domainData.performance_gaps &&
            (domainData.performance_gaps.cost_inefficiencies.length > 0 ||
              domainData.performance_gaps.profitability_gaps.length > 0 ||
              domainData.performance_gaps.operational_weaknesses.length > 0) && (
              <div className="mt-4 grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
                {domainData.performance_gaps.cost_inefficiencies.length > 0 && (
                  <div className="rounded-lg border border-line bg-bg-soft p-3 space-y-1">
                    <div className="font-semibold text-ink">Cost Inefficiencies</div>
                    {domainData.performance_gaps.cost_inefficiencies.map((c, i) => (
                      <div key={i} className="text-[11px] text-ink-muted">· {c}</div>
                    ))}
                  </div>
                )}
                {domainData.performance_gaps.profitability_gaps.length > 0 && (
                  <div className="rounded-lg border border-line bg-bg-soft p-3 space-y-1">
                    <div className="font-semibold text-ink">Profitability Gaps</div>
                    {domainData.performance_gaps.profitability_gaps.map((c, i) => (
                      <div key={i} className="text-[11px] text-ink-muted">· {c}</div>
                    ))}
                  </div>
                )}
                {domainData.performance_gaps.operational_weaknesses.length > 0 && (
                  <div className="rounded-lg border border-line bg-bg-soft p-3 space-y-1">
                    <div className="font-semibold text-ink">Operational Weaknesses</div>
                    {domainData.performance_gaps.operational_weaknesses.map((c, i) => (
                      <div key={i} className="text-[11px] text-ink-muted">· {c}</div>
                    ))}
                  </div>
                )}
              </div>
            )}
        </Card>
      )}

      {/* Key Industry Questions Answered */}
      {domainData.key_questions_answered.length > 0 && (
        <Card
          eyebrow="Competitive diagnostics"
          title={`Key ${domainData.domain_display_name} Benchmarking Questions`}
          subtitle="Direct answers backed by your uploaded datasets."
        >
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {domainData.key_questions_answered.map((qa, idx) => (
              <div key={idx} className="rounded-xl border border-line bg-bg-soft p-3.5 space-y-1.5">
                <div className="text-xs font-semibold text-ink">{qa.question}</div>
                <p className="text-xs text-ink-muted leading-relaxed">{qa.answer}</p>
              </div>
            ))}
          </div>
        </Card>
      )}

      {/* Gap-Linked Strategic Action Plan */}
      {(plan.high_priority.length > 0 ||
        plan.medium_priority.length > 0 ||
        plan.long_term_strategic.length > 0) && (
        <Card
          eyebrow="Strategic action plan"
          title="Gap-Linked Improvement Roadmap"
          subtitle="Every recommendation is tied directly to an identified performance gap."
        >
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <ActionTier
              title="High Priority"
              tone="bad"
              items={plan.high_priority}
            />
            <ActionTier
              title="Medium Priority"
              tone="warn"
              items={plan.medium_priority}
            />
            <ActionTier
              title="Long-Term Strategic"
              tone="info"
              items={plan.long_term_strategic}
            />
          </div>
        </Card>
      )}

      {/* 9-Section Structured Benchmarking Briefing */}
      {domainData.analyst_report && (
        <Card
          eyebrow="Structured analyst briefing"
          title="9-Section Competitor Benchmarking Report"
          subtitle={`Tailored to ${domainData.domain_display_name} competitive evaluation.`}
        >
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {domainData.analyst_report.sections.map((sec) => (
              <div key={sec.key} className="rounded-xl border border-line bg-bg-soft/60 p-4 space-y-2">
                <div className="text-xs font-mono text-brand">
                  {String(sec.number).padStart(2, "0")} · {sec.title}
                </div>
                <p className="text-xs text-ink leading-relaxed">{sec.summary}</p>
                {sec.bullets.length > 0 && (
                  <ul className="space-y-1 text-[11px] text-ink-muted">
                    {sec.bullets.map((b, idx) => (
                      <li key={idx}>• {b}</li>
                    ))}
                  </ul>
                )}
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}

function ActionTier({
  title,
  tone,
  items,
}: {
  title: string;
  tone: "bad" | "warn" | "info";
  items: ActionPlanItem[];
}) {
  const borderCls =
    tone === "bad"
      ? "border-t-2 border-t-bad"
      : tone === "warn"
        ? "border-t-2 border-t-warn"
        : "border-t-2 border-t-info";
  const textCls =
    tone === "bad" ? "text-bad" : tone === "warn" ? "text-warn" : "text-info";

  return (
    <div className={clsx("rounded-xl border border-line bg-bg-soft p-4 space-y-3", borderCls)}>
      <div className="flex items-center justify-between">
        <span className={clsx("text-xs font-display font-semibold", textCls)}>{title}</span>
        <span className="font-mono text-[11px] text-ink-faint">{items.length}</span>
      </div>
      {items.length === 0 ? (
        <p className="text-xs text-ink-faint">No items in this tier.</p>
      ) : (
        <div className="space-y-2.5">
          {items.map((it, idx) => (
            <div key={idx} className="rounded-lg border border-line bg-bg-card p-3 space-y-1">
              <div className="text-xs font-semibold text-ink">
                {it.title || it.linked_gap_metric}
              </div>
              {it.linked_gap_detail ? (
                <div className="text-[10px] font-mono text-ink-faint">
                  {it.linked_gap_detail}
                </div>
              ) : it.percentage_gap != null ? (
                <div className="text-[10px] font-mono text-ink-faint">
                  Gap: {it.percentage_gap >= 0 ? "+" : ""}
                  {it.percentage_gap.toFixed(1)}%
                </div>
              ) : null}
              <p className="text-[11px] text-ink-muted leading-relaxed">{it.action}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
