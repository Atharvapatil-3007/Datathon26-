"""Solution planner: turns each weakness / risk into concrete, compared fixes.

For every weakness and risk in an analysis result the planner:

1. **Classifies** it (margin, liquidity, cash burn, leverage, revenue decline,
   collections, ...) and assigns a severity (weaknesses arrive as plain text).
2. **Explains** it in plain language: what it means, why it matters, common
   causes and what happens if nothing changes, against a healthy benchmark.
3. **Proposes 3 solution options** and **simulates** each one on the
   business's own figures (annualised P&L, cash and balance-sheet ratios):
   projected profit, margin, cash and the issue's key KPI, a 12-month payback
   timeline, and scores for impact, speed, ease and safety.
4. **Recommends** the best option (weighted by severity) and a combined plan.

Everything is deterministic and works without the AI agents. All projections
are labelled scenarios built on stated assumptions, not forecasts.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

DISCLAIMER = (
    "Scenario estimates based on your reported figures and the stated assumptions — "
    "not a forecast or guarantee. Use them to compare options, then validate the numbers before acting."
)

_SCORE = {"low": 85, "medium": 60, "high": 35}
_SEVERITY_RANK = {"high": 0, "medium": 1, "low": 2}
_SURVIVAL_CATEGORIES = ("runway", "solvency")


# ---------------------------------------------------------------------------
# Baseline figures
# ---------------------------------------------------------------------------
@dataclass
class Baseline:
    months: Optional[int]
    revenue: float
    net_profit: float
    var_cost: float
    fixed_cost: float
    interest: float
    ebit: Optional[float]
    ocf: Optional[float]
    fcf: Optional[float]
    capex: float
    current_assets: Optional[float]
    current_liabilities: Optional[float]
    debt: Optional[float]
    equity: Optional[float]
    has_cogs: bool
    cash: Optional[float] = None
    monthly_burn: Optional[float] = None  # > 0 = burning cash each month
    liabilities: Optional[float] = None
    has_receivables: bool = False
    has_inventory: bool = False
    notes: List[str] = field(default_factory=list)

    @property
    def basis(self) -> str:
        return "per year" if self.months else "for the analysed period"

    @property
    def net_margin(self) -> Optional[float]:
        return self.net_profit / self.revenue * 100 if self.revenue > 0 else None

    @property
    def current_ratio(self) -> Optional[float]:
        if self.current_assets is None or not self.current_liabilities:
            return None
        return self.current_assets / self.current_liabilities

    @property
    def leverage_debt(self) -> Optional[float]:
        """Debt, or total liabilities when no separate debt figure is reported."""
        return self.debt if self.debt is not None else self.liabilities

    @property
    def debt_to_equity(self) -> Optional[float]:
        if self.leverage_debt is None or not self.equity or self.equity <= 0:
            return None
        return self.leverage_debt / self.equity

    @property
    def interest_coverage(self) -> Optional[float]:
        if self.ebit is None or self.interest <= 0:
            return None
        return self.ebit / self.interest

    @property
    def runway_months(self) -> Optional[float]:
        return _runway(self.cash, self.monthly_burn)

    @property
    def equity_12m(self) -> Optional[float]:
        """Equity a year from now if nothing changes (losses reduce it)."""
        if self.equity is None:
            return None
        return self.equity + (self.net_profit if self.months else 0.0)


#: Runway reported when the business stops burning cash.
RUNWAY_CAP_MONTHS = 60.0


def _runway(cash: Optional[float], burn: Optional[float]) -> Optional[float]:
    if cash is None or burn is None:
        return None
    if burn <= 0:
        return RUNWAY_CAP_MONTHS
    return min(RUNWAY_CAP_MONTHS, max(cash, 0.0) / burn)


def _num(v: Any) -> Optional[float]:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) or math.isinf(f) else f


def _months(start: Any, end: Any) -> Optional[int]:
    try:
        s = datetime.fromisoformat(str(start)[:19])
        e = datetime.fromisoformat(str(end)[:19])
    except (TypeError, ValueError):
        return None
    m = (e.year - s.year) * 12 + (e.month - s.month) + 1
    return m if m >= 1 else None


def _metric_values(analysis: Dict[str, Any]) -> Tuple[Dict[str, float], Optional[int]]:
    values: Dict[str, float] = {}
    sources: List[List[Dict[str, Any]]] = []
    combined = analysis.get("combined_scenario") or {}
    if analysis.get("mode") == "merger_partnership_analysis" and combined.get("metrics"):
        sources.append(combined["metrics"])
    sources += [analysis.get("metrics") or [], analysis.get("ratios") or []]
    primary = analysis.get("primary_entity") or {}
    sources.append(primary.get("metrics") or [])
    for src in sources:
        for m in src:
            mid, val = m.get("metric_id"), _num(m.get("value"))
            if mid and val is not None and mid not in values:
                values[mid] = val
    return values, _months(primary.get("period_start"), primary.get("period_end"))


def build_baseline(analysis: Dict[str, Any]) -> Baseline:
    v, months = _metric_values(analysis)
    factor = 12 / months if months else 1.0

    def flow(key: str) -> Optional[float]:
        x = v.get(key)
        return x * factor if x is not None else None

    revenue = flow("revenue") or 0.0
    net_profit = flow("net_profit")
    if net_profit is None and v.get("net_margin") is not None and revenue:
        net_profit = revenue * v["net_margin"] / 100
    net_profit = net_profit or 0.0
    interest = flow("interest_expense") or 0.0
    total_cost = max(revenue - net_profit, 0.0)
    cogs = flow("cogs")
    has_cogs = bool(cogs and 0 < cogs < total_cost)
    var_cost = cogs if has_cogs else 0.55 * max(total_cost - interest, 0.0)
    opex = flow("operating_expenses")
    fixed_cost = opex if opex and opex > 0 else max(total_cost - var_cost - interest, 0.0)
    ebit = flow("ebit")
    if ebit is None:
        ebit = net_profit + interest + (flow("tax") or 0.0)

    survival = analysis.get("survival") or {}
    monthly_burn = _num(survival.get("monthly_burn"))
    if monthly_burn is None and months:
        monthly_burn = -net_profit / 12

    notes = []
    if not has_cogs:
        notes.append("Direct costs were not reported; about 55% of costs are assumed to vary with sales.")
    return Baseline(
        months=months,
        revenue=revenue,
        net_profit=net_profit,
        var_cost=var_cost,
        fixed_cost=fixed_cost,
        interest=interest,
        ebit=ebit,
        ocf=flow("cash_flow_operations"),
        fcf=flow("free_cash_flow"),
        capex=abs(flow("capex") or 0.0),
        current_assets=v.get("current_assets"),
        current_liabilities=v.get("current_liabilities"),
        debt=v.get("debt"),
        equity=v.get("equity"),
        has_cogs=has_cogs,
        cash=v.get("cash"),
        monthly_burn=monthly_burn,
        liabilities=v.get("liabilities"),
        has_receivables="receivables" in v,
        has_inventory="inventory" in v,
        notes=notes,
    )


# ---------------------------------------------------------------------------
# Option levers & simulation
# ---------------------------------------------------------------------------
@dataclass
class Levers:
    price: float = 0.0          # average price change (0.04 = +4%)
    volume: float = 0.0         # sales volume change
    var_cost: float = 0.0       # direct cost per unit change
    fixed_cost: float = 0.0     # overhead change
    interest: float = 0.0       # interest rate / cost change
    debt_cut: float = 0.0       # share of debt repaid
    equity_funded: bool = False  # debt repaid with new equity (else surplus cash / assets)
    capex_cut: float = 0.0      # share of capex deferred
    collect_days: float = 0.0   # days of sales collected faster (one-off cash)
    inventory_days: float = 0.0  # days of direct cost released from stock (one-off cash)
    inventory_discount: float = 0.0  # discount given to clear that stock
    release_fee: float = 0.0    # fee on released cash (e.g. factoring)
    cl_reduce: float = 0.0      # share of current liabilities cleared / moved long-term
    ca_add: float = 0.0         # new current assets, as a share of current liabilities
    upfront_pct: float = 0.0    # one-off cost as % of annual revenue
    ramp_months: int = 3        # months until the full effect is reached
    funding_months: float = 0.0  # new cash equal to N months of the current burn
    funding_rate: float = 0.0   # annual interest on that funding (0 for equity)
    funding_equity: bool = False  # the funding is owners' capital, not a loan
    convert_debt: float = 0.0   # share of debt (or liabilities) converted to equity

    def merged(self, other: "Levers") -> "Levers":
        out = Levers()
        for name in self.__dataclass_fields__:
            a, b = getattr(self, name), getattr(other, name)
            if name in ("equity_funded", "funding_equity"):
                setattr(out, name, a or b)
            elif name == "ramp_months":
                setattr(out, name, max(a, b))
            elif name in ("price", "volume", "var_cost", "fixed_cost", "interest"):
                setattr(out, name, (1 + a) * (1 + b) - 1)
            elif name in ("debt_cut", "capex_cut", "cl_reduce", "convert_debt"):
                setattr(out, name, 1 - (1 - a) * (1 - b))
            else:
                setattr(out, name, a + b)
        return out


def simulate(b: Baseline, lv: Levers) -> Dict[str, Any]:
    r1 = b.revenue * (1 + lv.price) * (1 + lv.volume)
    var1 = b.var_cost * (1 + lv.volume) * (1 + lv.var_cost)
    fixed1 = b.fixed_cost * (1 + lv.fixed_cost)
    int1 = b.interest * (1 + lv.interest) * (1 - lv.debt_cut)

    collected = r1 / 365 * lv.collect_days
    stock_cash = b.var_cost / 365 * lv.inventory_days
    discount_cost = stock_cash * lv.inventory_discount
    one_off_cash = collected + stock_cash - discount_cost - (collected + stock_cash) * lv.release_fee
    fee_cost = (collected + stock_cash) * lv.release_fee

    funding = (b.monthly_burn or 0.0) * lv.funding_months if (b.monthly_burn or 0) > 0 else 0.0
    converted = (b.debt if b.debt is not None else (b.liabilities or 0.0)) * lv.convert_debt
    int1 = int1 * (1 - lv.convert_debt) + funding * lv.funding_rate

    operating_delta = (r1 - b.revenue) - (var1 - b.var_cost) - (fixed1 - b.fixed_cost)
    profit_delta = operating_delta - (int1 - b.interest) - discount_cost - fee_cost
    np1 = b.net_profit + profit_delta
    upfront = b.revenue * lv.upfront_pct / 100
    capex_saved = b.capex * lv.capex_cut

    first_year_cash = profit_delta + one_off_cash + capex_saved - upfront
    ocf1 = b.ocf + profit_delta + one_off_cash if b.ocf is not None else None
    fcf1 = b.fcf + first_year_cash if b.fcf is not None else None

    cr1 = None
    if b.current_assets is not None and b.current_liabilities:
        ca = b.current_assets + lv.ca_add * b.current_liabilities
        cl = b.current_liabilities * (1 - lv.cl_reduce)
        cr1 = ca / cl if cl > 0 else None

    de1 = None
    lev = b.leverage_debt
    if lev is not None and b.equity and b.equity > 0:
        repaid = lev * lv.debt_cut
        equity = b.equity + (repaid if lv.equity_funded else 0.0)
        de1 = (lev - repaid) / equity if equity > 0 else None

    ebit1 = b.ebit + operating_delta if b.ebit is not None else None
    ic1 = ebit1 / int1 if ebit1 is not None and int1 > 0 else None

    runway1 = None
    if b.cash is not None and b.monthly_burn is not None:
        runway1 = _runway(b.cash + one_off_cash + capex_saved - upfront + funding, b.monthly_burn - profit_delta / 12)
    equity12 = None
    if b.equity is not None:
        equity12 = b.equity + (np1 if b.months else 0.0) + (funding if lv.funding_equity else 0.0) + converted

    return {
        "revenue": r1,
        "net_profit": np1,
        "net_margin": np1 / r1 * 100 if r1 > 0 else None,
        "profit_delta": profit_delta,
        "one_off_cash": one_off_cash,
        "first_year_cash": first_year_cash,
        "upfront_cost": upfront,
        "operating_cash_flow": ocf1,
        "free_cash_flow": fcf1,
        "current_ratio": cr1,
        "debt_to_equity": de1,
        "interest_coverage": ic1,
        "new_funding": funding,
        "runway_months": runway1,
        "equity_12m": equity12,
    }


def baseline_kpis(b: Baseline) -> Dict[str, Optional[float]]:
    return {
        "revenue": b.revenue,
        "net_profit": b.net_profit,
        "net_margin": b.net_margin,
        "profit_delta": 0.0,
        "one_off_cash": 0.0,
        "first_year_cash": 0.0,
        "operating_cash_flow": b.ocf,
        "free_cash_flow": b.fcf,
        "current_ratio": b.current_ratio,
        "debt_to_equity": b.debt_to_equity,
        "interest_coverage": b.interest_coverage,
        "new_funding": 0.0,
        "runway_months": b.runway_months,
        "equity_12m": b.equity_12m,
    }


def timeline(b: Baseline, lv: Levers, sim: Dict[str, Any]) -> Tuple[List[Dict[str, float]], Optional[int]]:
    """Cumulative extra profit (incl. one-off cash) month by month, and payback month."""
    monthly = sim["profit_delta"] / 12
    one_off = sim["one_off_cash"] + b.capex * lv.capex_cut
    base_margin = b.net_margin
    target_margin = sim["net_margin"]
    points, cumulative, payback = [], -sim["upfront_cost"], None
    for m in range(0, 13):
        if m > 0:
            ramp = min(1.0, m / max(lv.ramp_months, 1))
            prev_ramp = min(1.0, (m - 1) / max(lv.ramp_months, 1))
            cumulative += monthly * ramp + one_off * (ramp - prev_ramp)
        if payback is None and m > 0 and cumulative >= 0 and sim["upfront_cost"] > 0:
            payback = m
        margin = None
        if base_margin is not None and target_margin is not None:
            margin = base_margin + (target_margin - base_margin) * min(1.0, m / max(lv.ramp_months, 1))
        points.append({"month": m, "cumulative_gain": round(cumulative, 2), "net_margin": None if margin is None else round(margin, 3)})
    if payback is None and sim["upfront_cost"] <= 0:
        payback = 0
    return points, payback


# ---------------------------------------------------------------------------
# Catalogue of issues and solution options
# ---------------------------------------------------------------------------
@dataclass
class OptionSpec:
    key: str
    title: str
    summary: str
    steps: List[str]
    assumptions: List[str]
    levers: Levers
    effort: str
    cost: str
    risk: str
    downside: str


@dataclass
class KpiSpec:
    id: str
    label: str
    unit: str  # percent | ratio | currency
    direction: str  # higher | lower
    healthy: Optional[float]
    healthy_text: str


@dataclass
class CategorySpec:
    key: str
    label: str
    kpi: KpiSpec
    what: str  # may contain {value}
    why: str
    causes: List[str]
    if_ignored: str
    watch: List[str]
    options: List[OptionSpec]


def _o(key, title, summary, steps, assumptions, levers, effort, cost, risk, downside) -> OptionSpec:
    return OptionSpec(key, title, summary, steps, assumptions, levers, effort, cost, risk, downside)


MARGIN_KPI = KpiSpec("net_margin", "Net margin", "percent", "higher", 10.0, "Healthy businesses typically keep 8–15% of sales as net profit.")

PROFIT_OPTIONS = [
    _o("cut_overheads", "Cut overheads by ~8%",
       "Remove low-value spending: rent, admin, software, travel and marketing that don't pay back.",
       ["List every overhead line and rank it by the value it brings",
        "Renegotiate or re-tender the 5 largest vendor contracts",
        "Freeze non-essential hiring and discretionary spend for one quarter"],
       ["Operating expenses fall 8%", "Sales unchanged", "Small one-off cost (≈0.2% of sales) for the review"],
       Levers(fixed_cost=-0.08, upfront_pct=0.2, ramp_months=3), "medium", "low", "low",
       "Cutting too deep can hurt service quality or slow growth."),
    _o("reprice", "Raise prices selectively (~4%)",
       "Lift prices where margins are thinnest and customers value you most.",
       ["Find the products / clients with the lowest margin",
        "Raise prices 3–5% there first; protect key accounts",
        "Track lost deals weekly and pause if volume drops more than 3%"],
       ["Average prices +4%", "About 2% of volume is lost to price-sensitive customers"],
       Levers(price=0.04, volume=-0.02, ramp_months=2), "low", "low", "medium",
       "Some customers may leave; competitors could undercut you."),
    _o("direct_costs", "Lower direct costs (~5%)",
       "Make each sale cheaper to deliver: better supplier terms, less waste, standard processes.",
       ["Consolidate suppliers to win volume discounts",
        "Measure and cut waste / rework in delivery",
        "Standardise the most common products or jobs"],
       ["Direct cost per unit falls 5%", "One-off cost ≈0.6% of sales for process work"],
       Levers(var_cost=-0.05, upfront_pct=0.6, ramp_months=6), "high", "medium", "low",
       "Takes longer and needs operational discipline to stick."),
]

RUNWAY_OPTIONS = [
    _o("bridge_loan", "Bridge loan or overdraft (6 months of burn)",
       "Borrow enough to cover six months of losses while the fixes take effect.",
       ["Prepare a 13-week cash forecast and a recovery plan", "Approach your bank and alternative lenders this week",
        "Agree covenants you can realistically meet"],
       ["New loan = 6 months of the current burn", "Interest about 12% a year"],
       Levers(funding_months=6, funding_rate=0.12, ramp_months=1), "medium", "medium", "medium",
       "Adds debt and interest; it buys time but fixes nothing on its own."),
    _o("equity_injection", "Owner or investor capital (12 months of burn)",
       "Bring in new equity that covers a year of losses and rebuilds the balance sheet.",
       ["Size the gap: 12 months of burn plus a buffer", "Approach owners, investors or a strategic partner",
        "Tie the money to a turnaround plan with milestones"],
       ["New equity = 12 months of the current burn", "No interest cost"],
       Levers(funding_months=12, funding_equity=True, ramp_months=2), "high", "medium", "low",
       "Dilutes ownership and can take weeks to close."),
    _o("cash_freeze", "Freeze spending and clear excess stock",
       "Stop cash going out the door and turn stock back into cash.",
       ["Freeze hiring, capex and discretionary spend", "Clear slow-moving stock at a discount",
        "Cut reorders to match current sales"],
       ["Overheads −10%", "About 20 days of stock sold at a 15% discount", "Capex deferred 50%"],
       Levers(fixed_cost=-0.10, inventory_days=20, inventory_discount=0.15, capex_cut=0.5, ramp_months=1),
       "medium", "low", "medium",
       "Discounting stock costs margin, and deep cuts can hurt service."),
]

SOLVENCY_OPTIONS = [
    _o("equity_injection", "Owner or investor capital (12 months of burn)",
       "New equity directly restores the balance sheet.",
       ["Size the gap to positive equity plus a year of losses", "Approach owners, investors or a strategic partner",
        "Tie the money to a turnaround plan with milestones"],
       ["New equity = 12 months of the current burn"],
       Levers(funding_months=12, funding_equity=True, ramp_months=2), "high", "medium", "low",
       "Dilutes ownership."),
    _o("debt_swap", "Convert part of the debt into equity",
       "Lenders swap some of what they're owed for a stake, cutting debt and interest.",
       ["Take restructuring advice", "Open talks with the largest creditors", "Agree a conversion and a new repayment plan"],
       ["30% of debt (or liabilities when debt isn't reported) converted to equity", "Interest falls by the same share"],
       Levers(convert_debt=0.30, ramp_months=4), "high", "medium", "medium",
       "Needs lender agreement; existing owners are diluted."),
    _o("turnaround", "Turnaround to break-even",
       "Combine pricing, direct-cost and overhead actions so losses stop eroding equity.",
       ["Reprice the lowest-margin lines", "Renegotiate the biggest supplier contracts", "Close or shrink loss-making sites"],
       ["Prices +4%, volume −2%", "Direct costs −3%", "Overheads −8%"],
       Levers(price=0.04, volume=-0.02, var_cost=-0.03, fixed_cost=-0.08, upfront_pct=0.5, ramp_months=6),
       "high", "low", "medium",
       "Takes months; equity keeps falling until losses stop."),
]

LIQUIDITY_OPTIONS = [
    _o("collect", "Collect overdue receivables",
       "Turn money customers owe you into cash and use it to clear bills due soon.",
       ["Chase the 20 largest overdue invoices this month",
        "Invoice on delivery and shorten payment terms for new orders",
        "Use the cash to settle the most urgent short-term dues"],
       ["Customers pay ~20 days faster", "The cash clears ~15% of short-term liabilities"],
       Levers(collect_days=20, cl_reduce=0.15, ramp_months=2), "medium", "low", "low",
       "Pushing customers too hard can strain relationships."),
    _o("refinance_st", "Move short-term debt to a long-term loan",
       "Replace loans due within a year with a longer loan so near-term pressure eases.",
       ["Ask 2–3 lenders for a term-loan offer",
        "Use it to repay short-term borrowings and overdrafts",
        "Keep a 3-month cash buffer"],
       ["~25% of short-term liabilities become long-term", "Interest cost rises ~8% for the longer tenor", "Fees ≈0.1% of sales"],
       Levers(cl_reduce=0.25, interest=0.08, upfront_pct=0.1, ramp_months=3), "medium", "low", "medium",
       "Total debt stays the same; interest cost rises slightly."),
    _o("fund", "Bring in long-term funding (owners / equity)",
       "Add fresh long-term money to build a cash cushion.",
       ["Size the gap: 3–6 months of fixed costs",
        "Approach promoters / investors for equity or a long-term loan",
        "Ring-fence the cash for working capital"],
       ["New cash equal to ~30% of short-term liabilities", "No change to operating profit"],
       Levers(ca_add=0.30, ramp_months=4), "high", "high", "medium",
       "Dilutes ownership or adds long-term obligations."),
]

CASH_OPTIONS = [
    _o("collect", "Run a collections drive",
       "Get paid faster so cash stops leaking into receivables.",
       ["Chase overdue invoices weekly with named owners",
        "Offer online / instant payment options",
        "Stop new credit for customers more than 60 days late"],
       ["Customers pay ~20 days faster (one-off cash release)"],
       Levers(collect_days=20, ramp_months=2), "medium", "low", "low",
       "One-off benefit unless the new discipline sticks."),
    _o("defer_capex", "Pause non-essential spending & capex",
       "Defer projects and discretionary costs that don't protect revenue.",
       ["Review every capex item over a set limit",
        "Defer projects with payback above 2 years",
        "Cut discretionary operating spend ~5%"],
       ["30% of capex deferred", "Overheads −5%"],
       Levers(capex_cut=0.30, fixed_cost=-0.05, ramp_months=2), "low", "low", "medium",
       "Delaying investment can slow future growth."),
    _o("clear_stock", "Clear slow-moving stock",
       "Sell aged inventory, even at a small discount, to free up cash.",
       ["List stock older than 90 days",
        "Bundle or discount it through existing channels",
        "Order less of the slowest items going forward"],
       ["Stock worth ~20 days of direct costs is released", "Sold at a 6% discount"],
       Levers(inventory_days=20, inventory_discount=0.06, ramp_months=3), "medium", "low", "medium",
       "Discounts trim profit a little and can train customers to wait."),
]

RECEIVABLE_OPTIONS = [
    _o("terms", "Tighten credit terms & invoice faster",
       "Bill immediately and shorten payment terms so money arrives sooner.",
       ["Invoice the same day work is delivered",
        "Move standard terms from 60 to 45 days for new orders",
        "Weekly overdue review with sales and finance"],
       ["Customers pay ~15 days faster"],
       Levers(collect_days=15, ramp_months=3), "low", "low", "low",
       "Some customers may push back on shorter terms."),
    _o("early_discount", "Offer a small early-payment discount",
       "Reward customers who pay within 10 days.",
       ["Offer 1–2% off for payment within 10 days",
        "Target the largest slow payers first",
        "Review uptake after 2 months"],
       ["Customers pay ~25 days faster", "Discount costs ~0.6% of sales"],
       Levers(collect_days=25, price=-0.006, ramp_months=2), "low", "medium", "low",
       "The discount permanently trims a little margin."),
    _o("factoring", "Use invoice discounting / factoring",
       "Get cash from a bank or financier against unpaid invoices.",
       ["Get quotes from 2–3 banks or TReDS platforms",
        "Start with invoices from creditworthy customers",
        "Use the cash to clear short-term dues"],
       ["Cash equal to ~40 days of sales released", "Financing fee ≈2% of released cash"],
       Levers(collect_days=40, release_fee=0.02, ramp_months=1), "low", "medium", "medium",
       "Costs money every time and doesn't fix slow-paying customers."),
]

INVENTORY_OPTIONS = [
    _o("clearance", "Run a discounted clearance",
       "Sell unsold stock with targeted offers to turn it into cash.",
       ["Rank unsold units by age and holding cost",
        "Offer time-bound discounts / easy payment plans",
        "Use channel partners for bulk deals"],
       ["Stock worth ~30 days of direct costs sold", "Average discount 8%"],
       Levers(inventory_days=30, inventory_discount=0.08, ramp_months=3), "medium", "low", "medium",
       "Discounts reduce margin and can affect brand pricing."),
    _o("bulk", "Bulk deals with partners / investors",
       "Sell blocks of inventory to partners at a smaller discount.",
       ["Identify 3–5 channel partners or bulk buyers",
        "Offer volume pricing on aged inventory",
        "Add a sales incentive for bulk closures"],
       ["Stock worth ~20 days of direct costs sold", "Average discount 4%", "Small extra sales cost"],
       Levers(inventory_days=20, inventory_discount=0.04, fixed_cost=0.005, ramp_months=5), "medium", "low", "low",
       "Slower to arrange; depends on partner demand."),
    _o("slow_new", "Slow new launches until stock falls",
       "Build less new inventory until existing stock is sold.",
       ["Delay the next launch / production batch",
        "Redirect marketing to existing stock",
        "Set a target stock level and review monthly"],
       ["30% of capex deferred", "Stock worth ~10 days of costs released", "Volume −1%"],
       Levers(capex_cut=0.30, inventory_days=10, volume=-0.01, ramp_months=6), "low", "low", "medium",
       "Fewer new products can slow growth."),
]

LEVERAGE_OPTIONS = [
    _o("repay", "Repay debt from surplus cash or asset sales",
       "Use idle cash or non-core assets to pay down the costliest loans.",
       ["List loans by interest rate", "Identify idle cash and non-core assets", "Repay the most expensive loans first"],
       ["20% of debt repaid", "Interest falls in proportion"],
       Levers(debt_cut=0.20, ramp_months=6), "medium", "low", "low",
       "Uses cash that could otherwise fund growth."),
    _o("equity", "Raise equity to retire debt",
       "Bring in new owners' money and use it to repay loans.",
       ["Prepare a funding pitch", "Raise equity equal to ~30% of debt", "Repay the costliest loans"],
       ["30% of debt replaced by equity"],
       Levers(debt_cut=0.30, equity_funded=True, upfront_pct=0.2, ramp_months=6), "high", "medium", "medium",
       "Existing owners' share is diluted."),
    _o("refinance", "Refinance at a lower rate",
       "Swap expensive loans for cheaper ones.",
       ["Get competing offers from 3 lenders", "Refinance loans more than 1.5 points above market", "Fix the rate where possible"],
       ["Interest cost −15%", "Fees ≈0.1% of sales", "Debt level unchanged"],
       Levers(interest=-0.15, upfront_pct=0.1, ramp_months=3), "medium", "low", "low",
       "Leaves the amount of debt unchanged."),
]

INTEREST_OPTIONS = [
    LEVERAGE_OPTIONS[2],
    LEVERAGE_OPTIONS[0],
    _o("lift_ebit", "Lift operating profit",
       "Grow the profit that pays the interest by trimming overheads.",
       ["Cut 5% of overheads", "Focus sales on higher-margin work", "Review monthly"],
       ["Overheads −5%"],
       Levers(fixed_cost=-0.05, ramp_months=4), "medium", "low", "low",
       "Doesn't reduce the debt itself."),
]

REVENUE_OPTIONS = [
    _o("retain", "Win back & retain existing customers",
       "Stop the leak first: re-engage lapsed and at-risk customers.",
       ["List customers whose spend dropped in the last 6 months",
        "Call the top 20 and fix what went wrong",
        "Launch a simple loyalty / renewal offer"],
       ["Volume +4%", "Overheads +1% for the programme"],
       Levers(volume=0.04, fixed_cost=0.01, ramp_months=4), "medium", "low", "low",
       "Limited upside if the market itself is shrinking."),
    _o("new_segment", "Enter a new segment or channel",
       "Find new demand: a new customer type, region or sales channel.",
       ["Pick one adjacent segment with proven demand", "Run a 90-day pilot with a small team", "Scale only if unit economics work"],
       ["Volume +8%", "Overheads +3%", "Launch cost ≈1% of sales"],
       Levers(volume=0.08, fixed_cost=0.03, upfront_pct=1.0, ramp_months=9), "high", "high", "high",
       "Slow to pay back and may fail."),
    _o("bundle", "Bundle & upsell to current customers",
       "Sell more to customers who already trust you.",
       ["Package related products / services together", "Train sales on 2–3 upsell offers", "Price bundles slightly above parts"],
       ["Prices +2%", "Volume +1.5%"],
       Levers(price=0.02, volume=0.015, ramp_months=3), "low", "low", "medium",
       "Smaller effect if customers are already price-sensitive."),
]

CHURN_OPTIONS = [
    _o("success", "Customer-success early-warning programme",
       "Spot unhappy customers before they leave.",
       ["Track usage / order drops weekly", "Call at-risk customers within 48 hours", "Assign owners to top accounts"],
       ["Retained volume +3%", "Overheads +0.8%"],
       Levers(volume=0.03, fixed_cost=0.008, ramp_months=4), "medium", "low", "low",
       "Needs consistent follow-through."),
    _o("annual", "Annual contracts with loyalty pricing",
       "Lock customers in with a small discount for longer commitments.",
       ["Offer 1–2 year plans at ~2% off", "Auto-renew with reminders", "Target top customers first"],
       ["Prices −2%", "Retained volume +5%"],
       Levers(price=-0.02, volume=0.05, ramp_months=6), "low", "medium", "medium",
       "Discount lowers price for loyal customers too."),
    _o("fix_drivers", "Fix the top reasons customers leave",
       "Remove the main complaints behind churn.",
       ["Survey customers who left in the last year", "Fix the top 3 complaints", "Tell customers what changed"],
       ["Retained volume +2%", "Overheads +0.5%", "One-off cost ≈0.3% of sales"],
       Levers(volume=0.02, fixed_cost=0.005, upfront_pct=0.3, ramp_months=3), "medium", "low", "low",
       "Benefits build gradually."),
]

CONCENTRATION_OPTIONS = [
    _o("new_clients", "Win 3–5 new mid-size clients",
       "Reduce dependence on the biggest customer by adding new ones.",
       ["Define the ideal new client profile", "Dedicate one salesperson to new logos", "Review the pipeline monthly"],
       ["Volume +6%", "Overheads +2%"],
       Levers(volume=0.06, fixed_cost=0.02, ramp_months=9), "high", "medium", "medium",
       "Takes time; new clients may be less profitable at first."),
    _o("lock_in", "Multi-year contract with the top client",
       "Secure the biggest relationship while you diversify.",
       ["Propose a 2–3 year agreement", "Offer a small volume discount in return", "Add exit notice periods"],
       ["Prices −1% for the commitment"],
       Levers(price=-0.01, ramp_months=3), "low", "low", "low",
       "Protects revenue but doesn't reduce dependence."),
    _o("channel", "Open a partner / reseller channel",
       "Reach new customers through partners.",
       ["Shortlist 3 partners selling to your target clients", "Agree a revenue-share model", "Pilot for one quarter"],
       ["Volume +4%", "Overheads +1%", "Setup cost ≈0.5% of sales"],
       Levers(volume=0.04, fixed_cost=0.01, upfront_pct=0.5, ramp_months=6), "medium", "low", "medium",
       "Partners take a share of the margin."),
]

OVERRUN_OPTIONS = [
    _o("stage_gate", "Stage-gate budgets & weekly cost tracking",
       "Catch overruns early by approving spend phase by phase.",
       ["Set a budget per phase with sign-off", "Weekly actual-vs-budget review per project", "Escalate any variance above 5%"],
       ["Direct costs −3%", "Small setup cost ≈0.2% of sales"],
       Levers(var_cost=-0.03, upfront_pct=0.2, ramp_months=3), "medium", "low", "low",
       "Adds some process overhead."),
    _o("fixed_price", "Fixed-price contracts with escalation clauses",
       "Shift cost risk to contractors and suppliers.",
       ["Re-tender major packages as fixed-price", "Add penalty / escalation clauses", "Pre-qualify contractors"],
       ["Direct costs −5%"],
       Levers(var_cost=-0.05, ramp_months=6), "medium", "medium", "medium",
       "Contractors may price in a risk premium."),
    _o("bulk_buy", "Bulk-buy key materials",
       "Lock in prices for the main inputs.",
       ["Forecast 6-month material needs", "Negotiate bulk rates", "Store only what's needed"],
       ["Direct costs −4%", "Setup cost ≈0.4% of sales"],
       Levers(var_cost=-0.04, upfront_pct=0.4, ramp_months=4), "medium", "medium", "medium",
       "Ties up cash in materials; price may fall later."),
]

SCRAP_OPTIONS = [
    _o("quality", "Quality checks at every stage",
       "Catch defects early, before they become scrap.",
       ["Add checkpoints after each key process", "Track scrap by cause weekly", "Fix the top 3 causes"],
       ["Direct costs −2%", "Setup cost ≈0.3% of sales"],
       Levers(var_cost=-0.02, upfront_pct=0.3, ramp_months=3), "medium", "low", "low",
       "Needs trained staff to sustain."),
    _o("maintenance", "Preventive maintenance",
       "Keep machines in spec so they waste less.",
       ["Set a maintenance calendar", "Track downtime and defects per machine", "Replace worst-performing parts"],
       ["Direct costs −1.5%", "Overheads +0.5%"],
       Levers(var_cost=-0.015, fixed_cost=0.005, ramp_months=4), "medium", "low", "low",
       "Maintenance costs rise slightly."),
    _o("recycle", "Sell or recycle scrap",
       "Recover value from what can't be avoided.",
       ["Find scrap buyers / recyclers", "Segregate scrap by type", "Review prices quarterly"],
       ["Extra income ≈0.5% of sales"],
       Levers(price=0.005, ramp_months=2), "low", "low", "low",
       "Small effect on its own."),
]

EFFICIENCY_OPTIONS = [
    _o("automate", "Automate routine back-office work",
       "Use software to cut manual processing costs.",
       ["Map the 5 most manual processes", "Automate the highest-volume one first", "Redeploy staff to revenue work"],
       ["Overheads −10%", "Investment ≈1.5% of sales"],
       Levers(fixed_cost=-0.10, upfront_pct=1.5, ramp_months=9), "high", "high", "medium",
       "Upfront cost and change-management effort."),
    _o("consolidate", "Consolidate locations & processes",
       "Merge overlapping teams, offices or branches.",
       ["Find low-volume sites / teams", "Merge or shut the weakest", "Keep service levels visible"],
       ["Overheads −6%"],
       Levers(fixed_cost=-0.06, ramp_months=6), "medium", "medium", "medium",
       "Can disrupt customers and staff."),
    _o("grow_on_base", "Grow income on the same cost base",
       "Spread fixed costs over more sales.",
       ["Push cross-selling to existing customers", "Fill spare capacity first", "Keep headcount flat"],
       ["Volume +4%", "Overheads +1%"],
       Levers(volume=0.04, fixed_cost=0.01, ramp_months=6), "medium", "low", "low",
       "Depends on demand being available."),
]

LOSS_UNIT_OPTIONS = [
    _o("turnaround", "Turnaround plan for the loss-making units",
       "Fix pricing and costs in the units that lose money.",
       ["Build a unit-level P&L for each loss-maker", "Set a 2-quarter target to break even", "Assign one owner per unit"],
       ["Direct costs −3%", "Overheads −4%"],
       Levers(var_cost=-0.03, fixed_cost=-0.04, ramp_months=6), "high", "low", "medium",
       "Needs strong management attention."),
    _o("exit", "Exit or sell the weakest unit",
       "Stop losses at the source by closing or selling it.",
       ["Confirm the unit can't break even in 12 months", "Explore a sale or wind-down", "Move customers / staff to stronger units"],
       ["Volume −5%", "Overheads −6%", "Exit cost ≈1% of sales"],
       Levers(volume=-0.05, fixed_cost=-0.06, upfront_pct=1.0, ramp_months=6), "high", "medium", "medium",
       "Revenue shrinks and exit costs come first."),
    _o("reprice_units", "Reprice the loss-making contracts",
       "Charge properly for the work that loses money.",
       ["Identify contracts below cost", "Renegotiate at renewal", "Walk away from the worst"],
       ["Prices +5% on average", "Volume −3%"],
       Levers(price=0.05, volume=-0.03, ramp_months=3), "low", "low", "medium",
       "Some clients may leave."),
]


CATEGORIES: Dict[str, CategorySpec] = {
    "runway": CategorySpec(
        "runway", "Cash runway",
        KpiSpec("runway_months", "Cash runway (months)", "months", "higher", 12.0,
                "A business should hold at least 12 months of cash when it is losing money."),
        "At the current burn, your cash lasts {value}.",
        "When cash runs out the business can't pay staff, suppliers or lenders, however good the long-term plan.",
        ["Sustained losses", "Cash tied up in stock or receivables", "Debt repayments"],
        "The business runs out of cash and may have to stop trading.",
        ["Cash balance weekly", "13-week cash forecast", "Monthly burn"],
        RUNWAY_OPTIONS),
    "solvency": CategorySpec(
        "solvency", "Balance-sheet solvency",
        KpiSpec("equity_12m", "Equity in 12 months", "currency", "higher", 0.0,
                "Equity should be positive: assets must exceed liabilities."),
        "If nothing changes, equity in 12 months will be {value}.",
        "Negative equity means the business owes more than it owns; lenders can call loans and directors face legal duties.",
        ["Accumulated losses", "Debt-funded growth", "Asset write-downs"],
        "Creditors lose confidence, credit lines close, and insolvency proceedings become a risk.",
        ["Equity each month", "Liabilities vs assets", "Lender covenants"],
        SOLVENCY_OPTIONS),
    "profitability": CategorySpec(
        "profitability", "Profitability", MARGIN_KPI,
        "Your net margin is {value}. Out of every 100 of sales, that's how much is left as profit after all costs.",
        "A thin or negative margin leaves no cushion: a small cost increase or sales dip turns into a loss, and there's little cash to reinvest.",
        ["Prices haven't kept up with costs", "Overheads grew faster than sales", "Some products, clients or units lose money"],
        "Profit stays near zero, so any shock becomes a loss and cash reserves shrink.",
        ["Net margin each month", "Overheads as % of sales", "Gross margin by product / client"],
        PROFIT_OPTIONS),
    "health": CategorySpec(
        "health", "Overall financial health", MARGIN_KPI,
        "Your overall financial health is weak. The biggest lever is profitability — net margin is {value}.",
        "Weak health combines low profit, tight liquidity and cash pressure; lenders and partners see it too.",
        ["Low profitability", "Tight short-term liquidity", "Cash tied up in receivables or stock"],
        "Funding gets harder and more expensive, and the business has less room to absorb setbacks.",
        ["Health score each quarter", "Net margin", "Current ratio"],
        PROFIT_OPTIONS),
    "profit_decline": CategorySpec(
        "profit_decline", "Falling profit", MARGIN_KPI,
        "Profit has been falling over the period; net margin now stands at {value}.",
        "A falling trend means costs are outrunning sales — if it continues, losses follow.",
        ["Costs rising faster than prices", "Lower sales volume on a fixed cost base", "Mix shift to low-margin work"],
        "Profit keeps sliding and can turn into sustained losses.",
        ["Monthly net profit trend", "Cost growth vs revenue growth"],
        PROFIT_OPTIONS),
    "loss_units": CategorySpec(
        "loss_units", "Loss-making units", MARGIN_KPI,
        "Some units / projects lose money, pulling the overall net margin to {value}.",
        "Profitable parts of the business are subsidising the loss-makers.",
        ["Under-priced contracts", "Cost overruns", "Low volume on fixed costs"],
        "Losses keep absorbing profit from the healthy units.",
        ["Profit by unit / project each month"],
        LOSS_UNIT_OPTIONS),
    "cost_overrun": CategorySpec(
        "cost_overrun", "Cost overruns", MARGIN_KPI,
        "Actual costs are running above budget; net margin is {value}.",
        "Every unit of overrun comes straight out of profit.",
        ["Weak budget control", "Input price inflation", "Scope changes not billed"],
        "Margins keep eroding project after project.",
        ["Actual vs budget per project", "Material price index"],
        OVERRUN_OPTIONS),
    "scrap": CategorySpec(
        "scrap", "Scrap & wastage", MARGIN_KPI,
        "Material is being wasted in production; net margin is {value}.",
        "Wasted material is money paid for nothing.",
        ["Process defects", "Machine wear", "Poor handling / storage"],
        "Direct costs stay inflated.",
        ["Scrap % by line each week"],
        SCRAP_OPTIONS),
    "cost_efficiency": CategorySpec(
        "cost_efficiency", "Cost efficiency", MARGIN_KPI,
        "Costs are high relative to income; net margin is {value}.",
        "A heavy cost base makes the business less competitive.",
        ["Manual processes", "Overlapping teams / locations", "Sales too low for the cost base"],
        "Profitability stays below peers.",
        ["Cost-to-income ratio", "Overheads per employee"],
        EFFICIENCY_OPTIONS),
    "liquidity": CategorySpec(
        "liquidity", "Short-term liquidity",
        KpiSpec("current_ratio", "Current ratio", "ratio", "higher", 1.5, "A current ratio of 1.2–2.0x means bills due within a year are comfortably covered."),
        "Your current ratio is {value}: for every 1 owed in the next 12 months, you have that much in short-term assets.",
        "Below 1.0x, bills due soon exceed the cash and assets available to pay them — one late customer can cause a cash crunch.",
        ["Cash tied up in receivables", "Short-term loans funding long-term needs", "Losses draining cash"],
        "Missed payments to suppliers or lenders, penalties and emergency borrowing at high rates.",
        ["Current ratio monthly", "Days sales outstanding", "13-week cash forecast"],
        LIQUIDITY_OPTIONS),
    "cash_burn": CategorySpec(
        "cash_burn", "Cash burn",
        KpiSpec("free_cash_flow", "Free cash flow (first year)", "currency", "higher", 0.0, "Free cash flow should be positive: the business should fund itself."),
        "Your business is using more cash than it generates — free cash flow is {value}.",
        "Negative cash flow has to be funded by borrowing or reserves; it can't continue indefinitely.",
        ["Slow customer payments", "High capex", "Inventory building up", "Losses"],
        "Reserves run down and the business depends on new funding.",
        ["Weekly cash balance", "Operating cash flow", "Receivable and stock days"],
        CASH_OPTIONS),
    "receivables": CategorySpec(
        "receivables", "Slow collections",
        KpiSpec("one_off_cash", "Cash released", "currency", "higher", None, "Faster collections turn receivables into usable cash."),
        "A large share of sales is still waiting to be collected from customers.",
        "Unpaid invoices are profit you can't spend; they also carry bad-debt risk.",
        ["Long credit terms", "Late invoicing", "No follow-up process"],
        "Cash stays tight and bad debts rise.",
        ["Days sales outstanding", "Overdue > 60 days"],
        RECEIVABLE_OPTIONS),
    "inventory": CategorySpec(
        "inventory", "Unsold inventory",
        KpiSpec("one_off_cash", "Cash released", "currency", "higher", None, "Lean stock frees cash and reduces holding costs."),
        "A significant share of inventory remains unsold.",
        "Unsold stock ties up cash and costs money to hold.",
        ["Over-production / launches ahead of demand", "Pricing above market", "Weak sales channels"],
        "Holding costs grow and stock may need deeper discounts later.",
        ["Inventory days", "Units sold per month"],
        INVENTORY_OPTIONS),
    "leverage": CategorySpec(
        "leverage", "High leverage",
        KpiSpec("debt_to_equity", "Debt-to-equity", "ratio", "lower", 1.0, "Debt-to-equity below ~1.0x is generally comfortable."),
        "Your debt-to-equity is {value}: borrowed money relative to owners' money.",
        "High debt raises interest costs and refinancing risk.",
        ["Debt-funded expansion", "Losses reducing equity", "Expensive short-term loans"],
        "Interest eats profit and lenders may tighten terms.",
        ["Debt-to-equity quarterly", "Interest coverage"],
        LEVERAGE_OPTIONS),
    "interest": CategorySpec(
        "interest", "Interest burden",
        KpiSpec("interest_coverage", "Interest coverage", "ratio", "higher", 3.0, "Operating profit should cover interest at least 3 times."),
        "Operating profit covers interest {value} times.",
        "When interest takes a big bite, little profit is left for owners and reinvestment.",
        ["High debt", "High interest rates", "Thin operating profit"],
        "A small profit dip could make interest unaffordable.",
        ["Interest coverage", "Average borrowing rate"],
        INTEREST_OPTIONS),
    "revenue_decline": CategorySpec(
        "revenue_decline", "Falling revenue",
        KpiSpec("revenue", "Revenue", "currency", "higher", None, "Revenue should grow at least in line with inflation."),
        "Sales have been declining over the period.",
        "Falling sales on a fixed cost base squeeze profit quickly.",
        ["Lost customers", "Pricing pressure", "Weaker demand in the segment"],
        "Profit falls faster than revenue because costs don't shrink as quickly.",
        ["Monthly revenue trend", "New vs lost customers"],
        REVENUE_OPTIONS),
    "churn": CategorySpec(
        "churn", "Customer churn",
        KpiSpec("revenue", "Revenue", "currency", "higher", None, "Lower churn compounds recurring revenue."),
        "Customers are leaving faster than is healthy.",
        "Every lost customer must be replaced just to stand still.",
        ["Service issues", "Price competition", "No account management"],
        "Recurring revenue shrinks and acquisition costs rise.",
        ["Monthly churn %", "Net revenue retention"],
        CHURN_OPTIONS),
    "concentration": CategorySpec(
        "concentration", "Client concentration",
        KpiSpec("revenue", "Revenue", "currency", "higher", None, "No single client should exceed ~20–25% of revenue."),
        "A large share of revenue depends on very few clients.",
        "Losing one client could remove a big part of the business overnight.",
        ["Growth built around one anchor client", "Small sales team"],
        "One lost contract can trigger losses and layoffs.",
        ["Top-client share of revenue", "Number of active clients"],
        CONCENTRATION_OPTIONS),
}

# Order matters: the most specific patterns first.
_CLASSIFIERS: List[Tuple[str, re.Pattern[str]]] = [
    ("runway", re.compile(r"cash runway|run out of cash", re.I)),
    ("solvency", re.compile(r"negative equity|insolven|liabilities exceed assets", re.I)),
    ("loss_units", re.compile(r"loss-making (project|segment|unit)|loss-making project", re.I)),
    ("cost_overrun", re.compile(r"overrun|over budget", re.I)),
    ("receivables", re.compile(r"receivable|collection|realiz|realis", re.I)),
    ("inventory", re.compile(r"unsold|inventory", re.I)),
    ("churn", re.compile(r"churn", re.I)),
    ("concentration", re.compile(r"concentration", re.I)),
    ("scrap", re.compile(r"scrap|wastage", re.I)),
    ("cash_burn", re.compile(r"operating cash flow|cash burn|free cash flow|negative cash", re.I)),
    ("liquidity", re.compile(r"liquidity|current ratio|short-term obligation|working capital", re.I)),
    ("interest", re.compile(r"interest|financing (cost|burden)", re.I)),
    ("leverage", re.compile(r"leverage|debt.to.equity|gearing|indebted", re.I)),
    ("cost_efficiency", re.compile(r"cost-to-income|cost to income|expense ratio", re.I)),
    ("revenue_decline", re.compile(r"revenue (trend|declin|fall|drop)|declining revenue|sales (declin|fall)", re.I)),
    ("profit_decline", re.compile(r"profit (trend|declin|fall)", re.I)),
    ("profitability", re.compile(r"net loss|negative (net|aggregate)|margin|profitab|losses|loss\b", re.I)),
    ("health", re.compile(r"financial health|grade", re.I)),
]


def classify(text: str) -> str:
    for key, pattern in _CLASSIFIERS:
        if pattern.search(text):
            return key
    return "profitability"


_NUM = re.compile(r"[-+]?\d+(?:\.\d+)?")


def _first_number(text: str) -> Optional[float]:
    m = _NUM.search(text.replace(",", ""))
    return float(m.group()) if m else None


def weakness_severity(text: str, category: str) -> str:
    t = text.lower()
    n = _first_number(text)
    if category == "profitability":
        if "loss" in t or "negative" in t or (n is not None and n < 0):
            return "high"
        return "medium"
    if category == "health":
        return "high" if re.search(r"grade\s*[ef]\b", t) else "medium"
    if category == "revenue_decline":
        return "high" if n is not None and n <= -10 else "medium"
    if category == "runway":
        return "high" if re.search(r"less than one month|about [0-5]\.\d months", t) else "medium"
    if category == "solvency":
        return "high"
    if category in ("loss_units", "cash_burn", "liquidity"):
        return "high"
    return "medium"


# ---------------------------------------------------------------------------
# Scoring & plan assembly
# ---------------------------------------------------------------------------
def _fmt_money(v: Optional[float]) -> str:
    if v is None:
        return "n/a"
    a = abs(v)
    sign = "-" if v < 0 else ""
    if a >= 1e9:
        return f"{sign}{a / 1e9:.2f}B"
    if a >= 1e6:
        return f"{sign}{a / 1e6:.2f}M"
    if a >= 1e3:
        return f"{sign}{a / 1e3:.1f}K"
    return f"{sign}{a:,.0f}"


def _fmt_kpi(value: Optional[float], unit: str) -> str:
    if value is None:
        return "not available"
    if unit == "percent":
        return f"{value:.1f}%"
    if unit == "ratio":
        return f"{value:.2f}x"
    if unit == "months":
        if value >= RUNWAY_CAP_MONTHS:
            return "more than 5 years (no longer burning cash)"
        if value < 1:
            return f"{value * 30.4:.0f} days"
        return f"{value:.1f} months"
    return _fmt_money(value)


def _impact_score(kpi: KpiSpec, base: Optional[float], new: Optional[float], b: Baseline, sim: Dict[str, Any]) -> Tuple[float, Optional[float]]:
    """Return (impact 0-100, share of gap to healthy closed in %)."""
    if base is not None and new is not None and kpi.healthy is not None:
        if kpi.direction == "higher":
            gap = kpi.healthy - base
            moved = new - base
        else:
            gap = base - kpi.healthy
            moved = base - new
        if gap > 1e-9:
            closed = moved / gap
            return max(0.0, min(100.0, closed * 100)), round(closed * 100, 1)
        # Already at/above healthy: reward relative improvement.
        rel = moved / abs(base) if base else 0.0
        return max(0.0, min(100.0, rel * 500)), None
    if kpi.id in ("revenue", "one_off_cash") and b.revenue > 0:
        change = (sim["one_off_cash"] if kpi.id == "one_off_cash" else (sim["revenue"] - b.revenue)) / b.revenue * 100
        return max(0.0, min(100.0, change * 12)), None
    if b.revenue > 0:
        return max(0.0, min(100.0, sim["profit_delta"] / b.revenue * 100 * 15)), None
    return 0.0, None


def _weights(severity: str) -> Dict[str, float]:
    if severity == "high":
        return {"impact": 0.45, "speed": 0.25, "ease": 0.15, "safety": 0.15}
    return {"impact": 0.40, "speed": 0.15, "ease": 0.20, "safety": 0.25}


def _kpi_value(kpi: KpiSpec, values: Dict[str, Any]) -> Optional[float]:
    v = values.get(kpi.id)
    return None if v is None else float(v)


def _missing_data(opt: OptionSpec, b: Baseline) -> Optional[str]:
    """What the option relies on that isn't in the data, if anything."""
    if opt.levers.collect_days > 0 and not b.has_receivables:
        return "receivables"
    if opt.levers.inventory_days > 0 and not b.has_inventory:
        return "inventory"
    return None


