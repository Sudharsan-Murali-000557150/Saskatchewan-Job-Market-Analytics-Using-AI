"""Shared analysis rules: job fields and hourly-equivalent pay.

One copy of the rules that the notebooks, the model training and the dashboard all need,
so they can't drift apart. Import with:

    from sk_analytics import assign_field, add_hourly_pay
"""
from __future__ import annotations

import re

import pandas as pd

# ---------------------------------------------------------------------------------------
# Job fields
# ---------------------------------------------------------------------------------------
# 1. Job title rules (from the model-v1/v2 training notebook). A title says what the job
#    is; SHA's "Category" is a department, so titles are checked first. First match wins.
TITLE_RULES = [
    ("Education & Social Services", r"social worker|child|youth|family|teacher|educat|instructor|trainer|career|correction|probation|case worker|community support"),
    ("Healthcare", r"nurse|\brn\b|\blpn\b|continuing care|care aide|health care aide|therap|physician|pharmac|technologist|radiolog|sonograph|ultrasound|paramedic|\bemr\b|\bemt\b|dietitian|psycholog|audiolog|respiratory|laborator|lab assistant|phlebotom|midwi|clinical|medical|dental|home health|mental health|public health|addiction|patient|psychiatr|surgical|ana?esthe|cardio|neuro|speech|occupational therap|physio|kinesiolog|recreation|assessor"),
    ("Support Services", r"\bcook\b|food service|dietary|kitchen|housekeep|environmental service|laundry|porter|security|custodian|janitor|cleaner|attendant"),
    ("Trades & Operations", r"electric|plumb|carpent|mechanic|maintenance|millwright|operator|labourer|power engineer|hvac|refrigeration|welder|painter|groundskeep|driver|lineman|line worker|utility|operations|storesperson|warehouse|forest"),
    ("IT & Data", r"developer|programmer|\bit\b|network|software|database|data |systems analyst|application analyst|cyber"),
    ("Finance & Accounting", r"account|financ|payroll|budget|buyer|procure|underwrit"),
    ("HR & Communications", r"human resources|\bhr\b|recruit|communicat|labour relations|people & culture"),
    ("Policy, Legal & Government", r"legal|counsel|policy|archiv"),
    ("Engineering", r"engineer"),
    ("Administration", r"clerk|admin|receptionist|secretar|scheduler|office assistant|unit assistant|clinic assistant"),
    ("Management & Executive", r"manager|director|supervisor|executive|chief|president|principal|strategy"),
]

# 2. Fallback: the profiling / EDA keyword rules on Job_Function, Category, then title.
CATEGORY_RULES = [
    ("Healthcare", r"nurs|health|medical|clinic|care aide|continuing care|pharm|therap|lab(oratory)?\b|diagnos|imaging|mental|patient|physician|dietary|dental"),
    ("IT & Data", r"information tech|\bit\b|technolog|software|digital|data|cyber|systems|network|telecom"),
    ("Engineering", r"engineer|technical|technolog(ist|y services)|design|drafting|scien"),
    ("Trades & Operations", r"trade|electric|mechanic|operator|operations|maintenance|construction|apprentic|journeyperson|power line|plant|field|equipment|facilit|labour"),
    ("Finance & Accounting", r"financ|account|audit|budget|payroll|tax|actuar|revenue|economic"),
    ("Customer Service & Sales", r"customer|sales|retail|call cent|contact cent|client serv|store|marketing"),
    ("Education & Social Services", r"educat|teach|learning|social|child|family|community|youth|correction|justice|probation|counsel"),
    ("Policy, Legal & Government", r"policy|legal|law|regulat|compliance|government|program|legislat|research|planning|analyst"),
    ("HR & Communications", r"human res|\bhr\b|talent|recruit|communicat|public affairs|media"),
    ("Administration", r"admin|clerical|office|reception|secretar|records|support services"),
    ("Management & Executive", r"manage|director|executive|leadership|supervis"),
    ("Students & Talent Pools", r"student|intern|co-?op|summer|talent pool|future opportunit"),
]
# SHA's own function labels that the keyword rules would misplace
FUNCTION_OVERRIDES = {
    "Professional": "Healthcare", "Clinical Professional": "Healthcare",
    "Technologists and Technicians": "Healthcare", "Support Worker": "Healthcare",
    "Human Services": "Education & Social Services",
}

