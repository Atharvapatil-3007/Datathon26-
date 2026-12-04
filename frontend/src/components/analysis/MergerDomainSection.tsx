import clsx from "clsx";
import { Card } from "@/components/ui/Card";
import { fmtCompactCurrency, fmtDecimal } from "@/lib/format";
import type {
  MergerDomainAnalysisPayload,
  MergerDomainComparisonRow,
} from "@/lib/types";

const REC_STYLE: Record<string, string> = {
  "STRONG MERGER POTENTIAL": "text-good border-good/50 bg-good-soft",
  "MERGER WITH CAUTION": "text-warn border-warn/50 bg-warn-soft",
  "PARTNERSHIP PREFERRED": "text-info border-info/50 bg-info-soft",
  "NOT RECOMMENDED": "text-bad border-bad/50 bg-bad-soft",
  "INSUFFICIENT DATA": "text-ink-muted border-line bg-bg-soft",
};

function fmtCell(val: number | null, unit: string): string {
  if (val === null || val === undefined || !Number.isFinite(val)) return "Unavailable";
  if (unit === "percent") return `${fmtDecimal(val, 2)}%`;
  if (unit === "ratio") return `${fmtDecimal(val, 2)}x`;
  if (unit === "count") return val.toLocaleString();
  if (unit === "days") return `${val.toFixed(0)} days`;
  return fmtCompactCurrency(val);
}