def _supported_options(spec_options: List[OptionSpec], b: Baseline) -> Tuple[List[OptionSpec], List[str]]:
    """Drop options built on data the business didn't report (keep at least two)."""
    supported = [o for o in spec_options if _missing_data(o, b) is None]
    if len(supported) >= 2:
        return supported, []
    caveats = sorted({m for o in spec_options if (m := _missing_data(o, b))})
    return list(spec_options), [
        f"Your data has no {m} figure, so options that release cash from {m} rest on assumptions — check them first."
        for m in caveats
    ]


def plan_issue(
    *,
    issue_id: str,
    source: str,
    title: str,
    description: str,
    severity: str,
    category: str,
    baseline: Baseline,
) -> Dict[str, Any]:
    spec = CATEGORIES.get(category) or CATEGORIES["profitability"]
    kpi = spec.kpi
    base_vals = baseline_kpis(baseline)
    base_kpi = _kpi_value(kpi, base_vals)
    # Cash KPIs fall back to operating cash flow when free cash flow is missing.
    if kpi.id == "free_cash_flow" and base_kpi is None and baseline.ocf is not None:
        kpi = KpiSpec("operating_cash_flow", "Operating cash flow (first year)", "currency", "higher", 0.0, kpi.healthy_text)
        base_kpi = baseline.ocf

    weights = _weights(severity)
    spec_options, data_caveats = _supported_options(spec.options, baseline)
    options: List[Dict[str, Any]] = []
    for opt in spec_options:
        sim = simulate(baseline, opt.levers)
        if kpi.id in ("free_cash_flow", "operating_cash_flow") and base_kpi is not None:
            new_kpi: Optional[float] = base_kpi + sim["first_year_cash"]
        else:
            new_kpi = _kpi_value(kpi, sim)
        impact, closed = _impact_score(kpi, base_kpi, new_kpi, baseline, sim)
        speed = max(20.0, min(100.0, 100 - (opt.levers.ramp_months - 1) * 9))
        ease = (_SCORE[opt.effort] + _SCORE[opt.cost]) / 2
        safety = float(_SCORE[opt.risk])
        overall = impact * weights["impact"] + speed * weights["speed"] + ease * weights["ease"] + safety * weights["safety"]
        points, payback = timeline(baseline, opt.levers, sim)
        options.append({
            "id": opt.key,
            "title": opt.title,
            "summary": opt.summary,
            "steps": opt.steps,
            "assumptions": opt.assumptions,
            "downside": opt.downside,
            "effort": opt.effort,
            "cost": opt.cost,
            "risk": opt.risk,
            "timeframe_months": opt.levers.ramp_months,
            "kpi_after": new_kpi,
            "gap_closed_pct": closed,
            "projected": {k: (None if v is None else round(v, 4)) for k, v in sim.items()},
            "scores": {"impact": round(impact), "speed": round(speed), "ease": round(ease), "safety": round(safety), "overall": round(overall, 1)},
            "payback_month": payback,
            "timeline": points,
        })

    best = max(options, key=lambda o: o["scores"]["overall"])
    runner = max((o for o in options if o is not best), key=lambda o: o["scores"]["overall"], default=None)

    combined = None
    if runner is not None:
        lv = next(o.levers for o in spec_options if o.key == best["id"]).merged(next(o.levers for o in spec_options if o.key == runner["id"]))
        sim = simulate(baseline, lv)
        new_kpi = base_kpi + sim["first_year_cash"] if kpi.id in ("free_cash_flow", "operating_cash_flow") and base_kpi is not None else _kpi_value(kpi, sim)
        points, payback = timeline(baseline, lv, sim)
        combined = {
            "title": f"{best['title']} + {runner['title']}",
            "option_ids": [best["id"], runner["id"]],
            "kpi_after": new_kpi,
            "projected": {k: (None if v is None else round(v, 4)) for k, v in sim.items()},
            "payback_month": payback,
            "timeline": points,
        }

    why = _recommendation_reason(best, kpi, base_kpi, baseline)
    outlook = _plan_outlook(kpi, best, combined, baseline)
    if outlook["message"]:
        why = f"{why} {outlook['message']}"
    return {
        "id": issue_id,
        "source": source,
        "title": title,
        "description": description if description and description.strip() != title.strip() else "",
        "severity": severity,
        "category": category,
        "category_label": spec.label,
        "duplicate_of": None,
        "kpi": {
            "id": kpi.id,
            "label": kpi.label,
            "unit": kpi.unit,
            "direction": kpi.direction,
            "current": base_kpi,
            "healthy": kpi.healthy,
            "healthy_text": kpi.healthy_text,
        },
        "explanation": {
            "what": spec.what.format(value=_fmt_kpi(base_kpi, kpi.unit)),
            "why_it_matters": spec.why,
            "causes": spec.causes,
            "if_ignored": spec.if_ignored,
        },
        "options": options,
        "recommended": best["id"],
        "recommendation": {
            "why": why,
            "first_steps": best["steps"],
            "watch": spec.watch,
            "pair_with": runner["id"] if runner else None,
        },
        "combined": combined,
        "outlook": outlook,
        "data_caveats": data_caveats,
    }


