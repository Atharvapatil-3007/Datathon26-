"""Safe handling of reporting-period columns.

``pd.to_datetime`` reads plain integers as nanoseconds since 1970, so a
``month`` column holding 1–12 (or a ``year`` column holding 2023) silently
became "1970-01-01" everywhere. This module parses period columns safely:

* real dates / datetimes / date strings        -> parsed as usual
* ``year`` (1900–2100)                         -> 1 January of that year
* ``year`` + ``month`` (1–12 or Jan / January) -> first day of the month
* ``year`` + ``quarter`` (1–4 or Q1–Q4)        -> first day of the quarter
* ``YYYYMM`` / ``YYYYMMDD`` integer codes      -> that month / day
* anything else numeric (e.g. a month without a year) -> *not a date*

``derive_period_column`` adds a real datetime column to datasets that only
carry year / month style columns, so trends, latest-period balances and
period ranges work for them too.
"""

from __future__ import annotations

import copy
import re
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
from pandas.api import types as ptypes

#: Name of the datetime column added by ``derive_period_column``.
DERIVED_PERIOD_COLUMN = "period (derived)"

_YEAR_NAME = re.compile(r"^(year|yr|fiscal[ _\-]?year|fy|financial[ _\-]?year|calendar[ _\-]?year)$", re.I)
_MONTH_NAME = re.compile(r"^(month|mon|mth|month[ _\-]?(no|num|number|of[ _\-]?year)|fiscal[ _\-]?month|period[ _\-]?month)$", re.I)
_QUARTER_NAME = re.compile(r"^(quarter|qtr|q|fiscal[ _\-]?quarter)$", re.I)
_CODE_NAME = re.compile(r"(period|month|date|yyyymm|yearmonth|year[ _\-]?month)", re.I)

_MONTH_WORDS = {
    m.lower(): i
    for i, names in enumerate(
        [("jan", "january"), ("feb", "february"), ("mar", "march"), ("apr", "april"), ("may",),
         ("jun", "june"), ("jul", "july"), ("aug", "august"), ("sep", "sept", "september"),
         ("oct", "october"), ("nov", "november"), ("dec", "december")],
        start=1,
    )
    for m in names
}

_MIN_PARSED_SHARE = 0.6


def _norm(name: Any) -> str:
    return str(name or "").strip()


# ---------------------------------------------------------------------------
# Column role detection
# ---------------------------------------------------------------------------
def _int_values(series: pd.Series) -> Optional[pd.Series]:
    """Non-null values as ints, or None if the column is not whole numbers."""
    num = pd.to_numeric(series, errors="coerce")
    non_null = series.notna().sum()
    if non_null == 0 or num.notna().sum() < 0.9 * non_null:
        return None
    vals = num.dropna()
    if not ((vals % 1) == 0).all():
        return None
    return vals.astype("int64")


def _looks_year(series: pd.Series) -> bool:
    ints = _int_values(series)
    return ints is not None and not ints.empty and bool(ints.between(1900, 2100).all())


def find_year_column(df: pd.DataFrame, exclude: Optional[str] = None) -> Optional[str]:
    for col in df.columns:
        if col == exclude:
            continue
        if _YEAR_NAME.match(_norm(col)) and _looks_year(df[col]):
            return col
    return None


def _month_numbers(series: pd.Series) -> Optional[pd.Series]:
    """1–12 from ints or month names (Jan / January), else None."""
    ints = _int_values(series)
    if ints is not None:
        return pd.to_numeric(series, errors="coerce") if ints.between(1, 12).all() else None
    words = series.astype(str).str.strip().str.lower().map(_MONTH_WORDS)
    if words.notna().sum() >= _MIN_PARSED_SHARE * series.notna().sum() and series.notna().any():
        return words
    return None


def _quarter_numbers(series: pd.Series) -> Optional[pd.Series]:
    ints = _int_values(series)
    if ints is not None:
        return pd.to_numeric(series, errors="coerce") if ints.between(1, 4).all() else None
    q = series.astype(str).str.strip().str.upper().str.extract(r"^Q([1-4])$")[0]
    if q.notna().sum() >= _MIN_PARSED_SHARE * series.notna().sum() and series.notna().any():
        return pd.to_numeric(q, errors="coerce")
    return None


def _from_parts(year: pd.Series, month: pd.Series) -> pd.Series:
    frame = pd.DataFrame(
        {"year": pd.to_numeric(year, errors="coerce"), "month": pd.to_numeric(month, errors="coerce"), "day": 1}
    )
    return pd.to_datetime(frame, errors="coerce")


