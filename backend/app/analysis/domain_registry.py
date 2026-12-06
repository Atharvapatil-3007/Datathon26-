"""Business domain registry for FinSight's domain-specific financial intelligence engine.

Defines the 8 supported industry domains, their subcategories, industry terminology,
required/optional canonical financial fields, KPI metadata, and column-matching patterns.
New industries can be registered here without modifying the core orchestrator.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Pattern, Tuple


class BusinessDomain(str, Enum):
    REAL_ESTATE = "real_estate"
    RETAIL = "retail"
    MANUFACTURING = "manufacturing"
    IT_SERVICES = "it_services"
    HEALTHCARE = "healthcare"
    HOSPITALITY = "hospitality"
    TRADING = "trading"
    GENERAL_BUSINESS = "general_business"


@dataclass(frozen=True)
class SubcategoryInfo:
    id: str
    name: str
    description: str = ""

    def to_dict(self) -> Dict[str, str]:
        return {"id": self.id, "name": self.name, "description": self.description}


@dataclass(frozen=True)
class CanonicalFieldDef:
    field_id: str
    display_name: str
    data_type: str  # "currency" | "count" | "percent" | "area" | "text" | "date" | "ratio"
    required: bool = False
    patterns: Tuple[Pattern[str], ...] = field(default_factory=tuple)
    exclude: Tuple[Pattern[str], ...] = field(default_factory=tuple)
    description: str = ""
    expected_classes: Tuple[str, ...] = ("numerical",)

    def to_dict(self) -> Dict[str, object]:
        return {
            "field_id": self.field_id,
            "display_name": self.display_name,
            "data_type": self.data_type,
            "required": self.required,
            "description": self.description,
            "expected_classes": list(self.expected_classes),
        }


@dataclass(frozen=True)
class DomainDefinition:
    domain_id: BusinessDomain
    display_name: str
    description: str
    subcategories: Tuple[SubcategoryInfo, ...]
    fields: Dict[str, CanonicalFieldDef]
    terminology: Dict[str, str]
    kpi_names: Tuple[str, ...]
    health_weights: Dict[str, float]

    @property
    def required_fields(self) -> List[str]:
        return [fid for fid, f in self.fields.items() if f.required]

    @property
    def optional_fields(self) -> List[str]:
        return [fid for fid, f in self.fields.items() if not f.required]

    def to_dict(self) -> Dict[str, object]:
        return {
            "domain_id": self.domain_id.value,
            "display_name": self.display_name,
            "description": self.description,
            "subcategories": [s.to_dict() for s in self.subcategories],
            "required_fields": [self.fields[f].to_dict() for f in self.required_fields],
            "optional_fields": [self.fields[f].to_dict() for f in self.optional_fields],
            "terminology": dict(self.terminology),
            "kpi_names": list(self.kpi_names),
        }


def _pat(*terms: str) -> Tuple[Pattern[str], ...]:
    compiled: List[Pattern[str]] = []
    for t in terms:
        parts = re.split(r"\s+", t.strip())
        joined = r"[\s_\-\/]*".join(re.escape(p) for p in parts)
        compiled.append(re.compile(rf"(?:^|[\s_\-\/]){joined}(?:$|[\s_\-\/])", re.IGNORECASE))
    return tuple(compiled)


def _common_financial_fields() -> Dict[str, CanonicalFieldDef]:
    """Shared financial statement fields reused across domains."""
    return {
        "period_date": CanonicalFieldDef(
            "period_date",
            "Period / Date",
            "date",
            required=False,
            patterns=_pat("period date", "date", "month", "quarter", "year", "fiscal year", "fy", "reporting period", "transaction date"),
            exclude=_pat("due date", "completion date", "start date", "end date"),
            description="Reporting period or transaction date",
            expected_classes=("date", "datetime", "categorical", "numerical"),
        ),
        "revenue": CanonicalFieldDef(
            "revenue",
            "Revenue",
            "currency",
            required=True,
            patterns=_pat("revenue", "total revenue", "net revenue", "gross revenue", "total sales", "sales", "turnover", "top line"),
            exclude=_pat("revenue growth", "sales growth", "booking revenue", "realized revenue", "cost of sales", "revenue per", "recurring revenue", "mrr", "arr"),
            description="Total recognized or billed sales revenue",
        ),
        "cogs": CanonicalFieldDef(
            "cogs",
            "Direct Costs / COGS",
            "currency",
            required=False,
            patterns=_pat("cogs", "cost of goods sold", "cost of goods", "cost of sales", "cost of revenue", "cost of revenues", "direct costs", "direct cost"),
            description="Direct costs attributable to goods or services sold",
        ),
        "gross_profit": CanonicalFieldDef(
            "gross_profit",
            "Gross Profit",
            "currency",
            required=False,
            patterns=_pat("gross profit"),
            exclude=_pat("gross profit margin", "gross margin"),
            description="Revenue minus direct costs",
        ),
        "operating_expenses": CanonicalFieldDef(
            "operating_expenses",
            "Operating Expenses",
            "currency",
            required=False,
            patterns=_pat("operating expenses", "operating expense", "opex", "sga"),
            description="Operating overhead expenses",
        ),
        "total_expenses": CanonicalFieldDef(
            "total_expenses",
            "Total Expenses",
            "currency",
            required=False,
            patterns=_pat("total expenses", "total expenditure", "total cost", "total costs", "all expenses"),
            exclude=_pat("estimated total cost", "estimated project cost", "maintenance"),
            description="Total business or project expenditure",
        ),
        "net_profit": CanonicalFieldDef(
            "net_profit",
            "Net Profit",
            "currency",
            required=False,
            patterns=_pat("net profit", "net income", "profit after tax", "pat", "net earnings"),
            exclude=_pat("net profit margin", "net margin"),
            description="Bottom-line profit after all expenses",
        ),
        "cash": CanonicalFieldDef(
            "cash",
            "Cash & Equivalents",
            "currency",
            required=False,
            patterns=_pat("cash", "cash balance", "cash on hand", "cash and equivalents", "available cash"),
            exclude=_pat("cash flow", "free cash flow", "operating cash flow", "cash inflow", "cash outflow"),
            description="Available cash balance",
        ),
        "operating_cash_flow": CanonicalFieldDef(
            "operating_cash_flow",
            "Operating Cash Flow",
            "currency",
            required=False,
            patterns=_pat("operating cash flow", "cash flow from operations", "cfo", "net cash flow"),
            description="Net cash generated by operations",
        ),
        "debt": CanonicalFieldDef(
            "debt",
            "Total Debt / Borrowings",
            "currency",
            required=False,
            patterns=_pat("debt", "total debt", "borrowings", "loans payable", "loan balance", "debt outstanding"),
            exclude=_pat("debt to equity", "loan repayment", "loan repayments", "debtor"),
            description="Outstanding debt and borrowings",
        ),
        "interest_expense": CanonicalFieldDef(
            "interest_expense",
            "Interest & Financing Cost",
            "currency",
            required=False,
            patterns=_pat("interest expense", "interest cost", "finance cost", "financing cost", "interest paid", "interest payment", "interest payments"),
            exclude=_pat("net interest income", "interest coverage", "interest rate"),
            description="Interest and financing expenditure",
        ),
        "assets": CanonicalFieldDef(
            "assets",
            "Total Assets",
            "currency",
            required=False,
            patterns=_pat("total assets", "assets"),
            exclude=_pat("current assets", "fixed assets", "asset turnover", "return on assets"),
            description="Total balance-sheet assets",
        ),
        "current_assets": CanonicalFieldDef(
            "current_assets",
            "Current Assets",
            "currency",
            required=False,
            patterns=_pat("current assets"),
            description="Short-term assets convertible within one year",
        ),
        "current_liabilities": CanonicalFieldDef(
            "current_liabilities",
            "Current Liabilities",
            "currency",
            required=False,
            patterns=_pat("current liabilities"),
            description="Short-term obligations due within one year",
        ),
        "liabilities": CanonicalFieldDef(
            "liabilities",
            "Total Liabilities",
            "currency",
            required=False,
            patterns=_pat("total liabilities", "liabilities"),
            exclude=_pat("current liabilities", "supplier liabilities"),
            description="Total liabilities",
        ),
        "equity": CanonicalFieldDef(
            "equity",
            "Equity / Capital",
            "currency",
            required=False,
            patterns=_pat("equity", "shareholders equity", "total equity", "net worth", "owner capital"),
            exclude=_pat("debt to equity", "return on equity"),
            description="Shareholders' or owner's equity",
        ),
        "receivables": CanonicalFieldDef(
            "receivables",
            "Accounts Receivable",
            "currency",
            required=False,
            patterns=_pat("receivables", "accounts receivable", "trade receivables", "debtors"),
            description="Customer receivables outstanding",
        ),
        "payables": CanonicalFieldDef(
            "payables",
            "Accounts Payable",
            "currency",
            required=False,
            patterns=_pat("payables", "accounts payable", "trade payables", "creditors"),
            description="Amounts owed to suppliers/vendors",
        ),
        "working_capital": CanonicalFieldDef(
            "working_capital",
            "Working Capital",
            "currency",
            required=False,
            patterns=_pat("working capital"),
            description="Current assets minus current liabilities",
        ),
    }


def _real_estate_fields() -> Dict[str, CanonicalFieldDef]:
    base = _common_financial_fields()
    base["revenue"] = CanonicalFieldDef(
        "revenue",
        "Total Project / Sales Revenue",
        "currency",
        required=True,
        patterns=_pat(
            "total sales", "property sales", "sales revenue", "project revenue",
            "total revenue", "revenue", "sales value", "sale value",
        ),
        exclude=_pat("booking revenue", "realized revenue", "revenue growth", "revenue per"),
        description="Total property sales or project revenue",
    )
    re_fields = {
        "project_name": CanonicalFieldDef(
            "project_name",
            "Project Name",
            "text",
            required=False,
            patterns=_pat("project name", "project", "site name", "development name", "property name", "tower"),
            exclude=_pat("project cost", "project revenue", "project id"),
            description="Construction or real estate project identifier",
            expected_classes=("categorical", "text", "id"),
        ),
        "property_sales_revenue": CanonicalFieldDef(
            "property_sales_revenue",
            "Property Sales Revenue",
            "currency",
            required=False,
            patterns=_pat("property sales", "property sales revenue", "unit sales revenue"),
            description="Revenue specifically from property/unit sales",
        ),
        "booking_revenue": CanonicalFieldDef(
            "booking_revenue",
            "Booking Revenue",
            "currency",
            required=False,
            patterns=_pat("booking revenue", "booked revenue", "total bookings", "booking value", "bookings value"),
            description="Gross value of property bookings",
        ),
        "realized_revenue": CanonicalFieldDef(
            "realized_revenue",
            "Realized / Recognized Revenue",
            "currency",
            required=False,
            patterns=_pat("realized revenue", "recognized revenue", "recognised revenue"),
            description="Revenue recognized based on milestones/handover",
        ),
        "collected_cash": CanonicalFieldDef(
            "collected_cash",
            "Collected Cash / Amount Received",
            "currency",
            required=False,
            patterns=_pat("amount received", "cash collected", "collected cash", "collections", "customer collections", "cash inflow", "cash inflows", "receipts"),
            description="Actual cash received from property buyers",
        ),
        "pending_customer_payments": CanonicalFieldDef(
            "pending_customer_payments",
            "Pending Customer Payments",
            "currency",
            required=False,
            patterns=_pat("pending customer payments", "pending payments", "customer outstanding", "outstanding receivables", "balance receivable", "due from customers"),
            description="Contracted customer payments not yet collected",
        ),
        "land_cost": CanonicalFieldDef(
            "land_cost",
            "Land Acquisition Cost",
            "currency",
            required=False,
            patterns=_pat("land cost", "land acquisition cost", "land acquisition", "plot cost", "site acquisition"),
            description="Cost of acquiring land / development rights",
        ),
        "construction_cost": CanonicalFieldDef(
            "construction_cost",
            "Construction Cost",
            "currency",
            required=False,
            patterns=_pat("construction cost", "building cost", "civil cost", "construction expense", "construction expenditure"),
            exclude=_pat("estimated construction", "cost per sq"),
            description="Direct construction and building expenditure",
        ),
        "material_cost": CanonicalFieldDef(
            "material_cost",
            "Material Cost",
            "currency",
            required=False,
            patterns=_pat("material cost", "materials cost", "raw material cost", "cement steel cost", "material expense"),
            description="Cost of construction materials",
        ),
        "labour_cost": CanonicalFieldDef(
            "labour_cost",
            "Labour Cost",
            "currency",
            required=False,
            patterns=_pat("labour cost", "labor cost", "labour expense", "labor expense", "contractor labour", "manpower cost"),
            description="Construction workforce and labour costs",
        ),
        "architect_consultant_fees": CanonicalFieldDef(
            "architect_consultant_fees",
            "Architect & Consultant Fees",
            "currency",
            required=False,
            patterns=_pat("architect fee", "architect fees", "consultant fee", "consultant fees", "architect and consultant", "design fee"),
            description="Architectural, structural, and engineering consultancy fees",
        ),
        "approval_legal_cost": CanonicalFieldDef(
            "approval_legal_cost",
            "Government Approval & Legal Costs",
            "currency",
            required=False,
            patterns=_pat("approval cost", "legal cost", "legal fees", "government approval", "rera", "permit fee", "stamp duty", "statutory fee"),
            description="Regulatory approvals, permits, and legal expenses",
        ),
        "marketing_brokerage_cost": CanonicalFieldDef(
            "marketing_brokerage_cost",
            "Marketing & Brokerage Expenses",
            "currency",
            required=False,
            patterns=_pat("marketing cost", "marketing expense", "brokerage", "commission", "advertising", "marketing and brokerage"),
            description="Sales marketing, advertising, and channel partner brokerage",
        ),
        "admin_expenses": CanonicalFieldDef(
            "admin_expenses",
            "Administrative Expenses",
            "currency",
            required=False,
            patterns=_pat("admin expense", "admin expenses", "administrative expense", "administrative expenses", "office overhead"),
            description="General and administrative overhead",
        ),
        "maintenance_other_cost": CanonicalFieldDef(
            "maintenance_other_cost",
            "Maintenance & Other Project Expenses",
            "currency",
            required=False,
            patterns=_pat("maintenance cost", "maintenance expense", "other project expenses", "misc project cost", "facility maintenance"),
            description="Post-construction maintenance and miscellaneous project costs",
        ),
        "estimated_cost": CanonicalFieldDef(
            "estimated_cost",
            "Estimated Project Cost",
            "currency",
            required=False,
            patterns=_pat("estimated cost", "estimated project cost", "budgeted cost", "project budget", "estimated expenditure"),
            description="Originally budgeted / estimated total project cost",
        ),
        "actual_expenditure": CanonicalFieldDef(
            "actual_expenditure",
            "Actual Project Expenditure",
            "currency",
            required=False,
            patterns=_pat("actual expenditure", "actual cost", "actual spent", "cost incurred", "total spent"),
            description="Total actual project expenditure incurred to date",
        ),
        "total_units": CanonicalFieldDef(
            "total_units",
            "Total Units",
            "count",
            required=False,
            patterns=_pat("total units", "units total", "no of units", "number of units", "total flats", "total apartments"),
            description="Total saleable units in the project",
        ),
        "units_sold": CanonicalFieldDef(
            "units_sold",
            "Units Sold",
            "count",
            required=False,
            patterns=_pat("units sold", "sold units", "flats sold", "booked units"),
            description="Number of units sold or booked",
        ),
        "units_remaining": CanonicalFieldDef(
            "units_remaining",
            "Units Remaining / Unsold",
            "count",
            required=False,
            patterns=_pat("units remaining", "unsold units", "remaining units", "available units", "inventory units"),
            description="Unsold units available for sale",
        ),
        "total_sqft": CanonicalFieldDef(
            "total_sqft",
            "Total Area (Sq Ft)",
            "area",
            required=False,
            patterns=_pat("total sqft", "total sq ft", "saleable area", "built up area", "area sqft", "sqft", "square feet", "carpet area"),
            exclude=_pat("sold sqft", "per sqft", "per sq ft"),
            description="Total saleable or built-up square footage",
        ),
        "sold_sqft": CanonicalFieldDef(
            "sold_sqft",
            "Sold Area (Sq Ft)",
            "area",
            required=False,
            patterns=_pat("sold sqft", "sold sq ft", "sold area"),
            description="Square footage sold to buyers",
        ),
        "completion_pct": CanonicalFieldDef(
            "completion_pct",
            "Project Completion (%)",
            "percent",
            required=False,
            patterns=_pat("completion percentage", "completion pct", "project completion", "percent complete", "construction progress", "progress pct"),
            description="Reported physical construction completion percentage",
        ),
        "contractor_payments": CanonicalFieldDef(
            "contractor_payments",
            "Payments to Contractors",
            "currency",
            required=False,
            patterns=_pat("contractor payments", "payment to contractors", "paid to contractors", "subcontractor payments"),
            description="Cash paid to contractors and subcontractors",
        ),
        "supplier_liabilities": CanonicalFieldDef(
            "supplier_liabilities",
            "Supplier Liabilities",
            "currency",
            required=False,
            patterns=_pat("supplier liabilities", "vendor payables", "contractor payable", "supplier dues"),
            description="Outstanding liabilities owed to material suppliers and contractors",
        ),
        "loan_repayments": CanonicalFieldDef(
            "loan_repayments",
            "Loan Repayments",
            "currency",
            required=False,
            patterns=_pat("loan repayment", "loan repayments", "debt repayment", "principal repaid"),
            description="Principal repayments on construction/project loans",
        ),
        "planned_investment": CanonicalFieldDef(
            "planned_investment",
            "New Project / Planned Investment",
            "currency",
            required=False,
            patterns=_pat("initial investment", "planned investment", "required investment", "new project investment", "capital required"),
            description="Capital required for a proposed project or land purchase",
        ),
        "expected_revenue": CanonicalFieldDef(
            "expected_revenue",
            "Expected Project Revenue",
            "currency",
            required=False,
            patterns=_pat("expected revenue", "projected revenue", "estimated sales value", "expected selling revenue"),
            description="Projected revenue for a planned or ongoing project",
        ),
        "discount_rate": CanonicalFieldDef(
            "discount_rate",
            "Discount Rate / Cost of Capital (%)",
            "percent",
            required=False,
            patterns=_pat("discount rate", "cost of capital", "wacc", "hurdle rate"),
            description="Required rate of return for NPV/IRR checks",
        ),
    }
    base.update(re_fields)
    return base


def _retail_fields() -> Dict[str, CanonicalFieldDef]:
    f = _common_financial_fields()
    f.update({
        "store_name": CanonicalFieldDef("store_name", "Store / Branch", "text", False, _pat("store", "store name", "branch", "outlet", "location"), expected_classes=("categorical", "text")),
        "product_name": CanonicalFieldDef("product_name", "Product / Category", "text", False, _pat("product", "product name", "sku", "category", "item"), expected_classes=("categorical", "text")),
        "inventory": CanonicalFieldDef("inventory", "Inventory Value", "currency", False, _pat("inventory", "stock value", "closing stock", "inventory value")),
        "transactions": CanonicalFieldDef("transactions", "Transactions / Footfall", "count", False, _pat("transactions", "orders", "bills", "invoices", "receipts count")),
        "customers": CanonicalFieldDef("customers", "Customers", "count", False, _pat("customers", "customer count", "buyers")),
        "marketing_spend": CanonicalFieldDef("marketing_spend", "Marketing Spend", "currency", False, _pat("marketing", "marketing spend", "ad spend", "acquisition cost")),
        "new_customers": CanonicalFieldDef("new_customers", "New Customers Acquired", "count", False, _pat("new customers", "acquired customers")),
        "stock_age_days": CanonicalFieldDef("stock_age_days", "Stock Age (Days)", "count", False, _pat("stock age", "inventory age", "days in stock", "ageing days")),
    })
    return f


def _manufacturing_fields() -> Dict[str, CanonicalFieldDef]:
    f = _common_financial_fields()
    f.update({
        "plant_name": CanonicalFieldDef("plant_name", "Plant / Line / Product", "text", False, _pat("plant", "factory", "line", "product", "sku"), expected_classes=("categorical", "text")),
        "raw_material_cost": CanonicalFieldDef("raw_material_cost", "Raw Material Cost", "currency", False, _pat("raw material", "raw material cost", "material cost", "materials")),
        "labour_cost": CanonicalFieldDef("labour_cost", "Direct Labour Cost", "currency", False, _pat("labour cost", "labor cost", "direct labour", "direct labor", "wages")),
        "manufacturing_overhead": CanonicalFieldDef("manufacturing_overhead", "Manufacturing Overhead", "currency", False, _pat("manufacturing overhead", "factory overhead", "production overhead", "overhead")),
        "units_produced": CanonicalFieldDef("units_produced", "Units Produced", "count", False, _pat("units produced", "production volume", "output units", "quantity produced")),
        "capacity_units": CanonicalFieldDef("capacity_units", "Installed Capacity (Units)", "count", False, _pat("capacity", "max capacity", "installed capacity", "rated capacity")),
        "capacity_utilization_pct": CanonicalFieldDef("capacity_utilization_pct", "Capacity Utilization (%)", "percent", False, _pat("capacity utilization", "utilization pct", "plant utilization")),
        "scrap_cost": CanonicalFieldDef("scrap_cost", "Scrap & Wastage Cost", "currency", False, _pat("scrap", "wastage", "scrap cost", "waste cost", "defect cost")),
        "scrap_units": CanonicalFieldDef("scrap_units", "Scrap / Defective Units", "count", False, _pat("scrap units", "defective units", "rejected units", "waste units")),
        "inventory": CanonicalFieldDef("inventory", "Inventory", "currency", False, _pat("inventory", "stock", "wip inventory", "finished goods")),
    })
    return f


def _it_services_fields() -> Dict[str, CanonicalFieldDef]:
    f = _common_financial_fields()
    f.update({
        "project_or_client": CanonicalFieldDef("project_or_client", "Client / Project", "text", False, _pat("client", "customer name", "account", "project"), expected_classes=("categorical", "text")),
        "recurring_revenue": CanonicalFieldDef("recurring_revenue", "Recurring Revenue", "currency", False, _pat("recurring revenue", "subscription revenue", "retainer revenue")),
        "mrr": CanonicalFieldDef("mrr", "Monthly Recurring Revenue (MRR)", "currency", False, _pat("mrr", "monthly recurring revenue")),
        "arr": CanonicalFieldDef("arr", "Annual Recurring Revenue (ARR)", "currency", False, _pat("arr", "annual recurring revenue")),
        "customers": CanonicalFieldDef("customers", "Active Customers", "count", False, _pat("customers", "active customers", "clients", "customer accounts", "active accounts", "client accounts")),
        "churned_customers": CanonicalFieldDef("churned_customers", "Churned Customers", "count", False, _pat("churned customers", "lost customers", "churn count")),
        "churn_rate_pct": CanonicalFieldDef("churn_rate_pct", "Churn Rate (%)", "percent", False, _pat("churn rate", "churn pct", "logo churn", "revenue churn")),
        "retention_rate_pct": CanonicalFieldDef("retention_rate_pct", "Retention Rate (%)", "percent", False, _pat("retention rate", "customer retention", "nrr")),
        "billable_hours": CanonicalFieldDef("billable_hours", "Billable Hours", "count", False, _pat("billable hours", "billed hours")),
        "available_hours": CanonicalFieldDef("available_hours", "Available Capacity Hours", "count", False, _pat("available hours", "capacity hours", "total hours")),
        "employee_utilization_pct": CanonicalFieldDef("employee_utilization_pct", "Employee Utilization (%)", "percent", False, _pat("utilization", "employee utilization", "billable utilization")),
        "employees": CanonicalFieldDef("employees", "Employees / Engineers", "count", False, _pat("employees", "headcount", "engineers", "consultants", "staff")),
    })
    return f


def _healthcare_fields() -> Dict[str, CanonicalFieldDef]:
    f = _common_financial_fields()
    f.update({
        "department": CanonicalFieldDef("department", "Department / Specialty", "text", False, _pat("department", "specialty", "ward", "clinic", "unit"), expected_classes=("categorical", "text")),
        "patients": CanonicalFieldDef("patients", "Patient Visits / Admissions", "count", False, _pat("patients", "patient count", "admissions", "visits", "opd", "ipd")),
        "staff_cost": CanonicalFieldDef("staff_cost", "Medical & Staff Cost", "currency", False, _pat("staff cost", "doctor fees", "payroll", "salaries", "nursing cost")),
        "beds_occupied": CanonicalFieldDef("beds_occupied", "Occupied Bed-Days / Beds", "count", False, _pat("beds occupied", "occupied beds", "occupied bed days")),
        "beds_available": CanonicalFieldDef("beds_available", "Available Bed-Days / Beds", "count", False, _pat("total beds", "available beds", "bed capacity", "available bed days")),
        "bed_occupancy_pct": CanonicalFieldDef("bed_occupancy_pct", "Bed Occupancy (%)", "percent", False, _pat("bed occupancy", "occupancy rate")),
        "treatment_cost": CanonicalFieldDef("treatment_cost", "Direct Treatment / Clinical Cost", "currency", False, _pat("treatment cost", "clinical cost", "consumables", "pharmacy cost")),
    })
    return f


def _hospitality_fields() -> Dict[str, CanonicalFieldDef]:
    f = _common_financial_fields()
    f.update({
        "department": CanonicalFieldDef("department", "Department / Property", "text", False, _pat("department", "property", "hotel", "outlet", "segment"), expected_classes=("categorical", "text")),
        "rooms_sold": CanonicalFieldDef("rooms_sold", "Rooms Sold / Occupied Nights", "count", False, _pat("rooms sold", "occupied rooms", "room nights sold")),
        "rooms_available": CanonicalFieldDef("rooms_available", "Available Rooms / Room Nights", "count", False, _pat("available rooms", "total rooms", "room capacity", "room nights available")),
        "occupancy_rate_pct": CanonicalFieldDef("occupancy_rate_pct", "Occupancy Rate (%)", "percent", False, _pat("occupancy", "occupancy rate", "room occupancy")),
        "adr": CanonicalFieldDef("adr", "Average Daily Rate (ADR)", "currency", False, _pat("adr", "average daily rate", "room rate")),
        "guests": CanonicalFieldDef("guests", "Guests / Covers", "count", False, _pat("guests", "guest count", "covers", "visitors")),
        "room_revenue": CanonicalFieldDef("room_revenue", "Room Revenue", "currency", False, _pat("room revenue", "accommodation revenue")),
        "season": CanonicalFieldDef("season", "Season", "text", False, _pat("season", "quarter", "peak season"), expected_classes=("categorical", "text")),
    })
    return f


def _trading_fields() -> Dict[str, CanonicalFieldDef]:
    f = _common_financial_fields()
    f.update({
        "supplier_name": CanonicalFieldDef("supplier_name", "Supplier / Principal", "text", False, _pat("supplier", "supplier name", "vendor", "principal", "brand"), expected_classes=("categorical", "text")),
        "purchase_cost": CanonicalFieldDef("purchase_cost", "Purchase Cost", "currency", False, _pat("purchase cost", "purchases", "procurement cost", "cost of purchases")),
        "sales_realization": CanonicalFieldDef("sales_realization", "Sales Realization / Collections", "currency", False, _pat("sales realization", "collections", "amount realized", "cash collected")),
        "inventory": CanonicalFieldDef("inventory", "Inventory / Stock", "currency", False, _pat("inventory", "stock", "closing inventory")),
    })
    return f


def _general_fields() -> Dict[str, CanonicalFieldDef]:
    return _common_financial_fields()


# ---------------------------------------------------------------------------
# Build the Domain Registry
# ---------------------------------------------------------------------------
def _build_domain_registry() -> Dict[BusinessDomain, DomainDefinition]:
    return {
        BusinessDomain.REAL_ESTATE: DomainDefinition(
            domain_id=BusinessDomain.REAL_ESTATE,
            display_name="Real Estate / Builder / Construction",
            description="Project-wise construction & property development intelligence: land & construction costs, bookings vs realization, cash flow, project performance, and capital investment decisions.",
            subcategories=(
                SubcategoryInfo("residential_builder", "Residential Builder", "Apartments, villas, plotted residential housing projects"),
                SubcategoryInfo("commercial_builder", "Commercial Builder", "Office towers, retail malls, commercial complexes"),
                SubcategoryInfo("real_estate_developer", "Real Estate Developer", "Integrated land acquisition, development, and sales"),
                SubcategoryInfo("construction_contractor", "Construction Contractor", "EPC and contracted civil/infrastructure execution"),
                SubcategoryInfo("property_investment_company", "Property Investment Company", "Income-yielding or capital-appreciation real estate portfolios"),
            ),
            fields=_real_estate_fields(),
            terminology={
                "entity_singular": "Project",
                "entity_plural": "Projects",
                "revenue_term": "Property Sales & Booking Revenue",
                "direct_cost_term": "Land, Construction, Material & Labour Costs",
                "unit_term": "Unit / Sq Ft",
            },
            kpi_names=(
                "Total Project Revenue",
                "Booking vs Realized Revenue",
                "Cash Collection Rate",
                "Gross & Net Profit Margin",
                "Profit per Unit & Sq Ft",
                "Budget Variance / Cost Overrun",
                "Break-even Sales Volume",
                "Project ROI",
            ),
            health_weights={
                "profitability": 0.30,
                "liquidity_cashflow": 0.25,
                "cost_control": 0.20,
                "leverage": 0.15,
                "sales_velocity": 0.10,
            },
        ),
        BusinessDomain.RETAIL: DomainDefinition(
            domain_id=BusinessDomain.RETAIL,
            display_name="Retail Business",
            description="Store & product-level sales growth, gross margin, inventory turnover, stock ageing, and transaction economics.",
            subcategories=(
                SubcategoryInfo("multi_store_retail", "Multi-Store Retail", "Chain of physical retail outlets"),
                SubcategoryInfo("ecommerce_retail", "E-Commerce Retail", "Online D2C or marketplace storefront"),
                SubcategoryInfo("supermarket_grocery", "Supermarket / Grocery", "High-velocity consumer staples"),
                SubcategoryInfo("specialty_retail", "Specialty Retail", "Apparel, electronics, or vertical retail"),
            ),
            fields=_retail_fields(),
            terminology={
                "entity_singular": "Store / Product",
                "entity_plural": "Stores / Products",
                "revenue_term": "Retail Sales",
                "direct_cost_term": "COGS & Merchandise Cost",
                "unit_term": "Transaction",
            },
            kpi_names=(
                "Sales Growth",
                "Gross Margin",
                "Inventory Turnover",
                "Stock Ageing",
                "Average Transaction Value",
                "Customer Acquisition Cost",
                "Store / Product Profitability",
            ),
            health_weights={"profitability": 0.30, "inventory_efficiency": 0.25, "liquidity": 0.20, "leverage": 0.15, "growth": 0.10},
        ),
        BusinessDomain.MANUFACTURING: DomainDefinition(
            domain_id=BusinessDomain.MANUFACTURING,
            display_name="Manufacturing",
            description="Production cost structure, raw material & labour efficiency, capacity utilization, scrap/wastage, and contribution margins.",
            subcategories=(
                SubcategoryInfo("discrete_manufacturing", "Discrete Manufacturing", "Machinery, automotive, electronics, assembled goods"),
                SubcategoryInfo("process_manufacturing", "Process Manufacturing", "Chemicals, steel, textiles, food & beverage"),
                SubcategoryInfo("industrial_equipment", "Industrial Equipment", "Heavy engineering & B2B equipment"),
            ),
            fields=_manufacturing_fields(),
            terminology={
                "entity_singular": "Plant / Line",
                "entity_plural": "Plants / Lines",
                "revenue_term": "Production Sales Revenue",
                "direct_cost_term": "Raw Material, Labour & Factory Overhead",
                "unit_term": "Unit Produced",
            },
            kpi_names=(
                "Cost per Unit",
                "Raw Material & Labour Share",
                "Capacity Utilization",
                "Production Efficiency",
                "Scrap & Wastage Rate",
                "Contribution Margin",
                "Inventory Turnover",
            ),
            health_weights={"profitability": 0.30, "production_efficiency": 0.25, "liquidity": 0.20, "leverage": 0.15, "growth": 0.10},
        ),
        BusinessDomain.IT_SERVICES: DomainDefinition(
            domain_id=BusinessDomain.IT_SERVICES,
            display_name="IT / Software Services",
            description="MRR/ARR, customer retention & churn, employee utilization, project margins, and client concentration risk.",
            subcategories=(
                SubcategoryInfo("saas_product", "SaaS / Software Product", "Subscription recurring software revenue"),
                SubcategoryInfo("it_consulting", "IT Consulting & Services", "Project and T&M software delivery"),
                SubcategoryInfo("managed_services", "Managed Services", "Ongoing SLA & infrastructure retainers"),
            ),
            fields=_it_services_fields(),
            terminology={
                "entity_singular": "Client / Project",
                "entity_plural": "Clients / Projects",
                "revenue_term": "Recurring & Services Revenue",
                "direct_cost_term": "Delivery & Engineering Cost",
                "unit_term": "Client / Seat",
            },
            kpi_names=(
                "MRR & ARR",
                "Recurring Revenue Share",
                "Customer Retention & Churn Rate",
                "Employee Utilization",
                "Operating Margin",
                "Customer Concentration",
                "Project Profitability",
            ),
            health_weights={"profitability": 0.25, "recurring_stability": 0.25, "utilization": 0.20, "liquidity": 0.15, "concentration": 0.15},
        ),
        BusinessDomain.HEALTHCARE: DomainDefinition(
            domain_id=BusinessDomain.HEALTHCARE,
            display_name="Healthcare",
            description="Patient unit economics, department profitability, staff cost ratios, treatment cost, and bed occupancy.",
            subcategories=(
                SubcategoryInfo("hospital_inpatient", "Hospital / Multi-Specialty", "Inpatient & outpatient hospital operations"),
                SubcategoryInfo("clinic_outpatient", "Clinic / Outpatient Chain", "Daycare and specialty clinics"),
                SubcategoryInfo("diagnostics_lab", "Diagnostics & Labs", "Pathology, imaging, and testing centers"),
            ),
            fields=_healthcare_fields(),
            terminology={
                "entity_singular": "Department",
                "entity_plural": "Departments",
                "revenue_term": "Clinical & Patient Revenue",
                "direct_cost_term": "Clinical, Medical Staff & Consumables Cost",
                "unit_term": "Patient",
            },
            kpi_names=(
                "Revenue per Patient",
                "Average Treatment Cost",
                "Staff Cost Ratio",
                "Bed Occupancy Rate",
                "Operating Margin",
                "Department-wise Profitability",
            ),
            health_weights={"profitability": 0.30, "occupancy_utilization": 0.25, "cost_control": 0.20, "liquidity": 0.15, "leverage": 0.10},
        ),
        BusinessDomain.HOSPITALITY: DomainDefinition(
            domain_id=BusinessDomain.HOSPITALITY,
            display_name="Hospitality / Hotels",
            description="Occupancy rate, ADR, RevPAR, seasonal demand swings, guest economics, and department profitability.",
            subcategories=(
                SubcategoryInfo("hotel_resort", "Hotels & Resorts", "Room inventory + F&B + banquets"),
                SubcategoryInfo("restaurant_fnb", "Restaurants & F&B", "Dining and hospitality outlets"),
                SubcategoryInfo("serviced_apartments", "Serviced Apartments", "Extended-stay hospitality"),
            ),
            fields=_hospitality_fields(),
            terminology={
                "entity_singular": "Property / Department",
                "entity_plural": "Properties / Departments",
                "revenue_term": "Room & Hospitality Revenue",
                "direct_cost_term": "Operating & F&B Costs",
                "unit_term": "Room Night / Guest",
            },
            kpi_names=(
                "Occupancy Rate",
                "Average Daily Rate (ADR)",
                "RevPAR",
                "Revenue per Guest",
                "Seasonal Revenue Variance",
                "Department Profitability",
            ),
            health_weights={"profitability": 0.30, "occupancy_yield": 0.30, "cost_control": 0.15, "liquidity": 0.15, "leverage": 0.10},
        ),
        BusinessDomain.TRADING: DomainDefinition(
            domain_id=BusinessDomain.TRADING,
            display_name="Trading / Wholesale",
            description="Gross trading margin, purchase vs realization cycle, debtor/creditor days, inventory turnover, and supplier profitability.",
            subcategories=(
                SubcategoryInfo("b2b_distribution", "B2B Distribution", "Wholesale distribution networks"),
                SubcategoryInfo("import_export", "Import / Export Trading", "Cross-border commodity and goods trading"),
                SubcategoryInfo("commodity_wholesale", "Commodity Wholesale", "Bulk commodity trading"),
            ),
            fields=_trading_fields(),
            terminology={
                "entity_singular": "Supplier / Segment",
                "entity_plural": "Suppliers / Segments",
                "revenue_term": "Trading Sales",
                "direct_cost_term": "Purchase & Procurement Cost",
                "unit_term": "Order / Shipment",
            },
            kpi_names=(
                "Gross Trading Margin",
                "Sales Realization Rate",
                "Inventory Turnover",
                "Debtor Days (DSO)",
                "Creditor Days (DPO)",
                "Working Capital Cycle",
                "Supplier-wise Profitability",
            ),
            health_weights={"profitability": 0.25, "working_capital": 0.30, "liquidity": 0.20, "leverage": 0.15, "growth": 0.10},
        ),
        BusinessDomain.GENERAL_BUSINESS: DomainDefinition(
            domain_id=BusinessDomain.GENERAL_BUSINESS,
            display_name="General Business / Other",
            description="Standard corporate & financial statement intelligence covering profitability, liquidity, leverage, cash flow, and trends.",
            subcategories=(
                SubcategoryInfo("corporate_general", "General Corporate", "Cross-industry income statement & balance sheet analysis"),
                SubcategoryInfo("banking_financial", "Banking & Financial Services", "Deposits, loans, NIM, CASA, and NPA analysis"),
                SubcategoryInfo("other", "Other", "Custom or mixed business model"),
            ),
            fields=_general_fields(),
            terminology={
                "entity_singular": "Business Unit",
                "entity_plural": "Business Units",
                "revenue_term": "Revenue",
                "direct_cost_term": "Direct Costs / COGS",
                "unit_term": "Period",
            },
            kpi_names=(
                "Gross, Operating & Net Margin",
                "ROA & ROE",
                "Current & Quick Ratio",
                "Debt-to-Equity",
                "Operating & Free Cash Flow",
            ),
            health_weights={"profitability": 0.30, "liquidity": 0.20, "leverage": 0.20, "efficiency": 0.15, "growth": 0.15},
        ),
    }


DOMAIN_REGISTRY: Dict[BusinessDomain, DomainDefinition] = _build_domain_registry()


def normalize_domain_id(raw: Optional[str]) -> Optional[BusinessDomain]:
    """Normalize user-provided domain string into a BusinessDomain enum or None."""
    if not raw:
        return None
    cleaned = raw.strip().lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "real_estate": BusinessDomain.REAL_ESTATE,
        "realestate": BusinessDomain.REAL_ESTATE,
        "builder": BusinessDomain.REAL_ESTATE,
        "construction": BusinessDomain.REAL_ESTATE,
        "real_estate_/_builder_/_construction": BusinessDomain.REAL_ESTATE,
        "retail": BusinessDomain.RETAIL,
        "retail_business": BusinessDomain.RETAIL,
        "manufacturing": BusinessDomain.MANUFACTURING,
        "it": BusinessDomain.IT_SERVICES,
        "it_services": BusinessDomain.IT_SERVICES,
        "software": BusinessDomain.IT_SERVICES,
        "saas": BusinessDomain.IT_SERVICES,
        "it_/_software_services": BusinessDomain.IT_SERVICES,
        "healthcare": BusinessDomain.HEALTHCARE,
        "hospital": BusinessDomain.HEALTHCARE,
        "hospitality": BusinessDomain.HOSPITALITY,
        "hotels": BusinessDomain.HOSPITALITY,
        "hospitality_/_hotels": BusinessDomain.HOSPITALITY,
        "trading": BusinessDomain.TRADING,
        "wholesale": BusinessDomain.TRADING,
        "trading_/_wholesale": BusinessDomain.TRADING,
        "general": BusinessDomain.GENERAL_BUSINESS,
        "general_business": BusinessDomain.GENERAL_BUSINESS,
        "other": BusinessDomain.GENERAL_BUSINESS,
    }
    if cleaned in aliases:
        return aliases[cleaned]
    try:
        return BusinessDomain(cleaned)
    except ValueError:
        return None


def get_domain(domain: BusinessDomain | str) -> DomainDefinition:
    if isinstance(domain, str):
        norm = normalize_domain_id(domain)
        if norm is None:
            return DOMAIN_REGISTRY[BusinessDomain.GENERAL_BUSINESS]
        domain = norm
    return DOMAIN_REGISTRY[domain]


def list_domains() -> List[Dict[str, object]]:
    return [d.to_dict() for d in DOMAIN_REGISTRY.values()]