def _plan_outlook(kpi: KpiSpec, best: Dict[str, Any], combined: Optional[Dict[str, Any]], b: Baseline) -> Dict[str, Any]:
    """Say plainly whether the best combination reaches a healthy level."""
    plan = combined or best
    after = plan.get("kpi_after")
    reaches: Optional[bool] = None
    if kpi.healthy is not None and after is not None:
        reaches = after >= kpi.healthy if kpi.direction == "higher" else after <= kpi.healthy
    profit_after = (plan.get("projected") or {}).get("net_profit")
    still_loss = profit_after is not None and profit_after < 0 and kpi.id in ("net_margin", "equity_12m", "runway_months")

    message = ""
    label = "Combined, these options" if combined else "This option"
    if still_loss:
        message = (
            f"{label} still leave a loss of about {_fmt_money(-profit_after)} {b.basis}, so they won't fix the "
            "problem on their own: a deeper restructuring, new funding or both are needed."
        )
    elif reaches is False:
        message = (
            f"{label} take {kpi.label.lower()} to about {_fmt_kpi(after, kpi.unit)}, still short of the healthy "
            f"level ({_fmt_kpi(kpi.healthy, kpi.unit)}); plan further steps."
        )
    return {"reaches_healthy": reaches, "kpi_after_plan": after, "still_loss_making": still_loss, "message": message}


