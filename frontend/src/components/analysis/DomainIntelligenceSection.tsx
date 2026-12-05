import { useState } from "react";
import clsx from "clsx";
import { Card } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { api, ApiError } from "@/lib/api";
import { fmtCompactCurrency, fmtDecimal } from "@/lib/format";
import type {
  DomainAnalysisPayload,
  InvestmentEvaluation,
  MetricEvidenceItem,
  ScenarioOutcome,
} from "@/lib/types";

const STATUS_BADGE: Record<string, string> = {
  reported: "text-good border-good/40 bg-good-soft",
  calculated: "text-brand border-brand-muted/60 bg-brand-soft",
  estimated: "text-warn border-warn/40 bg-warn-soft",
  scenario: "text-info border-info/40 bg-info-soft",
  unavailable: "text-ink-faint border-line bg-bg-hover",
};

const DECISION_STYLE: Record<string, string> = {
  "RECOMMEND INVESTMENT": "text-good border-good/50 bg-good-soft",
  "INVEST WITH CAUTION": "text-warn border-warn/50 bg-warn-soft",
  "POSTPONE INVESTMENT": "text-warn border-warn/50 bg-warn-soft",
  "NOT RECOMMENDED": "text-bad border-bad/50 bg-bad-soft",
};

export function DomainIntelligenceSection({
  datasetId,
  domainData,
}: {
  datasetId?: string;
  domainData: DomainAnalysisPayload;
}) {
  const [customScenario, setCustomScenario] = useState<ScenarioOutcome | null>(null);
  const [scenarioLoading, setScenarioLoading] = useState(false);
  const [scenarioError, setScenarioError] = useState<string | null>(null);

  const [constrPct, setConstrPct] = useState<number>(10);
  const [pricePct, setPricePct] = useState<number>(0);
  const [velocityPct, setVelocityPct] = useState<number>(0);
  const [interestBps, setInterestBps] = useState<number>(0);
  const [delayMonths, setDelayMonths] = useState<number>(0);
  const [extraLand, setExtraLand] = useState<number>(0);

  const [customInv, setCustomInv] = useState<InvestmentEvaluation | null>(null);
  const [invLoading, setInvLoading] = useState(false);
  const [invError, setInvError] = useState<string | null>(null);
  const [invLandCost, setInvLandCost] = useState<string>("");
  const [invConstrCost, setInvConstrCost] = useState<string>("");
  const [invExpRev, setInvExpRev] = useState<string>("");
  const [invDiscRate, setInvDiscRate] = useState<string>("12");

  const activeInv = customInv ?? domainData.investment_evaluation;
  const kpis = domainData.industry_kpis.filter((k) => k.value !== null);
  const projects = domainData.project_performance ?? [];
  const costAnalysis = domainData.cost_analysis as {
    cost_breakdown?: Array<{
      cost_id: string;
      label: string;
      amount: number;
      pct_of_revenue?: number | null;
      pct_of_total_cost?: number | null;
    }>;
    largest_cost_driver?: { label: string; amount: number; pct_of_revenue?: number | null };
    budget_variance_pct?: number | null;
    abnormal_expenditure_alerts?: Array<{ entity: string; severity: string; message: string }>;
  };
  const cashFlow = domainData.cash_flow_analysis as {
    revenue_recognition_distinction?: {
      booked_revenue?: number | null;
      collected_cash?: number | null;
      recognized_revenue?: number | null;
      uncollected_bookings?: number | null;
    };
  };

  async function runCustomScenario() {
    if (!datasetId) return;
    setScenarioLoading(true);
    setScenarioError(null);
    try {
      const res = await api.runScenario({
        dataset_id: datasetId,
        business_domain: domainData.domain,
        scenario_name: "Custom What-If Simulation",
        construction_cost_change_pct: constrPct,
        selling_price_change_pct: pricePct,
        sales_velocity_change_pct: velocityPct,
        interest_rate_delta_pct: interestBps / 100,
        delay_months: delayMonths,
        additional_land_cost: extraLand,
      });
      setCustomScenario(res);
    } catch (err) {
      setScenarioError(err instanceof ApiError ? err.message : (err as Error).message);
    } finally {
      setScenarioLoading(false);
    }
  }

  async function runCustomInvestment() {
    if (!datasetId) return;
    setInvLoading(true);
    setInvError(null);
    try {
      const land = invLandCost ? Number(invLandCost) : undefined;
      const constr = invConstrCost ? Number(invConstrCost) : undefined;
      const rev = invExpRev ? Number(invExpRev) : undefined;
      const disc = invDiscRate ? Number(invDiscRate) : undefined;
      const totalInv = (land ?? 0) + (constr ?? 0) || undefined;
      const cashSchedule =
        totalInv && rev
          ? [-totalInv, rev * 0.35, rev * 0.4, rev * 0.25]
          : undefined;

      const res = await api.evaluateInvestment({
        dataset_id: datasetId,
        business_domain: domainData.domain,
        proposed_investment: totalInv,
        proposed_land_cost: land,
        proposed_construction_cost: constr,
        expected_selling_revenue: rev,
        discount_rate_pct: disc,
        cash_flow_schedule: cashSchedule,
      });
      setCustomInv(res);
    } catch (err) {
      // Keep the previous result on screen, but say the new run failed.
      setInvError(err instanceof ApiError ? err.message : (err as Error).message || "Evaluation failed.");
    } finally {
      setInvLoading(false);
    }
  }

  return (
    <div className="space-y-6">
      {/* Domain header strip */}
      <Card
        eyebrow="Industry-specific intelligence"
        title={domainData.domain_display_name}
        subtitle={
          domainData.subcategory
            ? `Subcategory: ${domainData.subcategory.replace(/_/g, " ")} · Mapped ${Object.keys(domainData.mapping.field_to_column).length} canonical fields`
            : `Mapped ${Object.keys(domainData.mapping.field_to_column).length} canonical fields for this industry`
        }
      >
        {kpis.length > 0 ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {kpis.map((k) => (
              <EvidenceKpiCard key={k.metric_id} item={k} />
            ))}
          </div>
        ) : (
          <p className="text-xs text-ink-muted">
            No industry-specific KPIs could be calculated from the mapped columns. Check column mappings to unlock domain KPIs.
          </p>
        )}
      </Card>

      {/* Revenue Recognition & Cash Flow Distinction (Real Estate / Trading) */}
      {cashFlow?.revenue_recognition_distinction &&
        Object.values(cashFlow.revenue_recognition_distinction).some((v) => v != null) && (
          <Card
            eyebrow="Cash flow vs revenue recognition"
            title="Booked vs Collected vs Recognized Revenue"
            subtitle="Explicitly separates contracted bookings, actual cash collected, and accounting recognized revenue."
          >
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              {[
                ["Booked Revenue", cashFlow.revenue_recognition_distinction.booked_revenue],
                ["Collected Cash", cashFlow.revenue_recognition_distinction.collected_cash],
                ["Recognized Revenue", cashFlow.revenue_recognition_distinction.recognized_revenue],
                ["Uncollected Bookings", cashFlow.revenue_recognition_distinction.uncollected_bookings],
              ].map(([label, val]) => (
                <div key={String(label)} className="rounded-xl border border-line bg-bg-soft p-3.5">
                  <div className="label">{String(label)}</div>
                  <div className="mt-1 text-lg font-mono font-semibold text-ink tabular-nums">
                    {typeof val === "number" ? fmtCompactCurrency(val) : "Unavailable"}
                  </div>
                </div>
              ))}
            </div>
          </Card>
        )}

      {/* Cost Breakdown & Abnormal Expenditure */}
      {(costAnalysis?.cost_breakdown?.length ?? 0) > 0 && (
        <Card
          eyebrow="Cost intelligence"
          title="Cost structure & expenditure alerts"
          subtitle={
            costAnalysis.largest_cost_driver
              ? `Largest cost driver: ${costAnalysis.largest_cost_driver.label} (${fmtCompactCurrency(costAnalysis.largest_cost_driver.amount)})`
              : "Breakdown of direct and indirect project expenses."
          }
        >
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-line text-ink-faint uppercase tracking-wider">
                <tr>
                  <th className="py-2 pr-3">Cost Category</th>
                  <th className="py-2 px-3 text-right">Amount</th>
                  <th className="py-2 px-3 text-right">% of Revenue</th>
                  <th className="py-2 pl-3 text-right">% of Total Cost</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {costAnalysis.cost_breakdown!.map((c) => (
                  <tr key={c.cost_id}>
                    <td className="py-2 pr-3 text-ink font-medium">{c.label}</td>
                    <td className="py-2 px-3 text-right font-mono tabular-nums">
                      {fmtCompactCurrency(c.amount)}
                    </td>
                    <td className="py-2 px-3 text-right font-mono tabular-nums text-ink-muted">
                      {c.pct_of_revenue != null ? `${c.pct_of_revenue.toFixed(1)}%` : "—"}
                    </td>
                    <td className="py-2 pl-3 text-right font-mono tabular-nums text-ink-muted">
                      {c.pct_of_total_cost != null ? `${c.pct_of_total_cost.toFixed(1)}%` : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {(costAnalysis.abnormal_expenditure_alerts?.length ?? 0) > 0 && (
            <div className="mt-4 space-y-1.5 rounded-lg border border-warn/40 bg-warn-soft/50 p-3 text-xs text-warn">
              {costAnalysis.abnormal_expenditure_alerts!.map((a, idx) => (
                <div key={idx}>⚠ {a.message}</div>
              ))}
            </div>
          )}
        </Card>
      )}

      {/* Project / Segment Performance Table */}
      {projects.length > 0 && (
        <Card
          eyebrow="Granular performance"
          title="Project / Segment Performance Comparison"
          subtitle="Independent profitability, budget variance, inventory absorption, and health classification."
        >
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-line text-ink-faint uppercase tracking-wider">
                <tr>
                  <th className="py-2 pr-3">Entity</th>
                  <th className="py-2 px-2 text-right">Revenue</th>
                  <th className="py-2 px-2 text-right">Actual Cost</th>
                  <th className="py-2 px-2 text-right">Budget Var %</th>
                  <th className="py-2 px-2 text-right">Net Profit</th>
                  <th className="py-2 px-2 text-right">Net Margin</th>
                  <th className="py-2 px-2 text-right">Units (Sold/Rem)</th>
                  <th className="py-2 pl-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {projects.map((p, idx) => (
                  <tr key={idx}>
                    <td className="py-2 pr-3 font-medium text-ink">
                      {String(p.entity_name ?? "—")}
                    </td>
                    <td className="py-2 px-2 text-right font-mono tabular-nums">
                      {typeof p.revenue === "number" ? fmtCompactCurrency(p.revenue) : "—"}
                    </td>
                    <td className="py-2 px-2 text-right font-mono tabular-nums">
                      {typeof p.actual_expenditure === "number"
                        ? fmtCompactCurrency(p.actual_expenditure)
                        : "—"}
                    </td>
                    <td className="py-2 px-2 text-right font-mono tabular-nums">
                      {typeof p.budget_variance_pct === "number"
                        ? `${p.budget_variance_pct >= 0 ? "+" : ""}${p.budget_variance_pct.toFixed(1)}%`
                        : "—"}
                    </td>
                    <td className="py-2 px-2 text-right font-mono tabular-nums">
                      {typeof p.net_profit === "number" ? fmtCompactCurrency(p.net_profit) : "—"}
                    </td>
                    <td className="py-2 px-2 text-right font-mono tabular-nums">
                      {typeof p.net_margin_pct === "number"
                        ? `${p.net_margin_pct.toFixed(1)}%`
                        : "—"}
                    </td>
                    <td className="py-2 px-2 text-right font-mono tabular-nums">
                      {typeof p.units_sold === "number" || typeof p.units_remaining === "number"
                        ? `${p.units_sold ?? "—"} / ${p.units_remaining ?? "—"}`
                        : "—"}
                    </td>
                    <td className="py-2 pl-2">
                      <div className="flex flex-wrap gap-1">
                        {((p.status_flags as string[]) ?? []).map((f) => (
                          <span key={f} className="chip text-[10px]">
                            {f.replace(/_/g, " ")}
                          </span>
                        ))}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* Investment Decision Evaluation */}
      {activeInv && (
        <Card
          eyebrow="Capital allocation & investment decision"
          title="Investment Decision Evaluation"
          subtitle="Evaluates profitability, liquidity, debt, cost overruns, ROI, and NPV/IRR (never revenue alone)."
        >
          <div className="flex flex-wrap items-center gap-3 mb-4">
            <span
              className={clsx(
                "inline-flex items-center rounded-lg border px-3 py-1.5 text-xs font-bold tracking-wider uppercase",
                DECISION_STYLE[activeInv.decision] ?? "text-ink border-line bg-bg-soft",
              )}
            >
              {activeInv.decision}
            </span>
            <span className="text-xs font-mono text-ink-muted">
              Confidence: {activeInv.confidence.toUpperCase()}
            </span>
            {activeInv.npv != null && (
              <span className="chip font-mono text-[11px]">
                NPV: {fmtCompactCurrency(activeInv.npv)}
              </span>
            )}
            {activeInv.irr_pct != null && (
              <span className="chip font-mono text-[11px]">
                IRR: {activeInv.irr_pct.toFixed(2)}%
              </span>
            )}
          </div>

          <p className="text-sm text-ink leading-relaxed">{activeInv.financial_justification}</p>

          <div className="mt-4 grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
            <div className="rounded-xl border border-line bg-bg-soft p-3.5 space-y-1.5">
              <div className="label">Major Risks &amp; Conditions</div>
              <ul className="space-y-1 text-ink-muted">
                {activeInv.major_risks.map((r, i) => (
                  <li key={i}>· {r}</li>
                ))}
              </ul>
            </div>
            <div className="rounded-xl border border-line bg-bg-soft p-3.5 space-y-1.5">
              <div className="label">Missing Data / Conditions to Change</div>
              <ul className="space-y-1 text-ink-muted">
                {activeInv.missing_information.map((m, i) => (
                  <li key={i}>· Missing: {m}</li>
                ))}
                {activeInv.conditions_to_change.map((c, i) => (
                  <li key={`c-${i}`} className="text-brand">→ {c}</li>
                ))}
              </ul>
            </div>
          </div>

          {datasetId && (
            <div className="mt-5 pt-4 border-t border-line">
              <div className="text-xs font-medium text-ink mb-2">
                Test a Proposed New Project / Land Acquisition
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5 items-end">
                <label className="flex flex-col gap-1">
                  <span className="text-[10px] text-ink-faint">Land Cost</span>
                  <input
                    type="number"
                    className="input text-xs"
                    placeholder="e.g. 5000000"
                    value={invLandCost}
                    onChange={(e) => setInvLandCost(e.target.value)}
                  />
                </label>
                <label className="flex flex-col gap-1">
                  <span className="text-[10px] text-ink-faint">Construction Cost</span>
                  <input
                    type="number"
                    className="input text-xs"
                    placeholder="e.g. 12000000"
                    value={invConstrCost}
                    onChange={(e) => setInvConstrCost(e.target.value)}
                  />
                </label>
                <label className="flex flex-col gap-1">
                  <span className="text-[10px] text-ink-faint">Expected Revenue</span>
                  <input
                    type="number"
                    className="input text-xs"
                    placeholder="e.g. 24000000"
                    value={invExpRev}
                    onChange={(e) => setInvExpRev(e.target.value)}
                  />
                </label>
                <label className="flex flex-col gap-1">
                  <span className="text-[10px] text-ink-faint">Discount Rate (%)</span>
                  <input
                    type="number"
                    className="input text-xs"
                    value={invDiscRate}
                    onChange={(e) => setInvDiscRate(e.target.value)}
                  />
                </label>
                <Button size="sm" variant="primary" loading={invLoading} onClick={runCustomInvestment}>
                  {invError ? "Try again" : "Evaluate Investment"}
                </Button>
                {invError && (
                  <span className="text-xs text-bad" role="alert">
                    Couldn't evaluate the investment: {invError}
                  </span>
                )}
              </div>
            </div>
          )}
        </Card>
      )}

      {/* What-If Scenario Analysis */}
      <Card
        eyebrow="Scenario & sensitivity simulator"
        title="What-If Stress Testing"
        subtitle="Hypothetical scenario outcomes are explicitly labeled SCENARIO and never presented as guaranteed forecasts."
      >
        {domainData.scenarios.length > 0 && (
          <div className="overflow-x-auto mb-5">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-line text-ink-faint uppercase tracking-wider">
                <tr>
                  <th className="py-2 pr-3">Scenario</th>
                  <th className="py-2 px-2 text-right">Projected Revenue</th>
                  <th className="py-2 px-2 text-right">Projected Cost</th>
                  <th className="py-2 px-2 text-right">Net Profit</th>
                  <th className="py-2 px-2 text-right">Margin</th>
                  <th className="py-2 pl-2 text-right">ROI</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {(customScenario ? [customScenario, ...domainData.scenarios] : domainData.scenarios).map(
                  (sc, i) => (
                    <tr key={i} className={i === 0 && customScenario ? "bg-info-soft/20" : undefined}>
                      <td className="py-2 pr-3">
                        <span className="font-medium text-ink">{sc.scenario_name}</span>
                        <span className="ml-2 text-[9px] uppercase px-1.5 py-0.5 rounded border border-info/40 bg-info-soft text-info">
                          SCENARIO
                        </span>
                      </td>
                      <td className="py-2 px-2 text-right font-mono tabular-nums">
                        {sc.projected.expected_revenue != null
                          ? fmtCompactCurrency(sc.projected.expected_revenue)
                          : "—"}
                      </td>
                      <td className="py-2 px-2 text-right font-mono tabular-nums">
                        {sc.projected.total_expenditure != null
                          ? fmtCompactCurrency(sc.projected.total_expenditure)
                          : "—"}
                      </td>
                      <td className="py-2 px-2 text-right font-mono tabular-nums">
                        {sc.projected.net_profit != null
                          ? fmtCompactCurrency(sc.projected.net_profit)
                          : "—"}
                      </td>
                      <td className="py-2 px-2 text-right font-mono tabular-nums">
                        {sc.projected.profit_margin_pct != null
                          ? `${sc.projected.profit_margin_pct.toFixed(2)}%`
                          : "—"}
                      </td>
                      <td className="py-2 pl-2 text-right font-mono tabular-nums">
                        {sc.projected.roi_pct != null ? `${sc.projected.roi_pct.toFixed(2)}%` : "—"}
                      </td>
                    </tr>
                  ),
                )}
              </tbody>
            </table>
          </div>
        )}

        {datasetId && (
          <div className="pt-4 border-t border-line space-y-3">
            <div className="text-xs font-medium text-ink">Run Custom What-If Scenario</div>
            <div className="grid grid-cols-2 sm:grid-cols-6 gap-2.5 items-end">
              <label className="flex flex-col gap-1">
                <span className="text-[10px] text-ink-faint">Cost Change (%)</span>
                <input type="number" className="input text-xs" value={constrPct} onChange={(e) => setConstrPct(Number(e.target.value))} />
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-[10px] text-ink-faint">Price Change (%)</span>
                <input type="number" className="input text-xs" value={pricePct} onChange={(e) => setPricePct(Number(e.target.value))} />
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-[10px] text-ink-faint">Velocity (%)</span>
                <input type="number" className="input text-xs" value={velocityPct} onChange={(e) => setVelocityPct(Number(e.target.value))} />
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-[10px] text-ink-faint">Rate + (bps)</span>
                <input type="number" className="input text-xs" value={interestBps} onChange={(e) => setInterestBps(Number(e.target.value))} />
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-[10px] text-ink-faint">Delay (months)</span>
                <input type="number" className="input text-xs" value={delayMonths} onChange={(e) => setDelayMonths(Number(e.target.value))} />
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-[10px] text-ink-faint">Extra Land Cost</span>
                <input type="number" className="input text-xs" value={extraLand} onChange={(e) => setExtraLand(Number(e.target.value))} />
              </label>
            </div>
            <div className="flex items-center gap-3">
              <Button size="sm" variant="primary" loading={scenarioLoading} onClick={runCustomScenario}>
                Simulate Scenario
              </Button>
              {scenarioError && <span className="text-xs text-bad">{scenarioError}</span>}
            </div>
          </div>
        )}
      </Card>

      {/* 10-Section Financial Analyst Report */}
      {domainData.analyst_report && (
        <Card
          eyebrow="Structured analyst briefing"
          title="10-Section Domain Financial Analysis"
          subtitle="Evidence-grounded analysis tailored to your selected business industry."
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

function EvidenceKpiCard({ item }: { item: MetricEvidenceItem }) {
  return (
    <div className="rounded-xl border border-line bg-bg-soft p-3.5 flex flex-col justify-between">
      <div className="flex items-start justify-between gap-2">
        <span className="text-[11px] text-ink-muted font-medium">{item.metric_name}</span>
        <span
          className={clsx(
            "text-[9px] uppercase font-mono px-1.5 py-0.5 rounded border",
            STATUS_BADGE[item.status] ?? STATUS_BADGE.calculated,
          )}
        >
          {item.status_label}
        </span>
      </div>
      <div className="mt-2 text-lg font-mono font-semibold text-ink tabular-nums">
        {item.unit === "currency" && item.value != null
          ? fmtCompactCurrency(item.value)
          : item.unit === "percent" && item.value != null
            ? `${fmtDecimal(item.value, 2)}%`
            : item.display_value}
      </div>
      <div className="mt-1.5 text-[10px] text-ink-faint truncate" title={item.formula}>
        {item.formula}
      </div>
    </div>
  );
}