_TITLE_RX = [(f, re.compile(p)) for f, p in TITLE_RULES]
_CATEGORY_RX = [(f, re.compile(p, re.I)) for f, p in CATEGORY_RULES]


def _text(value) -> str | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    value = str(value).strip()
    return value or None


def category_field(job_function=None, category=None, job_title=None) -> str:
    """The profiling/EDA rule: SHA function overrides, then keywords on function, category, title."""
    job_function, category = _text(job_function), _text(category)
    if job_function in FUNCTION_OVERRIDES:
        return FUNCTION_OVERRIDES[job_function]
    if job_function is None and category is None and re.search(r"technologist", str(job_title or ""), re.I):
        return "Engineering"
    for text in (job_function, category, _text(job_title)):
        if text is None:
            continue
        for field, rx in _CATEGORY_RX:
            if rx.search(text):
                return field
    return "Other"


def assign_field(job_title=None, category=None, job_function=None) -> str:
    """Job field used everywhere: title rules first, then the category rules, else "Other"."""
    title = str(job_title or "").lower()
    for field, rx in _TITLE_RX:
        if rx.search(title):
            return field
    if _text(category) == "Community Care":   # SHA department label, says nothing about the job
        category = None
    return category_field(job_function, category, job_title)


# ---------------------------------------------------------------------------------------
# Hourly-equivalent pay (same rules as eda_analysis_clean.ipynb, section 3.1)
# ---------------------------------------------------------------------------------------
HOURS_PER_YEAR = 2080            # 40 h x 52 weeks
UNIT_RANGES = {"Hourly": (10, 200), "Monthly": (1_000, 35_000), "Annual": (15_000, 500_000)}
TO_HOURLY = {"Hourly": 1, "Monthly": 12 / HOURS_PER_YEAR, "Annual": 1 / HOURS_PER_YEAR}


def _fits(mid: float, unit: str) -> bool:
    lo, hi = UNIT_RANGES[unit]
    return lo <= mid <= hi


def resolve_unit(mid, raw_unit) -> str | None:
    """Stated/inferred unit if the midpoint fits it, else a unit guessed from the size, else None."""
    if mid is None or pd.isna(mid):
        return None
    raw = "" if raw_unit is None or (isinstance(raw_unit, float) and pd.isna(raw_unit)) else str(raw_unit)
    base = re.match(r"(Hourly|Monthly|Annual)", raw)
    if base and _fits(mid, base.group(1)):
        return base.group(1)
    matches = [u for u in UNIT_RANGES if _fits(mid, u)]
    return matches[0] if len(matches) == 1 else None    # monthly/annual overlap stays unresolved


def add_hourly_pay(df: pd.DataFrame) -> pd.DataFrame:
    """Adds Salary_Mid, Final_Unit and Hourly_Equiv (midpoint pay in $/hour)."""
    df = df.copy()
    lo = pd.to_numeric(df.get("Salary_Min"), errors="coerce")
    hi = pd.to_numeric(df.get("Salary_Max"), errors="coerce")
    df["Salary_Mid"] = (lo + hi) / 2
    units = df["Salary_Unit"] if "Salary_Unit" in df else pd.Series(None, index=df.index)
    df["Final_Unit"] = [resolve_unit(m, u) for m, u in zip(df["Salary_Mid"], units)]
    df["Hourly_Equiv"] = df["Salary_Mid"] * df["Final_Unit"].map(TO_HOURLY)
    return df