def _recommendation_reason(best: Dict[str, Any], kpi: KpiSpec, base_kpi: Optional[float], b: Baseline) -> str:
    parts = [f"“{best['title']}” gives the best balance of impact, speed and risk."]
    after = best["kpi_after"]
    if base_kpi is not None and after is not None:
        parts.append(f"It moves {kpi.label.lower()} from {_fmt_kpi(base_kpi, kpi.unit)} to about {_fmt_kpi(after, kpi.unit)}")
        if best["gap_closed_pct"] is not None and best["gap_closed_pct"] > 0:
            parts[-1] += f", closing about {min(best['gap_closed_pct'], 100):.0f}% of the gap to a healthy level."
        else:
            parts[-1] += "."
    delta = best["projected"].get("profit_delta") or 0
    if abs(delta) >= 1:
        parts.append(f"Estimated profit impact: {'+' if delta > 0 else ''}{_fmt_money(delta)} {b.basis}.")
    parts.append(f"Full effect in about {best['timeframe_months']} month(s), with {best['risk']} execution risk.")
    return " ".join(parts)


def build_solution_plans(analysis: Dict[str, Any]) -> Dict[str, Any]:
    """Plans for every weakness and risk in ``analysis``, sorted high → low severity."""
    baseline = build_baseline(analysis)
    issues: List[Dict[str, Any]] = []
    seen: Dict[Tuple[str, str], str] = {}

    for i, text in enumerate(analysis.get("weaknesses") or []):
        if not isinstance(text, str) or not text.strip():
            continue
        category = classify(text)
        plan = plan_issue(
            issue_id=f"weakness-{i}", source="weakness", title=text.strip(), description="",
            severity=weakness_severity(text, category), category=category, baseline=baseline,
        )
        n = _first_number(text)
        key = (category, f"{n:.1f}" if n is not None else text.lower())
        if key in seen:
            plan["duplicate_of"] = seen[key]
        else:
            seen[key] = plan["id"]
        issues.append(plan)

    for i, risk in enumerate(analysis.get("risks") or []):
        if not isinstance(risk, dict):
            continue
        title = str(risk.get("title") or "").strip()
        desc = str(risk.get("description") or "").strip()
        if not title:
            continue
        severity = str(risk.get("severity") or "medium").lower()
        if severity not in _SEVERITY_RANK:
            severity = "medium"
        issues.append(plan_issue(
            issue_id=f"risk-{i}", source="risk", title=title, description=desc,
            severity=severity, category=classify(f"{title} {desc}"), baseline=baseline,
        ))

    # Survival issues first: no other fix matters if the cash runs out.
    issues.sort(key=lambda it: (
        _SEVERITY_RANK.get(it["severity"], 1),
        it["category"] not in _SURVIVAL_CATEGORIES,
        it["source"] != "risk",
    ))
    # Several weaknesses / risks often describe one problem ("net loss",
    # "negative margin", "grade F"...). Keep the first as the plan and mark
    # the rest as duplicates so the same three options aren't shown five times.
    # Grouping stays within one source: weaknesses and risks are shown on
    # separate tabs, and a weakness hidden behind a risk would leave the
    # Weaknesses tab empty.
    leaders: Dict[Tuple[str, str, Tuple[str, ...]], str] = {}
    for it in issues:
        group = (it["source"], it["kpi"]["id"], tuple(sorted(o["id"] for o in it["options"])))
        if it["duplicate_of"] is None and group in leaders:
            it["duplicate_of"] = leaders[group]
        leaders.setdefault(group, it["id"])
    return {
        "basis": baseline.basis,
        "months": baseline.months,
        "baseline": {k: (None if v is None else round(v, 4)) for k, v in baseline_kpis(baseline).items()},
        "notes": baseline.notes,
        "disclaimer": DISCLAIMER,
        "issues": issues,
    }