export function MergerDomainSection({
  domainData,
  primaryName,
  secondaryName,
}: {
  domainData: MergerDomainAnalysisPayload;
  primaryName: string;
  secondaryName: string;
}) {
  const rec = domainData.merger_recommendation;
  const rowsAll = domainData.comparison_rows ?? domainData.domain_kpi_comparisons ?? [];
  const finRows = rowsAll.filter((r) => r.category !== "domain_kpi");
  const kpiRows = rowsAll.filter((r) => r.category === "domain_kpi");
  const profileA = domainData.company_a_profile ?? domainData.primary_profile;
  const profileB = domainData.company_b_profile ?? domainData.secondary_profile;
  const feasibility = rec.financial_feasibility;

  return (
    <div className="space-y-6">
      {/* Domain Header + 5-Tier Merger Recommendation */}
      <Card
        eyebrow="Industry-aware M&A evaluation"
        title={`${domainData.domain_display_name} — Merger & Partnership Verdict`}
        subtitle={
          domainData.subcategory
            ? `Subcategory: ${domainData.subcategory.replace(/_/g, " ")} · Deal type: ${domainData.deal_type}`
            : `Evaluates both companies using identical ${domainData.domain_display_name} rules (never revenue/profit alone).`
        }
      >
        <div className="flex flex-wrap items-center gap-3 mb-4">
          <span
            className={clsx(
              "inline-flex items-center rounded-lg border px-3 py-1.5 text-xs font-bold tracking-wider uppercase",
              REC_STYLE[rec.recommendation] ?? "text-ink border-line bg-bg-soft",
            )}
          >
            {rec.recommendation}
          </span>
          <span className="text-xs font-mono text-ink-muted">
            Confidence: {rec.confidence.toUpperCase()}
          </span>
          <span className="chip text-[11px] font-mono">
            {rec.material_synergy_count} material synergy(s)
          </span>
          <span className="chip text-[11px] font-mono">
            {rec.high_risk_count} high-severity risk(s)
          </span>
          {feasibility?.solvency_status && (
            <span className="chip text-[11px] font-mono">
              Solvency: {feasibility.solvency_status.replace(/_/g, " ").toUpperCase()}
            </span>
          )}
        </div>

        <p className="text-sm text-ink leading-relaxed">{rec.rationale}</p>

        {feasibility && (
          <div className="mt-4 grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div className="rounded-lg border border-line bg-bg-soft px-3 py-2">
              <div className="text-[10px] text-ink-faint uppercase">Combined Net Margin</div>
              <div className="font-mono font-semibold text-ink mt-0.5">
                {fmtCell(feasibility.combined_net_margin_pct, "percent")}
              </div>
            </div>
            <div className="rounded-lg border border-line bg-bg-soft px-3 py-2">
              <div className="text-[10px] text-ink-faint uppercase">Combined Debt / Equity</div>
              <div className="font-mono font-semibold text-ink mt-0.5">
                {fmtCell(feasibility.combined_debt_to_equity, "ratio")}
              </div>
            </div>
            <div className="rounded-lg border border-line bg-bg-soft px-3 py-2">
              <div className="text-[10px] text-ink-faint uppercase">Combined ROI</div>
              <div className="font-mono font-semibold text-ink mt-0.5">
                {fmtCell(feasibility.combined_roi_pct, "percent")}
              </div>
            </div>
            <div className="rounded-lg border border-line bg-bg-soft px-3 py-2">
              <div className="text-[10px] text-ink-faint uppercase">Combined Op. Cash Flow</div>
              <div className="font-mono font-semibold text-ink mt-0.5">
                {fmtCell(feasibility.combined_operating_cash_flow ?? null, "currency")}
              </div>
            </div>
          </div>
        )}

        {(profileA || profileB) && (
          <div className="mt-4 grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
            {[
              { title: primaryName, p: profileA },
              { title: secondaryName, p: profileB },
            ].map(({ title, p }) =>
              p ? (
                <div key={title} className="rounded-xl border border-line bg-bg-soft/70 p-3 space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-ink truncate">{title}</span>
                    <span className="font-mono text-[11px] text-brand">
                      Health {p.health_score !== null ? `${p.health_score.toFixed(0)}/100` : "N/A"} · Risk {p.risk_level ?? "N/A"}
                    </span>
                  </div>
                  <div className="text-[11px] text-ink-muted font-mono">
                    Rev {fmtCell(p.revenue, "currency")} · Net Margin {fmtCell(p.net_margin_pct, "percent")} · Cash Flow {fmtCell(p.operating_cash_flow, "currency")}
                  </div>
                </div>
              ) : null,
            )}
          </div>
        )}

        <div className="mt-4 grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
          <div className="rounded-xl border border-line bg-bg-soft p-3.5 space-y-1.5">
            <div className="label">Conditions &amp; Structural Guidance</div>
            <ul className="space-y-1 text-ink-muted">
              {(rec.conditions.length > 0
                ? rec.conditions
                : ["Proceed with standard legal, tax, and operational due diligence."]).map(
                (c, i) => (
                  <li key={i}>→ {c}</li>
                ),
              )}
            </ul>
          </div>
          <div className="rounded-xl border border-line bg-bg-soft p-3.5 space-y-1.5">
            <div className="label">Data Completeness &amp; Missing Evidence</div>
            <ul className="space-y-1 text-ink-muted">
              {(rec.missing_data.length > 0
                ? rec.missing_data
                : ["Core P&L and balance-sheet indicators available for both entities."]).map(
                (m, i) => (
                  <li key={i}>· {m}</li>
                ),
              )}
            </ul>
          </div>
        </div>
      </Card>

      {/* Domain-Specific KPI Comparison Table */}
      {kpiRows.length > 0 && (
        <ComparisonMatrixCard
          eyebrow="Industry KPI comparison"
          title={`${domainData.domain_display_name} KPIs (${primaryName} vs ${secondaryName})`}
          subtitle="Identical domain calculation rules applied to both datasets. Non-additive ratios are recalculated from combined bases."
          rows={kpiRows}
          primaryName={primaryName}
          secondaryName={secondaryName}
        />
      )}

      {finRows.length > 0 && (
        <ComparisonMatrixCard
          eyebrow="Domain financial comparison"
          title="Core Financial & Liquidity Comparison"
          subtitle="Revenue, margins, cash flow, debt, and ROI across both companies."
          rows={finRows}
          primaryName={primaryName}
          secondaryName={secondaryName}
        />
      )}

      {/* Key Industry Questions Answered */}
      {domainData.key_questions_answered.length > 0 && (
        <Card
          eyebrow="Strategic M&A questions"
          title={`Key ${domainData.domain_display_name} Merger Questions`}
          subtitle="Evidence-backed answers to core industry consolidation questions."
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

      {/* 9-Section Structured Merger Analyst Briefing */}
      {domainData.analyst_report && (
        <Card
          eyebrow="Structured M&A briefing"
          title="9-Section Merger Intelligence Report"
          subtitle={`Tailored to ${domainData.domain_display_name} deal evaluation.`}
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

function ComparisonMatrixCard({
  eyebrow,
  title,
  subtitle,
  rows,
  primaryName,
  secondaryName,
}: {
  eyebrow: string;
  title: string;
  subtitle: string;
  rows: MergerDomainComparisonRow[];
  primaryName: string;
  secondaryName: string;
}) {
  return (
    <Card eyebrow={eyebrow} title={title} subtitle={subtitle} bodyClassName="p-0">
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead className="bg-bg-soft/70 border-b border-line text-ink-faint">
            <tr className="text-left">
              <th className="px-5 py-2.5 font-medium">Metric</th>
              <th className="px-5 py-2.5 font-medium text-right">{primaryName}</th>
              <th className="px-5 py-2.5 font-medium text-right">{secondaryName}</th>
              <th className="px-5 py-2.5 font-medium text-right">Combined</th>
              <th className="px-5 py-2.5 font-medium">Stronger</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {rows.map((r) => (
              <tr key={r.metric_id} className="hover:bg-bg-soft/50 transition-colors">
                <td className="px-5 py-2.5 font-medium text-ink">{r.display_name}</td>
                <td className="px-5 py-2.5 text-right font-mono tabular-nums text-ink-muted">
                  {fmtCell(r.primary_value, r.unit)}
                </td>
                <td className="px-5 py-2.5 text-right font-mono tabular-nums text-ink-muted">
                  {fmtCell(r.secondary_value, r.unit)}
                </td>
                <td className="px-5 py-2.5 text-right font-mono tabular-nums text-ink font-semibold">
                  {r.combined_value !== null ? fmtCell(r.combined_value, r.unit) : "—"}
                </td>
                <td className="px-5 py-2.5">
                  <span className="chip text-[10px]">
                    {r.winner === "primary"
                      ? primaryName
                      : r.winner === "secondary"
                        ? secondaryName
                        : r.winner === "tie"
                          ? "Parity"
                          : "N/A"}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