# ---------------------------------------------------------------------------
# Public parsing
# ---------------------------------------------------------------------------
def parse_period(series: pd.Series, name: Optional[str] = None, df: Optional[pd.DataFrame] = None) -> Optional[pd.Series]:
    """Datetimes for a period column, or ``None`` if it isn't a usable period.

    Never interprets small integers as epoch offsets.
    """
    if series is None or len(series) == 0:
        return None
    if ptypes.is_datetime64_any_dtype(series):
        return series
    non_null = int(series.notna().sum())
    if non_null == 0:
        return None
    col = _norm(name if name is not None else series.name)

    ints = _int_values(series)
    if ints is not None:
        result: Optional[pd.Series] = None
        if ints.between(1900, 2100).all() and not _MONTH_NAME.match(col) and not _QUARTER_NAME.match(col):
            result = _from_parts(series, pd.Series(1, index=series.index))
        elif ints.between(190001, 210012).all() and (ints % 100).between(1, 12).all():
            result = pd.to_datetime(pd.to_numeric(series, errors="coerce").astype("Int64").astype(str), format="%Y%m", errors="coerce")
        elif ints.between(19000101, 21001231).all():
            result = pd.to_datetime(pd.to_numeric(series, errors="coerce").astype("Int64").astype(str), format="%Y%m%d", errors="coerce")
        elif df is not None:
            year_col = find_year_column(df, exclude=series.name)
            if year_col is not None:
                if _QUARTER_NAME.match(col):
                    q = _quarter_numbers(series)
                    if q is not None:
                        result = _from_parts(df[year_col], (q - 1) * 3 + 1)
                else:
                    m = _month_numbers(series)
                    if m is not None:
                        result = _from_parts(df[year_col], m)
        return result if result is not None and result.notna().sum() >= _MIN_PARSED_SHARE * non_null else None

    # Numeric but not whole numbers (amounts, ratios): never a date.
    if pd.to_numeric(series, errors="coerce").notna().sum() >= 0.9 * non_null:
        return None

    # Text: month names / Q1..Q4 need a year column; otherwise normal date parsing.
    if df is not None:
        year_col = find_year_column(df, exclude=series.name)
        if year_col is not None:
            q = _quarter_numbers(series) if _QUARTER_NAME.match(col) else None
            if q is not None:
                return _from_parts(df[year_col], (q - 1) * 3 + 1)
            m = _month_numbers(series)
            if m is not None:
                return _from_parts(df[year_col], m)
    try:
        parsed = pd.to_datetime(series, errors="coerce", format="mixed")
    except (TypeError, ValueError):
        return None
    return parsed if parsed.notna().sum() >= _MIN_PARSED_SHARE * non_null else None


def safe_to_datetime(series: pd.Series, name: Optional[str] = None, df: Optional[pd.DataFrame] = None) -> pd.Series:
    """Like ``pd.to_datetime(errors="coerce")`` but safe for period columns:
    returns all-NaT (instead of 1970 dates) when the column isn't a period."""
    parsed = parse_period(series, name, df)
    if parsed is None:
        return pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")
    return parsed


# ---------------------------------------------------------------------------
# Derived period column
# ---------------------------------------------------------------------------
def _profile_date_columns(profile: Dict[str, Any]) -> List[str]:
    return [
        c.get("name")
        for c in (profile or {}).get("column_profiles") or []
        if isinstance(c, dict) and c.get("column_class") in ("date", "datetime")
    ]


def _candidate_period(df: pd.DataFrame) -> Tuple[Optional[pd.Series], List[str]]:
    year_col = find_year_column(df)
    if year_col is not None:
        for col in df.columns:
            if col == year_col:
                continue
            if _MONTH_NAME.match(_norm(col)) or _QUARTER_NAME.match(_norm(col)):
                parsed = parse_period(df[col], col, df)
                if parsed is not None:
                    return parsed, [year_col, col]
        parsed = parse_period(df[year_col], year_col, df)
        if parsed is not None:
            return parsed, [year_col]
    for col in df.columns:
        if _CODE_NAME.search(_norm(col)):
            ints = _int_values(df[col])
            if ints is not None and not ints.empty and ints.min() >= 190001:
                parsed = parse_period(df[col], col, df)
                if parsed is not None:
                    return parsed, [col]
    return None, []


def derive_period_column(
    df: Optional[pd.DataFrame], profile: Optional[Dict[str, Any]]
) -> Tuple[Optional[pd.DataFrame], Optional[Dict[str, Any]]]:
    """Add ``DERIVED_PERIOD_COLUMN`` when the data has no real date column but
    has year / month / quarter / YYYYMM columns.

    Returns new objects (inputs are never mutated) or the inputs unchanged.
    """
    if df is None or df.empty or profile is None:
        return df, profile
    if DERIVED_PERIOD_COLUMN in df.columns:
        # DataFrame came from the cache with the column already added.
        if DERIVED_PERIOD_COLUMN in _profile_date_columns(profile):
            return df, profile
        return df, _with_entry(profile, df[DERIVED_PERIOD_COLUMN], [])
    existing = [c for c in _profile_date_columns(profile) if c in df.columns]
    if any(parse_period(df[c], c, df) is not None for c in existing):
        return df, profile

    parsed, sources = _candidate_period(df)
    if parsed is None or parsed.dropna().nunique() < 2:
        return df, profile

    new_df = df.copy()
    new_df[DERIVED_PERIOD_COLUMN] = parsed
    return new_df, _with_entry(profile, parsed, sources)


def _with_entry(profile: Dict[str, Any], parsed: pd.Series, sources: List[str]) -> Dict[str, Any]:
    new_profile = copy.deepcopy(profile)
    valid = parsed.dropna()
    entry = {
        "name": DERIVED_PERIOD_COLUMN,
        "column_class": "date",
        "inferred_type": "date",
        "derived_from": sources,
        "non_null": int(valid.size),
        "statistics": {
            "min": valid.min().strftime("%Y-%m-%d") if not valid.empty else None,
            "max": valid.max().strftime("%Y-%m-%d") if not valid.empty else None,
        },
    }
    # Real dates first wins in every "first date column" lookup, so put the
    # derived period ahead of unusable date-classified columns.
    new_profile["column_profiles"] = [entry] + [
        c for c in new_profile.get("column_profiles") or [] if isinstance(c, dict)
    ]
    return new_profile
