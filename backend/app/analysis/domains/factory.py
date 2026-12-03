"""Domain analyzer factory / router."""

from __future__ import annotations

from typing import Dict

from app.analysis.domain_registry import BusinessDomain, normalize_domain_id
from app.analysis.domains.base import DomainAnalyzer
from app.analysis.domains.general_business import GeneralBusinessAnalyzer
from app.analysis.domains.healthcare import HealthcareAnalyzer
from app.analysis.domains.hospitality import HospitalityAnalyzer
from app.analysis.domains.it_services import ITServicesAnalyzer
from app.analysis.domains.manufacturing import ManufacturingAnalyzer
from app.analysis.domains.real_estate import RealEstateAnalyzer
from app.analysis.domains.retail import RetailAnalyzer
from app.analysis.domains.trading import TradingAnalyzer


_ANALYZERS: Dict[BusinessDomain, DomainAnalyzer] = {
    BusinessDomain.REAL_ESTATE: RealEstateAnalyzer(),
    BusinessDomain.RETAIL: RetailAnalyzer(),
    BusinessDomain.MANUFACTURING: ManufacturingAnalyzer(),
    BusinessDomain.IT_SERVICES: ITServicesAnalyzer(),
    BusinessDomain.HEALTHCARE: HealthcareAnalyzer(),
    BusinessDomain.HOSPITALITY: HospitalityAnalyzer(),
    BusinessDomain.TRADING: TradingAnalyzer(),
    BusinessDomain.GENERAL_BUSINESS: GeneralBusinessAnalyzer(),
}


def get_domain_analyzer(domain: BusinessDomain | str) -> DomainAnalyzer:
    if isinstance(domain, str):
        norm = normalize_domain_id(domain)
        domain = norm or BusinessDomain.GENERAL_BUSINESS
    return _ANALYZERS.get(domain, _ANALYZERS[BusinessDomain.GENERAL_BUSINESS])
